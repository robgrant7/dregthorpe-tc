/*
 * DREGTHORPE TOWN COUNCIL — COMMUNITY NOTICEBOARD DATA
 *
 * HOW TO ADD A NEW NOTICE:
 * 1. Find the section below (small-ads, lost-found, clubs-events, or services-trades).
 * 2. Paste a new object into its notices array:
 *    {
 *      ref: "NB/26/055",       // optional — auto-generated if omitted
 *      title: "Notice Heading",
 *      body: "Notice wording...",
 *      format: "postcard",     // optional: "postcard" | "typed" | "flyer" | "trade" | "official"
 *      postedBy: "Clerk",      // optional — defaults to "Clerk"
 *      expires: "Indefinite"   // optional — defaults to "Indefinite"
 *    }
 * 3. Save and commit — noticeboard.html updates the notices and counts automatically.
 */

window.DREGTHORPE_NOTICEBOARD = [
  {
    id: "small-ads",
    title: "Small Ads & Items For Sale",
    notices: [
      {
        ref: "NB/26/041",
        format: "postcard",
        title: "Pride Go-Go Mobility Scooter (3-Wheel)",
        body: "Good battery, new tyres, basket included. Slightly pulls to the left. Only driven to the chemist and back. Previous owner no longer requires. £180 ONO. Call Derek after 6pm (no withheld numbers).",
        postedBy: "Derek T.",
        expires: "Until sold"
      },
      {
        ref: "NB/26/042",
        format: "typed",
        title: "28 Unmarked Pallets & Assorted Corrugated Iron",
        body: "Ideal for allotment fencing or temporary shaft covering. Must be collected from behind the old abattoir before the bailiffs arrive on Thursday. Free to anyone with a flatbed.",
        postedBy: "Annexe Slot",
        expires: "Thursday 09:00"
      },
      {
        ref: "NB/26/043",
        format: "postcard",
        title: "Job Lot: 400 Tins of Oxtail Soup (Best Before Nov 2019)",
        body: "Slightly dented, labels missing off half, stored in a dry cellar. £25 the lot or swap for a working strimmer.",
        postedBy: "Enquire at No. 9",
        expires: "Indefinite"
      },
      {
        ref: "NB/26/044",
        format: "typed",
        title: "Single Wedding Ring (9ct Gold, Engraved \"Always, B.\")",
        body: "Found in the filter grate at the municipal swimming baths. Will trade for two bags of smokeless coal or a decent pair of size 10 steel-toe wellingtons.",
        postedBy: "Baths Attendant",
        expires: "30 days"
      }
    ]
  },
  {
    id: "lost-found",
    title: "Lost, Found & Sightings",
    notices: [
      {
        ref: "NB/26/045",
        format: "flyer",
        kicker: "MISSING BIRD",
        title: "Missing Pigeon — \"Norman\"",
        body: "Blue chequer cock, ring number NEHU-24-8819. Last seen heading toward the cooling towers in heavy drizzle. Will not return if whistle is blown. Modest reward (cash, no questions).",
        postedBy: "B. Sutcliffe",
        expires: "Until found"
      },
      {
        ref: "NB/26/046",
        format: "official",
        kicker: "FOUND PROPERTY",
        title: "Found: Set of Keys on a Brass Foundry Fob",
        body: "Discovered near the memorial bench overlooking the quarry. Includes one Yale, two mortice, and a small key that does not fit any known lock in the parish. Claim from the Town Hall annexe (alternate Tuesdays only).",
        postedBy: "Deputy Clerk",
        expires: "Alternate Tuesdays"
      },
      {
        ref: "NB/26/047",
        format: "typed",
        title: "Unidentified Fluid in Back Lane Behind Inkwell Terrace",
        body: "Would whoever is tipping warm, sweet-smelling grey liquid down the surface drain please desist. It has stripped the paint off Mrs. Higgins's wheelie bin and the crows will not go near it.",
        postedBy: "Mrs. Higgins",
        expires: "Pending Drain Insp."
      }
    ]
  },
  {
    id: "clubs-events",
    title: "Clubs, Societies & Local Events",
    notices: [
      {
        ref: "NB/26/048",
        format: "flyer",
        kicker: "WEEKLY SOCIAL",
        title: "St Jude’s Grief & Bingo Club",
        body: "Every Wednesday, 19:00–21:00 in the Church Hall (bring a cardigan, boiler still awaiting part). Eyes down at 19:15 sharp. This week's star prize: a £10 voucher for Gallowgate Monumental Masons and a tin of shortbread.",
        postedBy: "Church Hall Cttee",
        expires: "Ongoing"
      },
      {
        ref: "NB/26/049",
        format: "flyer",
        kicker: "PUBLIC LECTURE",
        title: "Dregthorpe Historical Society — Monthly Lecture",
        body: "\"1926–2026: A Century of Unexplained Subsidence on the North Ward.\" Speaker: Mr. A. Thwaite. Admission £1.50 (includes lukewarm tea and one Rich Tea biscuit). Note: Attendees must sign the indemnity waiver at the door.",
        postedBy: "Hon. Secretary",
        expires: "End of Month"
      },
      {
        ref: "NB/26/050",
        format: "typed",
        title: "Municipal Warm Bank & Soup Kitchen",
        body: "Open Thursdays 11:00–14:00 at the Miners' Welfare Institute. Silence must be observed during the 12:00 siren test. Do not bring bags larger than a standard carrier.",
        postedBy: "Welfare Stewards",
        expires: "Winter Rota"
      },
      {
        ref: "NB/26/051",
        format: "official",
        kicker: "PARISH NOTICE",
        title: "Bell-Ringing Practice Cancelled",
        body: "Due to structural concerns in the belfry and the ongoing dispute with the diocese, St Jude's bells will not be rung until further notice. A recording will be played through a loudhailer from the lychgate on Sundays.",
        postedBy: "Vestry Clerk",
        expires: "Further Notice"
      }
    ]
  },
  {
    id: "services-trades",
    title: "Services & Trades",
    notices: [
      {
        ref: "NB/26/052",
        format: "trade",
        kicker: "ESTABLISHED 1963",
        title: "Gallowgate Discreet House Clearances",
        body: "Bereavements, sudden departures, and condemned properties cleared within 4 hours. We take everything: furniture, floorboards, correspondence, unlabelled jars. Cash paid for pre-1970 tools and dental gold.",
        postedBy: "Paid Trade Slip",
        expires: "Annual"
      },
      {
        ref: "NB/26/053",
        format: "trade",
        kicker: "LOCAL TRADESMAN",
        title: "A. J. Crump — Chimney Sweep & Vermin Control",
        body: "Soot, jackdaws, rats, and unspecified scratchings behind skirting boards dealt with. Smoke tests carried out. No work undertaken at No. 14 Slag Heap Lane.",
        postedBy: "Paid Trade Slip",
        expires: "Annual"
      },
      {
        ref: "NB/26/054",
        format: "postcard",
        title: "Private Tuition: Arithmetic & Basic Literacy",
        body: "Retired colliery clerk offers evening lessons for adults wishing to read their own utility bills and tenancy agreements. £4 per hour. Bring your own pencil.",
        postedBy: "E. Bramwell",
        expires: "Indefinite"
      }
    ]
  }
];
