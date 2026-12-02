-- Dregthorpe SQLite / Cloudflare D1 Schema
-- Compatible with standard SQLite 3 and Cloudflare D1

PRAGMA foreign_keys = ON;

-- 1. Residents table
CREATE TABLE IF NOT EXISTS people (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Identity
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    date_of_birth TEXT NOT NULL CHECK (date_of_birth GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    gender TEXT NOT NULL,
    origin TEXT NOT NULL,

    -- Links (FKs for buildings and employers to be added when those tables exist)
    household_id INTEGER,
    building_id INTEGER,
    employer_id INTEGER,

    -- Economic & Civic Profile
    occupation TEXT,
    economic_status TEXT NOT NULL CHECK (
        economic_status IN ('employed', 'unemployed', 'retired', 'student', 'child')
    ),
    civic_role TEXT,

    -- Profile Details
    personality_traits TEXT NOT NULL DEFAULT '[]' CHECK (
        json_valid(personality_traits) AND json_type(personality_traits) = 'array'
    ),
    bio TEXT,
    notoriety_score INTEGER NOT NULL DEFAULT 0 CHECK (
        notoriety_score >= 0 AND notoriety_score <= 100
    ),
    status TEXT NOT NULL DEFAULT 'alive' CHECK (
        status IN ('alive', 'deceased', 'moved_away')
    ),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_people_household_id ON people (household_id);
CREATE INDEX IF NOT EXISTS idx_people_building_id ON people (building_id);
CREATE INDEX IF NOT EXISTS idx_people_notoriety_score ON people (notoriety_score);
CREATE INDEX IF NOT EXISTS idx_people_status ON people (status);

-- 2. Relationships table
CREATE TABLE IF NOT EXISTS relationships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_a_id INTEGER NOT NULL,
    person_b_id INTEGER NOT NULL,
    relationship_type TEXT NOT NULL,
    category TEXT NOT NULL CHECK (
        category IN ('family', 'work', 'social', 'civic')
    ),
    strength INTEGER NOT NULL DEFAULT 50 CHECK (
        strength >= 1 AND strength <= 100
    ),
    notes TEXT,
    started_at TEXT NOT NULL,
    ended_at TEXT,

    FOREIGN KEY (person_a_id) REFERENCES people (id) ON DELETE CASCADE,
    FOREIGN KEY (person_b_id) REFERENCES people (id) ON DELETE CASCADE,
    CHECK (person_a_id != person_b_id)
);

CREATE INDEX IF NOT EXISTS idx_relationships_person_a_id ON relationships (person_a_id);
CREATE INDEX IF NOT EXISTS idx_relationships_person_b_id ON relationships (person_b_id);
CREATE INDEX IF NOT EXISTS idx_relationships_type ON relationships (relationship_type);
CREATE INDEX IF NOT EXISTS idx_relationships_category ON relationships (category);

-- 3. Council Meetings table
CREATE TABLE IF NOT EXISTS council_meetings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ref TEXT NOT NULL UNIQUE,
    committee_id TEXT NOT NULL,
    committee TEXT NOT NULL,
    title TEXT NOT NULL,
    meeting_date TEXT NOT NULL CHECK (
        meeting_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    time_range TEXT NOT NULL,
    venue TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (
        status IN ('draft', 'approved')
    ),
    chair_person_id INTEGER REFERENCES people (id) ON DELETE SET NULL,
    chair_label TEXT NOT NULL,
    clerk_person_id INTEGER REFERENCES people (id) ON DELETE SET NULL,
    clerk_label TEXT NOT NULL DEFAULT 'P. Bramhall (Town Clerk)',
    present_json TEXT NOT NULL DEFAULT '[]' CHECK (
        json_valid(present_json) AND json_type(present_json) = 'array'
    ),
    apologies_json TEXT NOT NULL DEFAULT '[]' CHECK (
        json_valid(apologies_json) AND json_type(apologies_json) = 'array'
    ),
    in_attendance_json TEXT NOT NULL DEFAULT '[]' CHECK (
        json_valid(in_attendance_json) AND json_type(in_attendance_json) = 'array'
    ),
    next_meeting TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_council_meetings_committee ON council_meetings (committee_id);
CREATE INDEX IF NOT EXISTS idx_council_meetings_date ON council_meetings (meeting_date);
CREATE INDEX IF NOT EXISTS idx_council_meetings_status ON council_meetings (status);

-- 4. Minute Items table
CREATE TABLE IF NOT EXISTS minute_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES council_meetings (id) ON DELETE CASCADE,
    sort_order INTEGER NOT NULL DEFAULT 1,
    item_number TEXT NOT NULL,
    heading TEXT NOT NULL,
    body TEXT NOT NULL,
    outcome TEXT NOT NULL,
    resolution TEXT NOT NULL,
    votes_for INTEGER CHECK (votes_for IS NULL OR votes_for >= 0),
    votes_against INTEGER CHECK (votes_against IS NULL OR votes_against >= 0),
    votes_abstain INTEGER CHECK (votes_abstain IS NULL OR votes_abstain >= 0)
);

CREATE INDEX IF NOT EXISTS idx_minute_items_meeting_id ON minute_items (meeting_id);
