import { Minus, Plus } from "lucide-react";

/* Figma 02 "Questions, answered." Copy exactly as approved. Native <details>: keyboard and screen-reader friendly. */
const FAQ = [
  ["Do I need an account to browse auctions?", "No. Public auctions are open to everyone; sign in only when you’re ready to bid."],
  ["Can other bidders see my offer?", "No. Bid amounts remain confidential before the auction closes."],
  ["Can I change my bid before an auction closes?", "Yes. Revise your own sealed offer any time before the deadline, and keep the receipt for your latest bid."],
  ["How is the winner decided?", "The server reveals and verifies bids, then applies the same fixed auction rules. AI never selects the winner."],
  ["How do I verify my bid receipt?", "Use the commitment in your receipt to check the revealed bid through the platform’s verification process. You can also download the receipt as a PDF."],
  ["What happens when an auction closes?", "Bidding stops automatically. The server reveals and verifies bids, selects the winner under the auction rules and makes the result available."],
] as const;

export function Faq() {
  return (
    <div className="grid gap-x-4 md:grid-cols-2">
      {FAQ.map(([q, a]) => (
        <details key={q} className="group border-b border-plinth">
          <summary className="flex min-h-24 cursor-pointer list-none items-center justify-between gap-4 py-5 text-[15px] font-medium focus-visible:outline-2 focus-visible:outline-oxblood [&::-webkit-details-marker]:hidden">
            {q}
            <Plus className="size-4 shrink-0 text-oxblood group-open:hidden" aria-hidden />
            <Minus className="hidden size-4 shrink-0 text-oxblood group-open:block" aria-hidden />
          </summary>
          <p className="-mt-2 pb-6 text-[15px] leading-relaxed text-muted-foreground">{a}</p>
        </details>
      ))}
    </div>
  );
}
