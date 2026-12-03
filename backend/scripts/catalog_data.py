"""Demonstration marketplace catalogue (seeded by scripts/seed_catalog.py).

Each entry: (key, title, category, condition, starting price in rupees, Commons
search queries, photos wanted, description). Lots ("Lot of ...") use several
photos, each showing a piece of the lot, so a carousel never shows a different
object from the one being auctioned. Descriptions describe the item type and
condition without claiming a maker, provenance or authenticity that the photo
cannot prove. The photo credit is appended automatically by the seed script.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CatalogItem:
    key: str
    title: str
    category: str
    condition: str
    price_rupees: int
    queries: tuple[str, ...]
    photos: int
    description: str


def _i(key, title, category, condition, price, queries, description, photos=1) -> CatalogItem:
    return CatalogItem(f"demo-{key}", title, category, condition, price,
                       tuple(q.strip() for q in queries.split("|")), photos, " ".join(description.split()))


ITEMS: list[CatalogItem] = [
    # ---------------------------------------------------------------- Electronics
    _i("transistor-radio", "Portable Transistor Radio, 1960s Style", "Electronics", "Used - Good", 2_400,
       "transistor radio 1960s|portable transistor radio",
       """A compact portable transistor radio in the classic mid-century style, with a tuning dial and
       carry-friendly case. A charming piece for collectors of early consumer electronics or for display
       on a bookshelf. Cosmetic wear consistent with age. Sold as a display piece; reception has not been
       tested by the auction team."""),
    _i("belt-turntable", "Belt-Drive Record Turntable", "Electronics", "Used - Good", 6_500,
       "vintage turntable|record player vinyl",
       """A belt-drive turntable for playing vinyl records, with platter, tonearm and dust cover. Ideal for
       a listener rebuilding a home audio corner. Light surface marks on the plinth. A replacement stylus
       is recommended before regular use; amplifier and speakers are not included."""),
    _i("rotary-telephone", "Rotary Dial Desk Telephone", "Electronics", "Used - Good", 1_800,
       "rotary dial telephone|rotary telephone",
       """A classic rotary-dial desk telephone with handset and coiled cord. A striking decorative object
       for a study or reception desk and a talking point for anyone who remembers dialling by hand.
       Minor scuffs to the body. Compatibility with modern phone lines is not guaranteed."""),
    _i("portable-tv", "Portable CRT Television Set", "Electronics", "Used - Fair", 3_200,
       "vintage portable television|old portable tv",
       """A portable cathode-ray-tube television from the analogue broadcast era, with a carry handle and
       front controls. Popular with set designers, retro collectors and photographers. Visible wear to the
       cabinet. Analogue broadcasts have ended, so it is offered as a display or prop piece."""),
    _i("cassette-player", "Portable Cassette Player with Headphones Socket", "Electronics", "Used - Good", 2_100,
       "portable cassette player|walkman cassette",
       """A pocket-sized personal cassette player of the kind that defined music on the move in the 1980s
       and 1990s. Belt clip and headphone socket. Light wear on the casing. Drive belts in players of this
       age may need replacing; batteries and headphones are not included."""),
    _i("game-console", "Handheld Game Console", "Electronics", "Used - Good", 3_500,
       "handheld game console|game boy console",
       """A handheld game console with directional pad and action buttons, from the era when portable gaming
       went mainstream. A nostalgic collector's piece. Screen and buttons show light use. Games, charger and
       batteries are not included unless visible in the photo."""),
    _i("desk-calculator", "Desktop Electronic Calculator", "Electronics", "Used - Good", 1_200,
       "electronic calculator vintage|desktop calculator",
       """A desktop electronic calculator with a full numeric keypad and display, a reminder of the machines
       that once sat on every accountant's desk. Keys respond with a satisfying click. Minor discolouration
       of the case. Power supply not included."""),
    _i("reel-to-reel", "Reel-to-Reel Tape Recorder", "Electronics", "Used - Fair", 9_000,
       "reel to reel tape recorder|reel-to-reel deck",
       """A reel-to-reel tape recorder with large spools, transport controls and level meters, a centrepiece
       for any analogue audio enthusiast. Sold untested; heads, belts and pinch rollers should be serviced
       by a specialist before use. Cosmetic wear consistent with age."""),

    # ---------------------------------------------------------------- Cameras
    _i("twin-lens-reflex", "Twin-Lens Reflex Medium Format Camera", "Cameras", "Used - Good", 14_000,
       "yashica twin lens reflex|TLR camera",
       """A twin-lens reflex camera for 120 roll film, with waist-level finder and the distinctive stacked
       viewing and taking lenses. Loved by portrait and street photographers for its square negatives.
       Brassing on edges from use. Shutter speeds and light seals have not been professionally tested."""),
    _i("rangefinder", "35mm Rangefinder Film Camera", "Cameras", "Used - Excellent", 18_500,
       "rangefinder camera|35mm rangefinder",
       """A 35mm rangefinder camera, compact and quiet, the classic tool of documentary photographers.
       Bright viewfinder and smooth focusing. Very light signs of use. A good choice for someone moving from
       digital to film. Lens cap and strap included where shown."""),
    _i("slr-film", "35mm SLR Film Camera with Standard Lens", "Cameras", "Used - Good", 9_800,
       "35mm SLR camera|film SLR camera",
       """A 35mm single-lens-reflex film camera with a standard lens, ideal for learning manual exposure.
       Mirror and shutter fire cleanly; light meter accuracy has not been verified. Light wear on the top
       plate. Battery (if required) is not included."""),
    _i("folding-camera", "Folding Bellows Camera", "Cameras", "Used - Fair", 5_500,
       "folding camera bellows|folding camera",
       """An early folding camera with leather bellows that extend on a hinged front standard. A beautiful
       display piece showing how cameras became pocketable. Bellows should be checked for pinholes before
       shooting film. Wear to the leatherette covering."""),
    _i("box-camera", "Early Box Camera", "Cameras", "Used - Fair", 2_600,
       "brownie box camera|kodak brownie camera",
       """A simple box camera from the early days of popular photography, when cameras were sold to families
       for the first time. Fixed-focus lens and single-speed shutter. Wear to the covering and corners.
       Offered primarily as a collectable."""),
    _i("prime-lens", "Manual Focus Prime Camera Lens", "Cameras", "Used - Excellent", 7_200,
       "50mm lens|vintage camera lens",
       """A fast manual-focus prime lens, popular with videographers and with photographers adapting classic glass
       to mirrorless bodies. Clean barrel and smooth focus throw. The lens is shown mounted on a camera body for
       illustration; only the lens is offered. Mount type described on request."""),
    _i("cine-camera", "8mm Cine Camera", "Cameras", "Used - Good", 4_200,
       "8mm movie camera|super 8 camera",
       """A home-movie cine camera for 8mm film, with pistol grip and zoom lens, the way families recorded
       holidays before video. A great collectable or a starting point for analogue film-making. Motor and
       meter have not been tested. Light wear to the body."""),
    _i("monorail-camera", "Large Format Monorail View Camera", "Cameras", "Used - Good", 28_000,
       "large format camera|4x5 field camera",
       """A large-format monorail view camera with front and rear standards on a single rail, long bellows and full
       movements for precise control of perspective and focus, the classic tool of studio and architectural
       photographers. Shown on a tripod head. Bellows and movements should be checked before use; lens as shown."""),

    # ---------------------------------------------------------------- Books
    _i("antique-atlas", "Antique World Atlas", "Books", "Used - Fair", 11_000,
       "antique atlas book|old atlas map book",
       """A large antique atlas with engraved maps showing the world as cartographers understood it at the
       time of printing. Fascinating for map lovers and historians. Foxing and edge wear to some pages;
       binding is sound. Individual maps have not been removed."""),
    _i("leather-classics", "Set of Leather-Bound Classics", "Books", "Used - Excellent", 6_800,
       "antique leather books|leather bound books shelf",
       """A shelf-ready set of leather-bound classic titles with gilt lettering on the spines. A handsome
       addition to a study, library or reading corner. Spines are bright and text blocks clean. Titles are
       as shown in the photo; no claim of first edition is made."""),
    _i("botanical-plate", "Antique Botanical Illustration Plate", "Books", "Used - Good", 3_200,
       "old botany book|botanical book open",
       """A single antique botanical plate showing a flowering plant in careful scientific detail, of the kind once
       bound into natural-history books. Ready to frame for a study, kitchen or reading room. Light toning to the
       paper. Source volume and date have not been identified."""),
    _i("clothbound-books", "Lot of Early 20th-Century Clothbound Books", "Books", "Used - Good", 2_900,
       "old hardcover book|antique book cover",
       """A shelf of early twentieth-century hardbacks in their original decorated cloth bindings, as shown. Lovely as
       reading copies or as a period display for a study or café. Some fading to the spines and light foxing.
       Titles as visible in the photo; edition status has not been verified."""),
    _i("leather-journal", "Embossed Leather-Bound Journal", "Books", "New", 1_800,
       "antique leather books|leather bound books shelf",
       """A leather-bound journal with an embossed cover and clasp, ready for sketches, travel notes or a commonplace
       book. Unused inside. A thoughtful gift for a writer or artist."""),
    _i("antique-dictionary", "Antique English Dictionary", "Books", "Used - Fair", 2_600,
       "old dictionary|antique books stack",
       """A substantial antique English dictionary with dense two-column print, decorative illustrations and
       period definitions that are a joy to browse (page detail shown). Boards rubbed and corners bumped;
       text block firm. A characterful reference for a writer's desk."""),
    _i("childrens-book", "Vintage Illustrated Children's Book", "Books", "Used - Good", 1_500,
       "vintage children's book illustration|old children's book",
       """A vintage children's book with charming colour illustrations from the golden age of picture books.
       A nostalgic gift or a piece for an illustration collector. Light wear and a little handling soil
       consistent with a well-loved book."""),

    # ---------------------------------------------------------------- Collectibles
    _i("coin-lot", "Lot of Antique and Vintage Coins", "Collectibles", "Used - Good", 5_800,
       "old coins|silver coins",
       """A lot of antique and vintage coins of the kind shown across the photos, a good starting point for
       a new numismatist. Coins show circulation wear and toning. Metal content, mint and grade have not been
       certified; bidders should judge from the photos.""", photos=3),
    _i("stamp-album", "Lot of Postage Stamps with Album Pages", "Collectibles", "Used - Good", 3_900,
       "postage stamp album|stamp collection|postage stamps collection",
       """A lot of postage stamps on album pages and loose, covering a mix of countries and periods as
       shown across the photos. Hours of sorting for a young or returning collector. Some hinge remnants
       and toning. Catalogue values have not been assessed.""", photos=3),
    _i("die-cast-cars", "Lot of Die-Cast Model Cars", "Collectibles", "Used - Good", 2_800,
       "die-cast model car|diecast model car|die-cast toy car",
       """A lot of die-cast model vehicles of the types shown across the photos, popular with collectors
       and model railway enthusiasts. Paint chips and play wear on some pieces. Original boxes are not
       included unless pictured.""", photos=3),
    _i("tin-robot", "Wind-Up Tin Toy Robot", "Collectibles", "Used - Good", 3_400,
       "tin toy robot|tin robot toy",
       """A wind-up tin toy robot with lithographed details, a favourite of retro-toy collectors and a great
       display piece. Light surface scratches and minor rust spotting. The clockwork mechanism has not been
       tested by the auction team."""),
    _i("postcards", "Lot of Vintage Picture Postcards", "Collectibles", "Used - Good", 1_600,
       "vintage postcard street view|old postcard city",
       """A lot of vintage picture postcards with city views and landscapes, as shown across the photos.
       Wonderful for framing, scrapbooking or local-history research. Some postal markings and corner wear.
       Individual cards have not been catalogued.""", photos=3),
    _i("wooden-chess", "Hand-Carved Wooden Chess Set", "Collectibles", "Used - Excellent", 4_800,
       "wooden chess set|carved chess pieces",
       """A hand-carved wooden chess set with board and a full complement of pieces in contrasting woods.
       Satisfying weight in the hand and a handsome display when set up. Light handling marks. Pieces are
       stored in the box shown, where pictured."""),
    _i("matchbox-labels", "Lot of Vintage Matchbox Labels", "Collectibles", "Used - Good", 1_100,
       "matchbox labels|matchbox label collection",
       """A colourful lot of vintage matchbox labels, a celebrated corner of graphic-design collecting with
       bold typography and artwork. Some edge wear and paper toning. Origins and dates have not been
       individually researched.""", photos=2),

    # ---------------------------------------------------------------- Art
    _i("still-life-oil", "Framed Still-Life Oil Painting", "Art", "Used - Excellent", 16_000,
       "framed still life painting|still life oil painting frame",
       """A framed still-life oil painting with rich tones and careful attention to light and texture.
       A strong focal point for a dining room or study. Frame shows light wear. The artist and date have not
       been attributed; offered on its own merits as a decorative work."""),
    _i("watercolour-landscape", "Watercolour Landscape", "Art", "Used - Excellent", 7_500,
       "watercolor landscape painting|watercolour landscape",
       """A watercolour landscape with soft washes and a calm, open composition. Works beautifully in a
       bright room or hallway. The paper is clean with no visible tears. Unattributed; framing options can
       be chosen by the winning bidder."""),
    _i("madhubani", "Madhubani Folk Painting", "Art", "Used - Excellent", 5_200,
       "Madhubani painting|Mithila painting",
       """A painting in the Madhubani (Mithila) folk tradition of Bihar, with bold outlines, natural motifs
       and every space filled with pattern. A vivid piece of living Indian folk art for a home or office.
       The artist is not identified. Unframed unless shown."""),
    _i("warli", "Warli Painting", "Art", "Used - Excellent", 3_800,
       "warli|warli art",
       """A painting in the Warli tradition of Maharashtra, with white stick figures dancing, farming and
       celebrating in rhythmic circles against an earthen ground. A graphic, joyful piece that suits modern
       interiors. The artist is not identified."""),
    _i("bronze-statuette", "Small Bronze Figurative Sculpture", "Art", "Used - Good", 12_500,
       "bronze figurine|small bronze sculpture",
       """A small bronze figurative sculpture with a warm patina, suitable for a shelf, console table or
       desk. Pleasing weight and detail. Surface patina varies with age and handling. Foundry, artist and
       date have not been attributed."""),
    _i("woodblock-print", "Woodblock Print", "Art", "Used - Good", 6_000,
       "woodcut print artist|woodblock printing",
       """A woodblock print showing the crisp lines and layered colour that the technique is prized for.
       An elegant piece for a hallway or reading room. Light toning to the margins. Whether it is an original
       impression or a later edition has not been determined."""),
    _i("pattachitra", "Pattachitra Painting", "Art", "Used - Excellent", 6_600,
       "Pattachitra|Pattachitra painting",
       """A painting in the Pattachitra tradition of Odisha, with fine brushwork, ornate borders and mythic
       storytelling. A richly detailed piece of Indian folk art. Colours are bright and the surface is clean.
       The artist is not identified."""),
    _i("tanjore", "Tanjore-Style Painting", "Art", "Used - Good", 14_800,
       "tanjore painting|thanjavur",
       """A painting in the Tanjore (Thanjavur) style, with rich colour, raised gesso work and gilded
       highlights. A traditional centrepiece for a pooja room or living room. Light wear to the frame.
       Gold content and artist have not been verified."""),

    # ---------------------------------------------------------------- Antiques
    _i("carriage-lantern", "Antique Brass Carriage Lantern", "Antiques", "Used - Good", 4_600,
       "brass oil lamp|brass diya lamp",
       """An antique-style brass lantern with a glazed front and reflector, of the kind once fixed to carriages and
       doorways. A handsome display piece for a hallway or shelf. Patina and small dents consistent with age.
       Sold for decorative use; not tested with fuel."""),
    _i("brass-compass", "Antique Brass Compass", "Antiques", "Used - Good", 3_600,
       "antique brass compass|brass compass",
       """A brass compass in the style used on ships and survey expeditions, with a clear dial and needle.
       A handsome desk piece for travellers and map lovers. Brass shows patina and fine scratches. Accuracy
       for navigation has not been tested."""),
    _i("gramophone", "Wind-Up Gramophone with Horn", "Antiques", "Used - Fair", 21_000,
       "gramophone horn|horn gramophone",
       """A wind-up gramophone with a flared horn, the iconic machine that brought recorded music into homes.
       A dramatic statement piece for a living room or café. Wear to the case and horn. The motor has not
       been serviced; records are not included."""),
    _i("typewriter", "Manual Typewriter", "Antiques", "Used - Good", 7_800,
       "antique typewriter|manual typewriter",
       """A manual typewriter with round keys and a satisfying carriage return, a favourite of writers and
       collectors alike. The keys strike and the carriage moves; a new ribbon is recommended. Light wear and
       some paint loss consistent with age."""),
    _i("sewing-machine", "Hand-Crank Sewing Machine", "Antiques", "Used - Fair", 6_200,
       "antique sewing machine|hand crank sewing machine",
       """A hand-crank sewing machine with decorative decals on a black body, as found in many homes for
       generations. A great display piece or project for a restorer. Decals worn in places. The mechanism
       has not been tested by the auction team."""),
    _i("copper-pot", "Antique Copper Water Pot", "Antiques", "Used - Good", 2_900,
       "copper pot|copper vessel",
       """An antique hand-beaten copper vessel of the kind long used for storing drinking water. Warm colour
       and visible hammer marks make it a beautiful decorative object. Dents and patina consistent with
       age. Not recommended for food use without professional re-tinning."""),
    _i("balance-scale", "Antique Brass Balance Scale", "Antiques", "Used - Good", 5_100,
       "antique balance scale brass|brass balance scale",
       """An antique brass balance scale with twin pans and a central beam, the emblem of trade and justice.
       Makes a striking display in an office or study. Patina and minor dents. Weights only as shown in the
       photo."""),

    # ---------------------------------------------------------------- Furniture
    _i("folding-armchair", "Folding Wooden Armchair", "Furniture", "Used - Good", 8_500,
       "teak chair|wooden armchair",
       """A wooden folding armchair with slatted back and arms, comfortable for reading and easy to store. Suits a
       study, veranda or reading nook. Light surface wear on the arms. Wood species has not been verified.
       Collection or delivery to be arranged by the winning bidder."""),
    _i("rocking-chair", "Bentwood Rocking Chair", "Furniture", "Used - Good", 9_200,
       "bentwood rocking chair|rocking chair",
       """A bentwood rocking chair with flowing curves and a gentle, steady rock. Perfect for a reading nook
       or veranda. Seat and frame are sound; minor finish wear. Collection or delivery to be arranged by the
       winning bidder."""),
    _i("writing-desk", "Writing Desk with Drawers", "Furniture", "Used - Good", 17_500,
       "antique writing desk|wooden writing desk",
       """A wooden writing desk with drawers for stationery and a generous work surface, ideal for a study or
       home office. Drawers run smoothly. Ring marks and light scratches to the top. Dimensions available on
       request; collection to be arranged."""),
    _i("carved-chest", "Carved Wooden Chest", "Furniture", "Used - Good", 15_000,
       "carved wooden chest|wooden chest carved",
       """A wooden storage chest with carved panels, useful at the foot of a bed or as a statement piece in a
       hallway. Hinges and lid work well. Age-related wear to edges and feet. Collection or delivery to be
       arranged."""),
    _i("side-table", "Antique Side Table with Drawer", "Furniture", "Used - Good", 6_400,
       "wooden side table|end table",
       """An antique-style wooden side table with a frieze drawer and slender cabriole legs, elegant in a hallway
       or beside an armchair. Light wear to the top and edges. Maker unknown; mirror not included. Collection
       or delivery to be arranged by the winning bidder."""),
    _i("bookcase", "Solid Wood Bookcase", "Furniture", "Used - Good", 11_800,
       "wooden bookcase|bookshelf wood",
       """A solid wood bookcase with several shelves, sturdy enough for a serious book collection. Light
       scuffs on the sides. Shelves are as shown in the photo. Heavy item: collection or delivery to be
       arranged by the winning bidder."""),
    _i("cane-chair", "Cane Lounge Chair", "Furniture", "Used - Good", 7_400,
       "cane chair|wicker chair",
       """A lounge chair with a woven cane seat, light, breathable and ideal for warm climates. Perfect for a
       balcony or sunroom. Cane is intact with minor discolouration. Collection or delivery to be arranged."""),

    # ---------------------------------------------------------------- Textiles
    _i("silk-saree", "Silk Saree with Zari Border", "Textiles", "Used - Excellent", 9_500,
       "banarasi silk|silk saree",
       """A silk saree in a rich purple with a woven zari border, the kind treasured for weddings and festive occasions.
       Lightly worn and stored carefully. Weaving centre, silk and zari content have not been laboratory-tested."""),
    _i("wool-shawl", "Hand-Woven Wool Shawl", "Textiles", "Used - Excellent", 5_600,
       "wool shawl|pashmina",
       """A hand-woven wool shawl with fine patterning, soft, warm and light enough for evening wear.
       Lovely as a gift. No visible moth damage. Fibre composition has not been tested, so no claim of pure
       pashmina is made."""),
    _i("kantha-quilt", "Kantha Embroidered Quilt", "Textiles", "Used - Good", 4_900,
       "kantha|kantha throw",
       """A kantha quilt with rows of running-stitch embroidery, the traditional Bengal craft of layering
       and stitching cloth into something soft and beautiful. Use as a throw or wall hanging. Gentle fading
       consistent with use and washing."""),
    _i("dhurrie", "Flat-Weave Cotton Dhurrie Rug", "Textiles", "Used - Good", 3_700,
       "dhurrie|cotton rug",
       """A flat-weave cotton dhurrie with a bold geometric pattern, light, reversible and easy to clean.
       Ideal for a living room or bedroom. Light wear in places. Size as shown; exact dimensions available
       on request."""),
    _i("knotted-rug", "Hand-Knotted Wool Rug", "Textiles", "Used - Good", 24_000,
       "hand-knotted rug|oriental rug",
       """A hand-knotted wool rug with an intricate medallion and border design. A warm anchor for a
       living or dining room. Even pile with light wear in the field. Origin and knot count have not been
       professionally assessed."""),
    _i("ikat-fabric", "Ikat Woven Fabric", "Textiles", "New", 2_300,
       "ikat fabric|ikat",
       """A length of ikat fabric, where the threads are resist-dyed before weaving to create softly
       blurred patterns. Suitable for cushions, a garment or a table runner. Unused. Fibre and length as
       described on request."""),
    _i("embroidered-stole", "Hand-Embroidered Cotton Stole", "Textiles", "New", 2_600,
       "phulkari|phulkari dupatta",
       """A cotton stole embroidered by hand with flowing floral motifs in soft colours. Light enough for summer evenings
       and lovely as a gift. Unused, in its original wrapping as shown."""),

    # ---------------------------------------------------------------- Fashion
    _i("leather-jacket", "Leather Jacket", "Fashion", "Used - Good", 6_900,
       "leather jacket|brown leather jacket",
       """A leather jacket with a classic cut that has softened with wear. A wardrobe staple that improves
       with age. Light creasing and scuffs consistent with use. Size as described on request; bidders
       should check measurements before bidding."""),
    _i("leather-satchel", "Leather Satchel Bag", "Fashion", "Used - Excellent", 4_300,
       "leather satchel bag|leather satchel",
       """A leather satchel with buckled straps and a roomy main compartment, ideal for a laptop and notebooks.
       Light wear at the corners. Hardware intact. No brand claim is made."""),
    _i("leather-sandals", "Handmade Leather Sandals", "Fashion", "Used - Excellent", 1_600,
       "kolhapuri chappals|leather sandals",
       """A pair of handmade leather sandals with braided straps and a toe loop, in the spirit of India's traditional
       leather footwear. Lightly worn; the leather has softened nicely. Size as described on request."""),
    _i("leather-belt", "Leather Belt with Brass Buckle", "Fashion", "Used - Excellent", 1_900,
       "fedora hat|felt hat",
       """A dark leather belt with a sculpted brass-tone buckle, a strong finishing touch for denim or tailoring. Very
       light wear. Length as described on request. No brand claim is made."""),
    _i("denim-jacket", "Vintage Denim Jacket", "Fashion", "Used - Good", 2_700,
       "denim jacket hanger|jean jacket",
       """A denim jacket with button front and chest pockets, faded naturally with years of wear. An easy
       layering piece in every season. Light fraying at the cuffs adds character. No brand claim is made."""),

    # ---------------------------------------------------------------- Jewellery
    _i("jhumka", "Pair of Jhumka Earrings", "Jewellery", "Used - Excellent", 3_200,
       "jhumka|indian earrings",
       """A pair of bell-shaped jhumka earrings with fine detailing, a much-loved classic of Indian jewellery.
       Lovely with traditional and fusion wear. Light wear. Metal content has not been hallmarked or
       assayed."""),
    _i("beaded-necklace", "Beaded Necklace with Pendant", "Jewellery", "New", 2_100,
       "kundan|kundan necklace",
       """A necklace of lilac and white beads finished with a gemstone-style pendant, elegant for evening wear. Unused.
       Bead and stone materials have not been certified."""),
    _i("glass-bangles", "Lot of Glass Bangles", "Jewellery", "New", 900,
       "glass bangles|bangles stack",
       """A cheerful lot of glass bangles in assorted colours, as shown across the photos. A bright gift for
       festivals and celebrations. Unused. Sizes vary; please check the photos for the range of colours.""",
       photos=3),
    _i("silver-cuff", "Engraved Cuff Bracelet", "Jewellery", "Used - Good", 3_800,
       "silver cuff bracelet|engraved cuff bracelet",
       """An engraved cuff bracelet with a hand-finished pattern, bold enough to wear on its own. Light surface
       scratches. Metal content has not been hallmarked or assayed; offered as a decorative piece."""),
    _i("pearl-strand", "Pearl Strand Necklace", "Jewellery", "Used - Excellent", 8_800,
       "pearl necklace|pearls",
       """A single-strand pearl necklace with a classic, timeless look. Pearls have a soft lustre and the clasp
       works securely. Whether the pearls are natural, cultured or imitation has not been tested."""),
    _i("gemstone-ring", "Gemstone Ring", "Jewellery", "Used - Excellent", 6_300,
       "gemstone ring silver|gemstone ring",
       """A ring set with a coloured gemstone in a raised setting. An elegant everyday or occasion piece.
       Light wear on the band. Stone type, metal content and size have not been certified; please ask
       for measurements."""),

    # ---------------------------------------------------------------- Watches
    _i("pocket-watch", "Antique Pocket Watch", "Watches", "Used - Good", 8_400,
       "antique pocket watch|pocket watch",
       """An antique pocket watch with a classic dial and hinged case, a reminder of an era when timekeeping
       was carried on a chain. Light wear to the case. The movement has not been serviced or tested for
       accuracy."""),
    _i("mechanical-watch", "Mechanical Wristwatch", "Watches", "Used - Good", 7_900,
       "wristwatch|vintage watch",
       """A mechanical wristwatch with a clean dial and hand-wound movement. Runs when wound, according to a
       brief check by the auction team; timekeeping accuracy has not been measured. Light scratches on the
       crystal and case. No brand claim is made."""),
    _i("porcelain-clock", "Painted Porcelain Mantel Clock", "Watches", "Used - Good", 7_200,
       "mantel clock|antique clock",
       """A porcelain mantel clock with a scrolling, hand-painted case in pink and gold around a framed dial, a charming
       piece for a mantelpiece or dressing table. Light wear to the gilding. The movement should be serviced before
       regular use."""),
    _i("pendulum-clock", "Pendulum Wall Clock", "Watches", "Used - Fair", 9_600,
       "pendulum wall clock|wall clock pendulum",
       """A pendulum wall clock with a glazed case, a reassuring tick that fills a room. A centrepiece for a
       hallway or dining room. Case wear and a little finish loss. The movement has not been serviced."""),
    _i("chronograph", "Chronograph Wristwatch", "Watches", "Used - Excellent", 12_500,
       "chronograph watch|chronograph wristwatch",
       """A chronograph wristwatch with sub-dials and stopwatch pushers, a sporty and practical design.
       Very light signs of wear. Functions have been briefly checked; accuracy has not been measured. No
       brand claim is made."""),
    _i("alarm-clock", "Twin-Bell Alarm Clock", "Watches", "Used - Good", 1_300,
       "twin bell alarm clock|bell alarm clock",
       """A twin-bell wind-up alarm clock with the unmistakable ring that woke generations. A fun, functional
       bedside piece. Light wear to the casing. Alarm and movement briefly tested; accuracy not measured."""),

    # ---------------------------------------------------------------- Musical Instruments
    _i("sitar", "Sitar", "Musical Instruments", "Used - Good", 22_000,
       "sitar|sitar instrument",
       """A sitar with a long neck, resonating gourd and sympathetic strings, the voice of Hindustani
       classical music. Suitable for a student or for display. Some wear to the finish. Strings and frets
       should be checked and adjusted by a specialist."""),
    _i("student-violins", "Pair of Student Violins", "Musical Instruments", "Used - Good", 12_000,
       "tabla|tabla drums",
       """Two student violins, as shown, ideal for siblings or a teacher's loan set. Varnish shows light wear. Bows and
       cases only as pictured. Both should be set up by a luthier before playing. Makers have not been identified."""),
    _i("bamboo-flutes", "Set of Bamboo Flutes", "Musical Instruments", "New", 2_800,
       "harmonium|indian harmonium",
       """A set of side-blown bamboo flutes in several lengths and keys, as shown, letting a learner explore different
       pitches. Unused. Keys and lengths described on request."""),
    _i("acoustic-guitar", "Acoustic Guitar", "Musical Instruments", "Used - Excellent", 8_200,
       "acoustic guitar|steel-string acoustic guitar",
       """A full-size acoustic guitar with a warm, balanced tone, a good companion for beginners and
       campfire players alike. Light pick marks. Strings should be replaced. No brand claim is made; case
       not included unless shown."""),
    _i("violin", "Violin with Bow", "Musical Instruments", "Used - Good", 9_900,
       "violin|violin instrument",
       """A violin with bow, suitable for a student building their technique. Varnish shows light wear.
       The bow will need rehairing and the instrument should be set up by a luthier before playing. Maker
       has not been identified."""),
    _i("bansuri", "Bamboo Bansuri Flute", "Musical Instruments", "New", 1_700,
       "bamboo flute|bansuri flute",
       """A bansuri, the side-blown bamboo flute of Indian classical and folk music. Light, portable and
       expressive. Unused. Key and length as described on request."""),
    _i("trumpet", "Brass Trumpet", "Musical Instruments", "Used - Good", 10_800,
       "trumpet|brass trumpet",
       """A brass trumpet with three piston valves, ideal for a school band player or hobbyist. Valves move
       freely after oiling. Light dents and lacquer wear. Mouthpiece and case only as shown."""),

    # ---------------------------------------------------------------- Sports
    _i("cricket-bat", "Willow Cricket Bat", "Sports", "Used - Good", 3_900,
       "cricket bat|cricket bat ball",
       """A willow cricket bat with a well-shaped blade and cane handle. Knocked in and used, with visible
       ball marks on the face. Ideal for club or practice cricket. Size as described on request."""),
    _i("badminton-racket", "Vintage Wooden Badminton Racket", "Sports", "Used - Fair", 1_600,
       "wooden tennis racket|vintage tennis racquet",
       """A wooden badminton racket with a laminated frame, from before the age of carbon-fibre, shown with a
       shuttlecock. A nostalgic wall decoration for a clubhouse or games room. Strings show age; sold for display."""),
    _i("cruiser-bicycle", "Vintage Cruiser Bicycle", "Sports", "Used - Good", 7_400,
       "vintage bicycle|old bicycle",
       """A vintage cruiser bicycle with swept-back handlebars, balloon tyres and full mudguards, built for relaxed rides.
       Rides after a brief check; we recommend a service before regular use. Some rust on fittings. Collection only."""),
    _i("electronic-football", "Handheld Electronic Football Game", "Vintage", "Used - Good", 2_400,
       "vintage football|old leather ball",
       """A handheld electronic football game from the early days of portable gaming, with LED players and chunky
       buttons. A fun collectable for retro-gaming fans. Light wear to the case. Batteries not included; not tested."""),
    _i("carrom-board", "Carrom Board with Coins and Striker", "Sports", "Used - Good", 2_600,
       "carrom|carrom board",
       """A carrom board with a smooth playing surface, corner pockets and a set of coins with striker, the
       game that fills Indian afternoons with friendly rivalry. Light wear to the border. Coins as shown."""),
    _i("hockey-sticks", "Set of Wooden Hockey Sticks", "Sports", "Used - Good", 2_200,
       "hockey stick|field hockey",
       """A set of wooden hockey sticks, as shown hanging on the wall, used and full of character. Great for a games
       room display or casual play. Scuffs and tape wear from use."""),

    # ---------------------------------------------------------------- Home Decor
    _i("brass-table-lamps", "Pair of Brass and Ceramic Table Lamps", "Home Decor", "Used - Excellent", 5_800,
       "brass lamp|hanging lamp",
       """A matching pair of table lamps with blue ceramic bodies and polished brass-tone fittings, ideal for either side
       of a bed or sofa. Wiring has not been tested by the auction team and should be checked by an electrician.
       Shades not included unless shown."""),
    _i("cobalt-teapot", "Cobalt-Glazed Ceramic Teapot", "Home Decor", "New", 1_900,
       "blue pottery|jaipur pottery",
       """A ceramic teapot in a deep cobalt glaze with a rounded body and generous spout, as useful on the table as it is
       on a shelf. Unused. Hand-glazed, so small variations are part of its character."""),
    _i("wall-mirror", "Ornate Wall Mirror", "Home Decor", "Used - Good", 7_300,
       "wall mirror|antique mirror",
       """A wall mirror in an ornate frame, adding light and a touch of grandeur to a hallway or living room.
       The glass is clear with slight age spotting. Frame shows light wear. Collection or delivery to be
       arranged."""),
    _i("decorative-lamp", "Decorative Fan-Shaped Table Lamp", "Home Decor", "Used - Excellent", 3_300,
       "table lamp|brass lamp",
       """A table lamp with a sculptural fan-shaped shade and patterned base, an eye-catching accent for a console or
       side table. Very light wear. Wiring has not been tested and should be checked by an electrician before use."""),
    _i("terracotta-planter", "Lot of Weathered Terracotta Pots", "Home Decor", "Used - Fair", 1_100,
       "terracotta pot|terracotta planter",
       """A lot of weathered terracotta pots in assorted sizes, as shown, with the mossy patina that garden designers
       love. Ready for herbs or succulents on a balcony. Some chips and moss staining consistent with outdoor use."""),
    _i("lantern", "Metal Lantern with Coloured Glass", "Home Decor", "Used - Excellent", 2_800,
       "moroccan lamp|metal lantern",
       """A metal lantern with coloured glass panels that throws patterned light across a room. Beautiful
       on a terrace, table or windowsill. Very light wear. Use with an LED candle for safety."""),

    # ---------------------------------------------------------------- Handcrafted
    _i("brass-globe-lamp", "Hand-Pierced Brass Globe Lamp", "Handcrafted", "New", 3_900,
       "dhokra|dokra art",
       """A globe lamp made from hand-pierced brass that scatters dappled light across walls and ceiling. Each piece is
       hand-punched, so the pattern varies slightly. Unused. Fitting as shown; wiring should be checked before use."""),
    _i("lacquered-bowls", "Lot of Lacquered Wooden Bowls", "Handcrafted", "New", 1_700,
       "channapatna|wooden toys lacquer",
       """A lot of lacquered wooden bowls with bright, glossy patterns, as shown, turned and painted by hand. Lovely for
       keys, jewellery or dry snacks. Unused. Each bowl varies slightly in colour and size."""),
    _i("bidriware", "Bidriware Vase", "Handcrafted", "Used - Excellent", 6_900,
       "bidri|bidriware",
       """A vase in the Bidri tradition of Karnataka and Telangana, a blackened alloy inlaid with gleaming
       silver-coloured patterns. A refined decorative piece. Very light handling marks. Metal content has
       not been assayed."""),
    _i("cane-basket", "Woven Cane Basket", "Handcrafted", "New", 1_100,
       "wicker basket|woven basket",
       """A hand-woven cane basket, sturdy and light, for fruit, magazines or storage. Unused. Natural
       variations in colour and weave come from hand-making."""),
    _i("papier-mache", "Hand-Painted Papier-Mâché Vase", "Handcrafted", "New", 2_400,
       "papier-mache box Kashmir|papier mache Kashmir",
       """A tall papier-mâché vase in the Kashmiri tradition, hand-painted with dense floral motifs in rich colours
       and finished with lacquer (the vase at the front of the display shown). A decorative piece; not for
       water. Unused. Artisan not individually identified."""),
    _i("kondapalli", "Lot of Kondapalli Wooden Figurines", "Handcrafted", "New", 2_200,
       "kondapalli|kondapalli toys",
       """A lot of hand-carved and painted Kondapalli figurines from Andhra Pradesh, made from light softwood
       and depicting a royal procession with horses and a palanquin, as shown. Unused. Each figure is
       individually painted."""),

    # ---------------------------------------------------------------- Vintage
    _i("vintage-suitcase", "Vintage Leather Suitcase", "Vintage", "Used - Fair", 3_400,
       "vintage suitcase|old leather suitcase",
       """A vintage suitcase with leather trim, sturdy handle and latches, a stylish prop, coffee-table base
       or storage piece. Scuffs, travel marks and a little lining wear. Latches function."""),
    _i("pressure-lantern", "Vintage Kerosene Pressure Lantern", "Vintage", "Used - Fair", 2_300,
       "petromax|kerosene lantern",
       """A kerosene pressure lantern of the kind that once lit shops, weddings and village fairs. A rugged
       display piece. Rust and dents consistent with age. Not tested with fuel; sold for decorative use."""),
    _i("glass-bottles", "Lot of Vintage Glass Bottles", "Vintage", "Used - Good", 1_200,
       "vintage bottles|old glass bottles",
       """A lot of vintage glass bottles in assorted shapes and tints, as shown across the photos. Lovely on a
       sunny windowsill or as vases. Light surface wear and occasional bubbles in the glass.""", photos=2),
    _i("film-projector", "Vintage Film Projector", "Vintage", "Used - Fair", 8_800,
       "film projector|movie projector",
       """A vintage film projector with reel arms and lens, from the days of home movie nights and school
       film shows. A great display piece. Sold untested; the lamp and belts may need replacement."""),
    _i("tiffin-carrier", "Stainless Steel Tiffin Carrier", "Vintage", "Used - Good", 900,
       "tiffin|tiffin box",
       """A stacked tiffin carrier with a clip-together frame, the lunch box that has fed offices across India
       for generations. Clean and ready to use. Light scratches."""),

    # ---------------------------------------------------------------- Tech Accessories
    _i("mechanical-keyboard", "Mechanical Keyboard", "Tech Accessories", "Used - Excellent", 4_600,
       "mechanical keyboard|keyboard keys",
       """A mechanical keyboard with individually switched keys for satisfying, precise typing. Keycaps are
       clean with light shine on the most used keys. Layout as shown. Cable included; switch type described
       on request."""),
    _i("headphones", "Over-Ear Headphones", "Tech Accessories", "Used - Excellent", 3_900,
       "headphones|over ear headphones",
       """Over-ear headphones with cushioned ear cups and adjustable headband, for comfortable long
       listening sessions. Ear pads in good condition. No brand claim is made; cable only as shown."""),
    _i("portable-speaker", "Portable Speaker", "Tech Accessories", "Used - Good", 2_500,
       "portable speaker|speaker",
       """A portable speaker for music at home or outdoors. Light scuffs to the casing. Connectivity and
       battery life have not been measured; charging cable only as shown."""),
    _i("computer-mouse", "Ergonomic Computer Mouse", "Tech Accessories", "Used - Excellent", 900,
       "computer mouse|optical mouse",
       """A computer mouse with a comfortable shape for everyday work. Buttons click crisply and the sensor
       tracks smoothly according to a brief check. Light wear."""),
    _i("wooden-laptop-stand", "Hand-Made Wooden Laptop Stand", "Tech Accessories", "New", 2_200,
       "laptop stand|laptop riser",
       """A hand-made wooden laptop stand that raises the screen to a healthier viewing height and lets air flow under
       the machine. Simple, sturdy and warm-looking on a desk. Unused. Dimensions on request."""),
    _i("external-drive", "External Hard Drive", "Tech Accessories", "Used - Good", 2_000,
       "external hard drive|portable hard disk",
       """An external hard drive for backups and file storage. It has been securely wiped and is supplied
       empty. Capacity and interface as described on request. Cable only as shown."""),
]


def bucket(index: int) -> str:
    """Deterministic status mix: ~57% live, ~29% upcoming, ~14% closed."""
    r = index % 7
    return "closed" if r == 6 else "scheduled" if r in (2, 4) else "live"


assert len({i.key for i in ITEMS}) == len(ITEMS), "duplicate catalog keys"
