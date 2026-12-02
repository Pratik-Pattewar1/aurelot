"""Bid Integrity Monitor: pure analysis on ACTIVITY METADATA ONLY.

Inputs never include bid amounts, ciphertexts or commitments; only event times,
revision counts, account age, participation and keyed device/network fingerprints.

Two complementary layers, labelled honestly:
  * ML:    IsolationForest (unsupervised anomaly detection) -> anomaly_score in [0, 1]
           as a percentile rank among the analysed (bidder, auction) pairs.
  * Rules: transparent indicators with plain-language explanations and benign
           alternatives. These are rules, not machine learning.
  * Graph: NetworkX relationship graph (shared device / network / co-participation).
Outputs are prompts for human review. Nothing is decided automatically.
"""

import hashlib
import math
import random
from collections import defaultdict
from dataclasses import dataclass, field

MODEL_VERSION = "integrity-if-v1"
MIN_SAMPLES_FOR_ML = 12
FEATURES = (
    "revisions", "last_activity_fraction_remaining", "late_revisions", "log_min_gap_seconds",
    "log_account_age_days", "auctions_participated", "shared_device_peers", "shared_network_peers",
    "max_copartner_jaccard",
)


@dataclass(frozen=True)
class Event:
    auction_id: str
    bidder_id: str
    at: float          # epoch seconds
    ip: str | None     # keyed hash (never a raw IP)
    ua: str | None     # keyed hash


@dataclass(frozen=True)
class AuctionWindow:
    start: float
    end: float


@dataclass
class Sample:
    auction_id: str
    bidder_id: str
    features: dict[str, float]
    indicators: list[dict] = field(default_factory=list)
    rule_score: float = 0.0
    anomaly_score: float = 0.0
    risk_level: str = "low"


# ------------------------------------------------------------------ features --
def build_samples(events: list[Event], auctions: dict[str, AuctionWindow],
                  account_created: dict[str, float]) -> list[Sample]:
    by_pair: dict[tuple[str, str], list[Event]] = defaultdict(list)
    for e in events:
        by_pair[(e.auction_id, e.bidder_id)].append(e)

    participation: dict[str, set[str]] = defaultdict(set)
    for (aid, bid) in by_pair:
        participation[bid].add(aid)

    # Fingerprints per auction: bidder -> device (ip+ua) / network (ip)
    devices: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    networks: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for e in events:
        if e.ip and e.ua:
            devices[e.auction_id][f"{e.ip}|{e.ua}"].add(e.bidder_id)
        if e.ip:
            networks[e.auction_id][e.ip].add(e.bidder_id)

    samples = []
    for (aid, bid), evs in by_pair.items():
        evs.sort(key=lambda e: e.at)
        win = auctions[aid]
        duration = max(win.end - win.start, 1.0)
        gaps = [b.at - a.at for a, b in zip(evs, evs[1:], strict=False)]
        dev_peers = set().union(*[devices[aid][f"{e.ip}|{e.ua}"] for e in evs if e.ip and e.ua] or [set()]) - {bid}
        net_peers = set().union(*[networks[aid][e.ip] for e in evs if e.ip] or [set()]) - {bid}
        mine = participation[bid]
        jaccard = 0.0
        for other, theirs in participation.items():
            if other != bid and len(mine & theirs) >= 2:
                jaccard = max(jaccard, len(mine & theirs) / len(mine | theirs))
        age_days = max((evs[0].at - account_created.get(bid, evs[0].at)) / 86400, 0.0)
        samples.append(Sample(aid, bid, {
            "revisions": float(len(evs)),
            "last_activity_fraction_remaining": max(win.end - evs[-1].at, 0.0) / duration,
            "late_revisions": float(sum(1 for e in evs if win.end - e.at <= 0.05 * duration)),
            "log_min_gap_seconds": math.log1p(min(gaps)) if gaps else math.log1p(duration),
            "log_account_age_days": math.log1p(age_days),
            "auctions_participated": float(len(mine)),
            "shared_device_peers": float(len(dev_peers)),
            "shared_network_peers": float(len(net_peers - dev_peers)),
            "max_copartner_jaccard": round(jaccard, 3),
        }))
    return samples


