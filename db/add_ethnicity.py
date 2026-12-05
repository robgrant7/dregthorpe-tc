"""
Add ONS-aligned `ethnicity` column to `people` in db/dregthorpe.db and
harmonise background household names so families are culturally coherent
and roughly reflect a former South/West Yorkshire mining town.

Preserves all 12 councillors and 40 named town figures (notoriety >= 60).

Usage:
  python db/add_ethnicity.py
"""

from __future__ import annotations

import pathlib
import random
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "dregthorpe.db"

# Realistic South/West Yorkshire town ONS census proportions
ETHNICITY_WEIGHTS = [
    ("White British", 90.0),
    ("Asian / British Asian", 4.2),
    ("White Other", 3.3),
    ("Mixed / Multiple Ethnic Groups", 1.3),
    ("Black / Black British", 1.2),
]

NAME_POOLS = {
    "White British": {
        "surnames": [
            "Armitage", "Ashworth", "Atkinson", "Baines", "Barker", "Batty", "Beaumont",
            "Birkett", "Blackburn", "Booth", "Bottomley", "Bramall", "Bramwell", "Briggs",
            "Broadbent", "Brook", "Butterfield", "Cawthorne", "Chadwick", "Clegg", "Coates",
            "Collier", "Cooper", "Craddock", "Crawshaw", "Crossley", "Denton", "Dickinson",
            "Dixon", "Dransfield", "Earnshaw", "Eastwood", "Ellis", "Firth", "Fletcher",
            "Gaskell", "Gledhill", "Greenwood", "Haigh", "Hall", "Halliwell", "Hanson",
            "Hargreaves", "Harrison", "Hartley", "Heaton", "Hepworth", "Heywood", "Higgins",
            "Hinchliffe", "Hirst", "Hodgson", "Holdsworth", "Holroyd", "Horner", "Hoyle",
            "Ibbotson", "Illingworth", "Jackson", "Jowett", "Kaye", "Kenyon", "Kershaw",
            "Knowles", "Lawton", "Laycock", "Lee", "Lister", "Liversidge", "Lockwood",
            "Lomax", "Lumb", "Mallinson", "Marsden", "Marshall", "Mellor", "Metcalfe",
            "Midgley", "Milner", "Mitchell", "Moorhouse", "Mosley", "Naylor", "Newsome",
            "Nixon", "Noble", "North", "O'Connor", "Oldroyd", "Parkin", "Peacock", "Pearson",
            "Pendlebury", "Pickles", "Pilling", "Pollard", "Priestley", "Radcliffe", "Ramsden",
            "Rawson", "Redfern", "Rhodes", "Richardson", "Riley", "Roberts", "Robinson",
            "Roebuck", "Roper", "Rowbottom", "Schofield", "Senior", "Shaw", "Shepherd",
            "Shuttleworth", "Slater", "Smith", "Spencer", "Stansfield", "Stead", "Stones",
            "Stringer", "Sugden", "Sutcliffe", "Swallow", "Sykes", "Tattersall", "Taylor",
            "Tempest", "Thackray", "Thompson", "Thornton", "Thwaite", "Tinker", "Townend",
            "Turner", "Wadsworth", "Wainwright", "Walker", "Walton", "Ward", "Waterhouse",
            "Watson", "Webster", "Whitaker", "Whitehead", "Whiteley", "Wigglesworth",
            "Wilkinson", "Wilson", "Wood", "Woodhead", "Wroe", "Yates",
        ],
        "male_old": [
            "Alan", "Albert", "Arthur", "Barry", "Bernard", "Brian", "Clive", "Colin",
            "David", "Dennis", "Derek", "Donald", "Douglas", "Edward", "Eric", "Frank",
            "Geoffrey", "George", "Gordon", "Graham", "Harold", "Ian", "John", "Keith",
            "Kenneth", "Kevin", "Leonard", "Malcolm", "Martin", "Michael", "Neil", "Nigel",
            "Norman", "Paul", "Peter", "Philip", "Raymond", "Richard", "Robert", "Roger",
            "Ronald", "Roy", "Stanley", "Stephen", "Stuart", "Terry", "Trevor", "Walter", "William",
        ],
        "male_mid": [
            "Adam", "Andrew", "Anthony", "Ben", "Carl", "Chris", "Craig", "Damian",
            "Daniel", "Darren", "Dean", "Gareth", "Gary", "Gavin", "James", "Jamie",
            "Jason", "Jonathan", "Karl", "Lee", "Liam", "Luke", "Marc", "Mark",
            "Matthew", "Nathan", "Nicholas", "Richard", "Robert", "Ryan", "Sam", "Scott",
            "Sean", "Shaun", "Simon", "Steven", "Thomas", "Wayne",
        ],
        "male_young": [
            "Alfie", "Archie", "Arthur", "Ben", "Callum", "Charlie", "Connor", "Daniel",
            "Dylan", "Ethan", "Finley", "Freddie", "George", "Harry", "Henry", "Isaac",
            "Jack", "Jacob", "Jake", "Joe", "Josh", "Kieran", "Leo", "Liam", "Logan",
            "Lucas", "Mason", "Max", "Noah", "Oliver", "Oscar", "Owen", "Reece", "Sam",
            "Theo", "Thomas", "Toby",
        ],
        "female_old": [
            "Ann", "Anne", "Barbara", "Beryl", "Betty", "Brenda", "Carol", "Christine",
            "Cynthia", "Denise", "Diane", "Doreen", "Dorothy", "Edna", "Eileen", "Elaine",
            "Elizabeth", "Eunice", "Evelyn", "Gillian", "Glenda", "Hazel", "Heather",
            "Helen", "Irene", "Janet", "Janice", "Jean", "Joan", "Joyce", "Judith",
            "June", "Kathleen", "Linda", "Lorraine", "Margaret", "Marilyn", "Marjorie",
            "Mary", "Maureen", "Mavis", "Norma", "Pamela", "Patricia", "Pauline", "Rita",
            "Rosemary", "Sandra", "Sharon", "Sheila", "Shirley", "Susan", "Sylvia", "Valerie", "Wendy",
        ],
        "female_mid": [
            "Alison", "Amanda", "Angela", "Beverley", "Caroline", "Catherine", "Charlotte",
            "Claire", "Dawn", "Deborah", "Donna", "Emma", "Fiona", "Gemma", "Hannah",
            "Hayley", "Helen", "Joanne", "Julie", "Karen", "Kate", "Katie", "Kelly",
            "Kerry", "Laura", "Lauren", "Leanne", "Lisa", "Louise", "Lucy", "Marie",
            "Melanie", "Michelle", "Natalie", "Nicola", "Rachel", "Rebecca", "Samantha",
            "Sarah", "Stacey", "Stephanie", "Tracey", "Victoria",
        ],
        "female_young": [
            "Abigail", "Alice", "Amelia", "Ava", "Bethany", "Charlotte", "Chloe", "Daisy",
            "Eleanor", "Ella", "Ellie", "Emily", "Esme", "Evie", "Freya", "Grace",
            "Hannah", "Harper", "Hollie", "Imogen", "Isabella", "Isla", "Ivy", "Jade",
            "Jessica", "Katie", "Leah", "Lily", "Lucy", "Maisie", "Megan", "Mia",
            "Millie", "Molly", "Olivia", "Paige", "Phoebe", "Poppy", "Rosie", "Ruby",
            "Scarlett", "Sienna", "Sophie",
        ],
    },
    "Asian / British Asian": {
        "surnames": [
            "Ahmed", "Akhtar", "Ali", "Bhatti", "Choudhury", "Hussain", "Iqbal",
            "Khan", "Mahmood", "Patel", "Raza", "Shah", "Singh", "Kaur", "Malik",
        ],
        "male_old": ["Mohammed", "Abdul", "Rashid", "Harish", "Rajinder", "Tariq", "Iqbal", "Ashok"],
        "male_mid": ["Imran", "Tariq", "Parvez", "Kamran", "Faisal", "Sajid", "Deepak", "Vikram", "Bilal", "Naveed"],
        "male_young": ["Zain", "Ayaan", "Ibrahim", "Yusuf", "Hamza", "Rohan", "Aarav", "Adam", "Daniel", "Sami"],
        "female_old": ["Nasreen", "Parveen", "Shahnaz", "Sunita", "Meena", "Yasmin", "Razia", "Kiran"],
        "female_mid": ["Aisha", "Farah", "Nadia", "Priya", "Sadia", "Samina", "Anjali", "Rukhsana", "Shabana"],
        "female_young": ["Aisha", "Amira", "Zara", "Maya", "Inaya", "Anaya", "Hana", "Layla", "Sana", "Diya"],
    },
    "White Other": {
        "surnames": [
            "Kowalski", "Nowak", "Zielinski", "Wisniewski", "Kaminski", "Lewandowski",
            "Wojcik", "Kaczmarek", "Mazur", "Dabrowski", "Novak", "Horvat",
        ],
        "male_old": ["Jan", "Andrzej", "Stanislaw", "Jerzy", "Tadeusz"],
        "male_mid": ["Piotr", "Marek", "Tomasz", "Pawel", "Krzysztof", "Lukasz", "Michal", "Marcin"],
        "male_young": ["Jakub", "Kacper", "Filip", "Oskar", "Antoni", "Jan", "Adam", "Mateusz"],
        "female_old": ["Maria", "Krystyna", "Halina", "Barbara", "Danuta"],
        "female_mid": ["Aneta", "Katarzyna", "Agnieszka", "Magdalena", "Monika", "Anna", "Joanna", "Beata"],
        "female_young": ["Zofia", "Maja", "Hanna", "Lena", "Julia", "Alicja", "Amelia", "Natalia"],
    },
    "Black / Black British": {
        "surnames": [
            "Osei", "Mensah", "Boateng", "Adeyemi", "Okafor", "Campbell", "Grant", "Williams", "Clarke",
        ],
        "male_old": ["Winston", "Trevor", "Samuel", "Kwame", "Joseph"],
        "male_mid": ["Marcus", "Devon", "Samuel", "David", "Daniel", "Nathan", "Michael", "Andre"],
        "male_young": ["Micah", "Elijah", "Caleb", "Noah", "Joshua", "Zion", "Ethan", "Isaiah"],
        "female_old": ["Grace", "Joy", "Esther", "Patience", "Florence"],
        "female_mid": ["Hannah", "Naomi", "Rachel", "Abigail", "Simone", "Chantal", "Ruth", "Sarah"],
        "female_young": ["Amara", "Naomi", "Chloe", "Zara", "Maya", "Aria", "Grace", "Lydia"],
    },
    "Mixed / Multiple Ethnic Groups": {
        "surnames": [
            "Shaw", "Clarke", "Campbell", "Ellis", "Taylor", "Harrison", "Khan", "Patel", "Walker", "Reid",
        ],
        "male_old": ["David", "Paul", "Michael", "Anthony", "Graham"],
        "male_mid": ["Daniel", "Marcus", "Ryan", "Adam", "Sam", "Liam", "Nathan", "Jordan"],
        "male_young": ["Noah", "Leo", "Kai", "Theo", "Lucas", "Isaac", "Owen", "Ethan"],
        "female_old": ["Diane", "Sandra", "Christine", "Helen", "Susan"],
        "female_mid": ["Hannah", "Lauren", "Rebecca", "Chloe", "Natalie", "Maya", "Sarah"],
        "female_young": ["Maya", "Sienna", "Amara", "Layla", "Chloe", "Freya", "Zara", "Mia"],
    },
}

