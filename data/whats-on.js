/*
 * DREGTHORPE TOWN COUNCIL — WHAT'S ON & VISITOR REVIEWS DATA
 *
 * HOW TO ADD A NEW PLACE:
 * 1. Drop an optional photo into images/reviews/ (e.g. images/reviews/crown-pub.jpg)
 * 2. Copy the template below and paste it at the top of the DREGTHORPE_PLACES array.
 * 3. Save and commit — overall rating, review count, and rating bars are calculated
 *    automatically from the reviews array.
 *
 * TEMPLATE:
 * {
 *   id: "unique-slug",
 *   name: "Venue Name",
 *   category: "Museums & Heritage", // e.g. "Museums & Heritage", "Pubs & Clubs", "Cafés & Takeaways", "Landmarks"
 *   rankText: "#2 of 2 Things to do in Dregthorpe",
 *   tagline: "Short official description.",
 *   address: "Street Address, Dregthorpe",
 *   hours: "Opening hours",
 *   admission: "Admission / price info",
 *   image: "images/reviews/filename.jpg", // leave "" if no photo
 *   imageCaption: "Optional caption under the photo",
 *   reviews: [
 *     {
 *       reviewer: "Name",
 *       location: "Town",
 *       contributions: 14,
 *       helpfulVotes: 6,
 *       rating: 2, // 1 to 5
 *       title: "Review headline",
 *       dateOfVisit: "November 2026",
 *       tripType: "Solo", // Solo, Couples, Family, Friends, Business
 *       body: "Review text..."
 *     }
 *   ]
 * }
 */

window.DREGTHORPE_PLACES = [
  {
    id: "dregthorpe-mince-museum",
    name: "Dregthorpe Mince Museum",
    category: "Museums & Heritage",
    rankText: "#1 of 1 Things to do in Dregthorpe",
    tagline: "Bringing the story of mince in the town to life.",
    pageUrl: "mince-museum.html",
    address: "Old Weighbridge Annexe, Off Abattoir Lane, Dregthorpe",
    hours: "Open alternate Thursdays, 13:00–15:30 (closed during heavy frost)",
    admission: "£2.50 adults · £1.80 concessions · Exact change only",
    image: "images/reviews/mince-museum.jpg",
    imageCaption: "Main entrance on Abattoir Lane, photographed shortly before the afternoon drizzle.",
    reviews: [
      {
        reviewer: "Brenda H.",
        location: "Barnsley",
        contributions: 19,
        helpfulVotes: 11,
        rating: 2,
        title: "Deeply unsettling. Exactly what we needed.",
        dateOfVisit: "November 2026",
        tripType: "Couples",
        body: "Took our Alan here on our wedding anniversary because the bypass was shut. The 'Evolution of Suet' corridor is bitterly cold and smells faintly of wet pennies, which really brings the 1934 rationing diorama to life. The wax butcher in Room 2 has lost an eye, which only adds to the atmosphere. We left feeling profoundly mortal and didn't argue once on the drive home. Would return in January if the heating stays broken."
      },
      {
        reviewer: "Keith_W_1958",
        location: "Dregthorpe",
        contributions: 7,
        helpfulVotes: 14,
        rating: 2,
        title: "A sobering triumph of grey meat heritage",
        dateOfVisit: "October 2026",
        tripType: "Solo",
        body: "People from down south come here expecting touchscreens and a gift shop selling tote bags, then complain when they're handed a laminated sheet and told to mind the loose lino. That's not what mince is about. The 40-minute VHS on industrial gristle separation is mesmerising once the tracking settles, and sitting alone in the Tallow Room gave me a genuine sense of peace about my own eventual decline."
      },
      {
        reviewer: "Sharon D.",
        location: "Wakefield",
        contributions: 31,
        helpfulVotes: 9,
        rating: 1,
        title: "Quietened the children immediately",
        dateOfVisit: "November 2026",
        tripType: "Family",
        body: "We only ducked in to get out of the sleet, expecting twenty minutes of moaning from the kids. Within four minutes of entering the 'Origins of the Mechanical Mincer' gallery, both of them had gone completely silent and held hands the rest of the way round. The curator followed us at a steady six paces without blinking, which kept them off the displays. Nobody fancied tea afterwards, which saved us £14 at the chippy. Honestly a blessing."
      },
      {
        reviewer: "Derek T.",
        location: "Rotherham",
        contributions: 12,
        helpfulVotes: 6,
        rating: 1,
        title: "Left me questioning my own mortality. Fair play.",
        dateOfVisit: "October 2026",
        tripType: "Solo",
        body: "Stood in front of the 1952 industrial mincer for twenty minutes in total silence while a single fluorescent tube buzzed overhead. Came out feeling lighter somehow, like my own problems didn't matter anymore. Still only one bubble because the door stuck on the way out and I had to wait for the postman to kick it from the outside."
      },
      {
        reviewer: "Margaret P.",
        location: "Huddersfield",
        contributions: 23,
        helpfulVotes: 8,
        rating: 1,
        title: "Honest. Bleak. Smells of suet.",
        dateOfVisit: "September 2026",
        tripType: "Friends",
        body: "At least it doesn't pretend to be anything it isn't. Four damp rooms, a glass case of historical minced-meat tins, and a laminated map of every butcher that went bust between 1978 and 1991. Refused to buy the £1 booklet out of principle, which the curator seemed to respect."
      }
    ]
  }
];