# --------------------------------------------------------------------- rules --
def apply_rules(s: Sample) -> None:
    f, out = s.features, []

    def add(code, weight, text, benign):
        out.append({"code": code, "weight": weight, "explanation": text, "benign_explanation": benign})

    if f["shared_device_peers"] >= 1:
        add("shared_device", 3.0, f"Shares a device fingerprint with {int(f['shared_device_peers'])} other bidder(s) in this auction.",
            "Family members or colleagues may use the same computer.")
    if f["shared_network_peers"] >= 1:
        add("shared_network", 1.0, f"Same network as {int(f['shared_network_peers'])} other bidder(s) in this auction.",
            "Common for offices, campuses and mobile carriers.")
    if f["revisions"] >= 5 and f["log_min_gap_seconds"] < math.log1p(10):
        add("revision_burst", 2.0, f"{int(f['revisions'])} revisions with gaps under 10 seconds.",
            "A bidder may be correcting typing mistakes.")
    if f["late_revisions"] >= 3:
        add("late_activity", 1.5, f"{int(f['late_revisions'])} revisions in the final 5% of the auction.",
            "Many honest bidders decide at the last minute.")
    if f["log_account_age_days"] < math.log1p(1):
        add("new_account", 1.0, "Account created less than a day before bidding.", "New supporters join for charity events.")
    if f["max_copartner_jaccard"] >= 0.6:
        add("frequent_copartner", 1.5, "Repeatedly bids in the same auctions as another specific account.",
            "Friends with shared interests may follow the same lots.")
    s.indicators, s.rule_score = out, sum(i["weight"] for i in out)


# ------------------------------------------------------------------------ ML --
def score(samples: list[Sample], seed: int = 42) -> dict:
    """IsolationForest anomaly percentile per sample + rule indicators + risk level."""
    for s in samples:
        apply_rules(s)
    note = None
    if len(samples) >= MIN_SAMPLES_FOR_ML:
        import numpy as np
        from sklearn.ensemble import IsolationForest

        X = np.array([[s.features[k] for k in FEATURES] for s in samples], dtype=float)
        model = IsolationForest(n_estimators=200, contamination="auto", random_state=seed).fit(X)
        raw = -model.score_samples(X)                    # higher = more anomalous
        ranks = raw.argsort().argsort()                  # percentile rank in [0, 1]
        for s, r in zip(samples, ranks, strict=True):
            s.anomaly_score = round(float(r) / max(len(samples) - 1, 1), 4)
    else:
        note = f"Only {len(samples)} bidder-auction pairs: too few for machine learning; rule indicators only."
        top = max((s.rule_score for s in samples), default=0) or 1
        for s in samples:
            s.anomaly_score = round(s.rule_score / top, 4) if s.rule_score else 0.0
    for s in samples:
        if (s.anomaly_score >= 0.9 and s.rule_score >= 3) or s.rule_score >= 4.5:
            s.risk_level = "high"
        elif s.anomaly_score >= 0.85 or s.rule_score >= 2:
            s.risk_level = "medium"
        else:
            s.risk_level = "low"
    return {"ml_used": note is None, "note": note}


# --------------------------------------------------------------------- graph --
def relationship_graph(events: list[Event], samples: list[Sample], label) -> dict:
    import networkx as nx

    g = nx.Graph()
    device_groups, network_groups = defaultdict(set), defaultdict(set)
    for e in events:
        if e.ip and e.ua:
            device_groups[(e.auction_id, e.ip, e.ua)].add(e.bidder_id)
        if e.ip:
            network_groups[(e.auction_id, e.ip)].add(e.bidder_id)

    def link(group, kind, weight):
        members = sorted(group)
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                d = g.get_edge_data(a, b) or {"weight": 0.0, "kinds": set()}
                d["weight"] += weight
                d["kinds"].add(kind)
                g.add_edge(a, b, **d)

    for grp in device_groups.values():
        link(grp, "shared_device", 3.0)
    for grp in network_groups.values():
        link(grp, "shared_network", 1.0)
    participation = defaultdict(set)
    for s in samples:
        participation[s.bidder_id].add(s.auction_id)
    people = sorted(participation)
    for i, a in enumerate(people):
        for b in people[i + 1:]:
            shared = participation[a] & participation[b]
            if len(shared) >= 2 and len(shared) / len(participation[a] | participation[b]) >= 0.6:
                link({a, b}, "frequent_copartner", 1.5)

    worst = defaultdict(lambda: "low")
    order = {"low": 0, "medium": 1, "high": 2}
    for s in samples:
        if order[s.risk_level] > order[worst[s.bidder_id]]:
            worst[s.bidder_id] = s.risk_level
    clusters = [sorted(c) for c in nx.connected_components(g) if len(c) >= 2]
    return {
        "nodes": [{"id": label(n), "risk": worst[n]} for n in g.nodes],
        "edges": [{"source": label(a), "target": label(b), "weight": round(d["weight"], 2), "kinds": sorted(d["kinds"])}
                  for a, b, d in g.edges(data=True)],
        "clusters": [[label(n) for n in c] for c in sorted(clusters, key=len, reverse=True)],
    }


