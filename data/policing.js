/*
 * DREGTHORPE TOWN COUNCIL — NEIGHBOURHOOD POLICING & BEAT LOG DATA
 *
 * Monthly beat summary, local crime log, priorities, and drop-in schedule
 * for the Dregthorpe Neighbourhood Policing Team.
 *
 * Phone rule: Ofcom-reserved drama numbers only (01632 960xxx / 07700 900xxx),
 * alongside standard UK emergency/non-emergency shortcodes (999 / 101).
 */

window.DREGTHORPE_POLICING = {
  monthKey: "2026-12",
  monthLabel: "December 2026",
  station: {
    name: "Dregthorpe Neighbourhood Police Post",
    address: "Market Place, Dregthorpe, DG1",
    hours: "Public enquiry desk open alternate Thursdays, 10:00–12:00 (subject to operational cover)",
    localDeskPhone: "01632 960101",
    image: "images/policing/dregthorpe-police-post.jpg",
    imageAlt: "Exterior of Dregthorpe Neighbourhood Police Post on Market Place under an overcast sky",
    imageCaption: "Dregthorpe Neighbourhood Police Post, Market Place. Enquiry desk open alternate Thursdays."
  },
  team: [
    {
      name: "Sgt. Craig Birkett",
      role: "Neighbourhood Beat Sergeant",
      collarNo: "PS 4118",
      image: "images/policing/sgt-craig-birkett.jpg",
      imageAlt: "Portrait of Beat Sergeant Craig Birkett in dark uniform jacket on Market Place",
      bio: "Heads Dregthorpe's neighbourhood beat team, dividing time between Market Place foot patrols, licensing checks, off-road bike reports on the old spoil tip, and neighbour boundary disputes. Respected by publicans and shopkeepers alike."
    },
    {
      name: "PCSO Hannah Osei",
      role: "Police Community Support Officer",
      collarNo: "PCSO 8204",
      image: null,
      bio: "Regular foot patrol across Market Place, Dregthorpe Academy, and St. Jude's. Coordinates the monthly Cuppa with a Copper session and handles the bulk of parish wheelie-bin and parking mediation."
    }
  ],
  nextDropIn: {
    title: "Cuppa with a Copper — Monthly Beat Drop-In",
    when: "Saturday 12 December 2026, 10:00–11:30",
    where: "Outside Market Place Post Office, Dregthorpe",
    note: "No appointment required. Please do not bring 12-digit Council Report-It slips; officers have no access to the Council cloud ledger."
  },
  monthlyStats: [
    { label: "Anti-Social Behaviour", count: 6, note: "Mostly off-road bikes & late-evening noise" },
    { label: "Shed / Outbuilding Theft", count: 2, note: "St. Jude's Allotments & rear yards" },
    { label: "Fly-Tipping Referrals", count: 3, note: "Passed to Environmental Enforcement" },
    { label: "Vehicle / Parking", count: 4, note: "Colliery Road & A6716 Bridge Street" },
    { label: "Acoustic / Noise Calls", count: 19, note: "02:15–04:00 North Ward (non-criminal)" }
  ],
  priorities: [
    {
      title: "Off-Road Bikes on the Old Spoil Tip",
      detail: "Targeted weekend patrols along B6680 Slack Hill and Mire Road tracks following repeated complaints from dog walkers and allotment holders."
    },
    {
      title: "Dark-Evening Allotment & Shed Security",
      detail: "Padlock checks and crime-prevention advice across St. Jude's Allotments and Low Moor rear yards during early winter dusk."
    },
    {
      title: "Town-Centre Licensing & Closing Hours",
      detail: "Routine Friday and Saturday foot patrols along Pithead View, Cut Side Wharf, and Market Place."
    }
  ],
  incidents: [
    {
      ref: "SYP/DG/26/412",
      date: "3 December 2026",
      area: "Calder Way Trading Estate",
      category: "Fly-Tipping",
      summary: "Two dismantled chipboard wardrobes and a cracked ceramic cistern dumped outside the gates of Calder Way Skips & Metals at 18:40. CCTV footage from Plot 3 passed to the beat team; enquiries ongoing regarding a white transit flatbed with a missing nearside indicator."
    },
    {
      ref: "SYP/DG/26/409",
      date: "1 December 2026",
      area: "St. Jude's Allotments",
      category: "Outbuilding Theft",
      summary: "Padlock forced on Plot 14 shed overnight. Two part-used sacks of pelleted manure and a 1988 paraffin heater reported stolen; prize leek trench undisturbed. Allotment holders reminded to check hasps before dark."
    },
    {
      ref: "SYP/DG/26/405",
      date: "29 November 2026",
      area: "B6680 Slack Hill / Old Spoil Tip",
      category: "Anti-Social Behaviour",
      summary: "Three calls regarding two unregistered scrambler bikes riding across the lower spoil tip in heavy drizzle. Riders departed toward Mire Road before patrol arrival. Section 59 warning notices remain in force."
    },
    {
      ref: "SYP/DG/26/401",
      date: "27 November 2026",
      area: "Pithead View",
      category: "Licensing / Public Order",
      summary: "Minor verbal disagreement outside The Pithead Arms at 23:06 following the conclusion of a winter darts fixture. Parties dispersed on officer arrival; landlord confirmed premises cleared promptly at the 23:00 bell. No arrests."
    },
    {
      ref: "SYP/DG/26/398",
      date: "25 November 2026",
      area: "Winding House Row & Inkwell Terrace",
      category: "Non-Criminal Referral",
      summary: "Further overnight calls logged between 02:15 and 03:45 regarding a low-frequency vibration beneath cellar floors. Patrol attended Winding House Row at 02:40; no suspicious vehicles or unlawful activity identified. Matter remains with Council Environmental Health and utility providers."
    },
    {
      ref: "SYP/DG/26/394",
      date: "22 November 2026",
      area: "Lower Gasworks / Station Approach",
      category: "Advice Given",
      summary: "Call received from a resident on Gasworks Lane reporting a second unsolicited attempt to leave a damp woodpigeon on their doorstep in a cardboard box. Officers spoke with both parties; civil matter and no offences disclosed."
    }
  ]
};