NAMED_ETHNICITY_OVERRIDES = {
    ("Tariq", "Mahmood"): "Asian / British Asian",
    ("Priya", "Patel"): "Asian / British Asian",
    ("Dr. Rajesh", "Kulkarni"): "Asian / British Asian",
    ("Hannah", "Osei"): "Black / Black British",
}


def pick_weighted(rng: random.Random, weighted_items: list[tuple[str, float]]) -> str:
    labels = [k for k, _ in weighted_items]
    weights = [w for _, w in weighted_items]
    return rng.choices(labels, weights=weights, k=1)[0]


def age_bucket(dob: str) -> str:
    yr = int(dob[:4])
    if yr <= 1970:
        return "old"
    if yr <= 2003:
        return "mid"
    return "young"


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cols = [r[1] for r in cur.execute("PRAGMA table_info(people)")]
    if "ethnicity" not in cols:
        cur.execute("ALTER TABLE people ADD COLUMN ethnicity TEXT NOT NULL DEFAULT 'White British'")

    # 1. Assign ethnicity to named Tier 1 & Tier 2 figures (notoriety >= 60) without altering names
    named = cur.execute(
        "SELECT id, first_name, last_name, household_id FROM people WHERE notoriety_score >= 60"
    ).fetchall()
    protected_households: dict[int, str] = {}
    for pid, fn, ln, hh in named:
        eth = NAMED_ETHNICITY_OVERRIDES.get((fn, ln), "White British")
        cur.execute("UPDATE people SET ethnicity = ? WHERE id = ?", (eth, pid))
        if hh is not None:
            protected_households[hh] = eth

    # 2. Assign ethnicity & culturally coherent names per background household
    rng = random.Random(20261205)
    households = cur.execute(
        "SELECT DISTINCT household_id FROM people WHERE household_id IS NOT NULL ORDER BY household_id"
    ).fetchall()

    for (hh_id,) in households:
        members = cur.execute(
            """
            SELECT id, first_name, last_name, date_of_birth, gender, notoriety_score
            FROM people
            WHERE household_id = ?
            ORDER BY id
            """,
            (hh_id,),
        ).fetchall()

        if hh_id in protected_households:
            hh_eth = protected_households[hh_id]
            for pid, fn, ln, dob, gender, not_score in members:
                if not_score < 60:
                    cur.execute("UPDATE people SET ethnicity = ? WHERE id = ?", (hh_eth, pid))
            continue

        hh_eth = pick_weighted(rng, ETHNICITY_WEIGHTS)
        pool = NAME_POOLS[hh_eth]
        hh_surname = rng.choice(pool["surnames"])
        used_firsts: set[str] = set()

        for pid, fn, ln, dob, gender, not_score in members:
            # Preserve the electrician P. Mahmood (harmonised from Piotr Mahmood -> Parvez Mahmood)
            if fn == "Piotr" and ln == "Mahmood":
                cur.execute(
                    "UPDATE people SET first_name = 'Parvez', last_name = 'Mahmood', ethnicity = 'Asian / British Asian' WHERE id = ?",
                    (pid,),
                )
                continue

            bkt = age_bucket(dob)
            key = f"{'male' if gender == 'male' else 'female'}_{bkt}"
            choices = [n for n in pool[key] if n not in used_firsts] or pool[key]
            new_first = rng.choice(choices)
            used_firsts.add(new_first)

            cur.execute(
                "UPDATE people SET first_name = ?, last_name = ?, ethnicity = ? WHERE id = ?",
                (new_first, hh_surname, hh_eth, pid),
            )

    conn.commit()

    # Summary check
    dist = cur.execute(
        "SELECT ethnicity, COUNT(*) FROM people WHERE status = 'alive' GROUP BY ethnicity ORDER BY COUNT(*) DESC"
    ).fetchall()
    total = sum(c for _, c in dist)
    print(f"Updated {total} living residents with ONS-aligned ethnicity:")
    for eth, cnt in dist:
        print(f"  {eth}: {cnt} ({cnt / total * 100:.1f}%)")
    conn.close()


if __name__ == "__main__":
    main()
