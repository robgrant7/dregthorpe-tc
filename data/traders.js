/*
 * DREGTHORPE TOWN COUNCIL — LOCAL TRADERS DIRECTORY DATA
 *
 * HOW TO ADD A NEW ADVERTISER:
 * 1. Optional: add a photo to images/ (rendered in monochrome print style).
 * 2. Append an object to `businesses` below:
 *      category: "food-drink" | "trades" | "shops" | "services"
 *      size:     "half" | "quarter"
 *      layout:   "split-photo" | "dark-header" | "washed-bg" | "plain-box"
 * 3. Keep wording brief and matter-of-fact, as printed in a parish booklet.
 */

window.DREGTHORPE_TRADERS = {
  edition: "Winter 2026–27",
  categories: [
    { id: "food-drink", label: "Food & Drink" },
    { id: "trades", label: "Plumbers, Electricians & Trades" },
    { id: "shops", label: "Shops & Suppliers" },
    { id: "services", label: "Services & Professions" }
  ],
  businesses: [
    {
      id: "keith-brisps-beef-crisps",
      category: "food-drink",
      size: "half",
      layout: "split-photo",
      name: "KEITH BRISPS' BEEF CRISPS",
      subhead: "Hand-Cooked Potato Crisps · Est. 1974",
      formerly: "(Formerly K. & A. Brisps Ltd., 1974–2011)",
      image: "images/brisps-advert.jpg",
      imageAlt: "Packets of Keith Brisps' Beef Crisps on a pub bar",
      bullets: [
        "Beef, Extra Beef & Plain",
        "48-pack club cases & loose cartons",
        "Local morning deliveries Mon–Thu",
        "Cash on delivery or monthly ledger",
        "No minimum order for clubs or pubs"
      ],
      note: "Still frying at Old Foundry Yard. Please ring before calling at the unit as the shutter sticks in cold weather.",
      phone: "01632 960174",
      address: "Unit 4, Old Foundry Yard, Dregthorpe",
      smallprint: "Made with beef-style seasoning. Store dry; do not leave in damp cellars longer than 6 weeks."
    },
    {
      id: "albert-crump-sweeps",
      category: "trades",
      size: "quarter",
      layout: "amateur",
      name: "A. J. CRUMP",
      subhead: "CHIMNEY SWEEP & PEST REMOVAL",
      formerly: "Clean brush & vacuum — sheets laid",
      bullets: [
        "Open fires, stoves & blocked flues",
        "Jackdaws, wasps & dead pigeons removed",
        "Smoke tests & cowls fitted",
        "Rats, mice & cellar/loft clearances",
        "Priest holes & bricked-up voids — £50 extra"
      ],
      note: "Covering Dregthorpe, Bank End & Low Moor. No work undertaken at No. 14 Slag Heap Lane. Leave a message if no answer I am usually up a ladder.",
      phone: "01632 960264 / 07700 900812",
      address: "Bank End, Dregthorpe",
      smallprint: "Cash preferred. No VAT. Certificates written out on request."
    },
    {
      id: "calder-way-skips",
      category: "trades",
      size: "quarter",
      layout: "dark-header",
      name: "CALDER WAY SKIPS & METALS",
      subhead: "Skip Hire · Scrap Metal · Site Clearance",
      note: "4yd, 8yd & roll-on skips dropped same day where possible. Copper, lead, brass & redundant plant weighed on site. No asbestos, no tyres, no fridge freezers unless already degassed.",
      formerly: "(ID required on all lead and cable weigh-ins since 2022)",
      phone: "01632 960142 / 07700 900142",
      address: "Plot 3, Calder Way Trading Estate, Dregthorpe",
      smallprint: "Licensed waste carrier. Strictly no tipping outside the gates after 5pm (cameras on)."
    }
  ]
};