def pseudonym(bidder_id: str) -> str:
    return "Bidder " + hashlib.sha256(f"sbn-pseudonym|{bidder_id}".encode()).hexdigest()[:6]


# ----------------------------------------------------------------- synthetic --
def synthetic_dataset(seed: int = 7):
    """Labelled demonstration data. Positives: a shill ring and a bot. A legitimate
    last-minute sniper is included as a hard NEGATIVE to measure false positives."""
    rnd = random.Random(seed)
    day, now = 86400.0, 1_800_000_000.0
    auctions = {f"syn-auction-{i:02d}": AuctionWindow(now + i * day, now + i * day + 3 * day) for i in range(40)}
    created, events, labels = {}, [], {}
    honest = [f"syn-bidder-{i:03d}" for i in range(120)]
    for b in honest:
        created[b] = now - rnd.uniform(30, 900) * day
    for aid, win in auctions.items():
        for b in rnd.sample(honest, rnd.randint(4, 10)):
            ip, ua = f"ip-{b}", f"ua-{b}-{rnd.randint(0, 1)}"
            for _ in range(rnd.randint(1, 3)):
                events.append(Event(aid, b, rnd.uniform(win.start, win.end - 600), ip, ua))
            labels[(aid, b)] = 0
    ring = [f"syn-shill-{i}" for i in range(3)]
    for b in ring:
        created[b] = now - rnd.uniform(0.1, 0.8) * day
    for aid in rnd.sample(sorted(auctions), 8):
        win = auctions[aid]
        for b in ring:
            for _ in range(rnd.randint(3, 6)):
                events.append(Event(aid, b, win.end - rnd.uniform(5, 0.04 * (win.end - win.start)), "ip-ring", "ua-ring"))
            labels[(aid, b)] = 1
    bot = "syn-bot-1"
    created[bot] = now - 40 * day
    for aid in rnd.sample(sorted(auctions), 4):
        t = auctions[aid].start + rnd.uniform(3600, 7200)
        for _ in range(10):
            t += rnd.uniform(2, 5)
            events.append(Event(aid, bot, t, "ip-bot", "ua-bot"))
        labels[(aid, bot)] = 1
    sniper = "syn-sniper-1"
    created[sniper] = now - 200 * day
    for aid in rnd.sample(sorted(auctions), 6):
        events.append(Event(aid, sniper, auctions[aid].end - rnd.uniform(5, 60), "ip-sniper", "ua-sniper"))
        labels[(aid, sniper)] = 0
    return events, auctions, created, labels


def evaluate(samples: list[Sample], labels: dict[tuple[str, str], int]) -> dict:
    from sklearn.metrics import precision_score, recall_score, roc_auc_score

    y = [labels[(s.auction_id, s.bidder_id)] for s in samples]
    flagged = [1 if s.risk_level in ("medium", "high") else 0 for s in samples]
    high = [1 if s.risk_level == "high" else 0 for s in samples]
    fp_sniper = sum(1 for s in samples if s.bidder_id.startswith("syn-sniper") and s.risk_level == "high")
    return {
        "samples": len(samples), "positives": sum(y),
        "roc_auc_anomaly_score": round(float(roc_auc_score(y, [s.anomaly_score for s in samples])), 3),
        "precision_flagged": round(float(precision_score(y, flagged, zero_division=0)), 3),
        "recall_flagged": round(float(recall_score(y, flagged, zero_division=0)), 3),
        "precision_high": round(float(precision_score(y, high, zero_division=0)), 3),
        "recall_high": round(float(recall_score(y, high, zero_division=0)), 3),
        "legitimate_sniper_marked_high": fp_sniper,
    }
