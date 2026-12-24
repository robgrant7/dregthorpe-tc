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
    ethnicity TEXT NOT NULL DEFAULT 'White British',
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

-- 5. Local News Articles table
CREATE TABLE IF NOT EXISTS news_articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    section TEXT NOT NULL CHECK (
        section IN ('local', 'council', 'sport', 'community', 'letters')
    ),
    headline TEXT NOT NULL,
    standfirst TEXT NOT NULL,
    body_json TEXT NOT NULL CHECK (
        json_valid(body_json) AND json_type(body_json) = 'array'
    ),
    author_person_id INTEGER REFERENCES people (id) ON DELETE SET NULL,
    byline TEXT NOT NULL,
    published_date TEXT NOT NULL CHECK (
        published_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    edition_month TEXT NOT NULL CHECK (
        edition_month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
    ),
    image_path TEXT,
    image_caption TEXT,
    is_lead INTEGER NOT NULL DEFAULT 0 CHECK (is_lead IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_news_articles_section ON news_articles (section);
CREATE INDEX IF NOT EXISTS idx_news_articles_date ON news_articles (published_date);
CREATE INDEX IF NOT EXISTS idx_news_articles_edition ON news_articles (edition_month);

-- 6. Local Weather Forecast table (one forecast per edition month)
CREATE TABLE IF NOT EXISTS news_weather (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    edition_month TEXT NOT NULL UNIQUE CHECK (
        edition_month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
    ),
    issued_date TEXT NOT NULL CHECK (
        issued_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    summary TEXT NOT NULL,
    outlook_json TEXT NOT NULL CHECK (
        json_valid(outlook_json) AND json_type(outlook_json) = 'array'
    ),
    notes TEXT
);

-- 7. Local Sport Results & Fixtures table
CREATE TABLE IF NOT EXISTS news_sport_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    edition_month TEXT NOT NULL CHECK (
        edition_month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
    ),
    sport TEXT NOT NULL CHECK (
        sport IN ('football', 'cricket', 'bowls', 'darts', 'other')
    ),
    team TEXT NOT NULL,
    competition TEXT NOT NULL,
    match_date TEXT NOT NULL CHECK (
        match_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    fixture TEXT NOT NULL,
    result_note TEXT,
    next_fixture TEXT
);

CREATE INDEX IF NOT EXISTS idx_news_sport_edition ON news_sport_results (edition_month);
CREATE INDEX IF NOT EXISTS idx_news_sport_type ON news_sport_results (sport);

-- 8. Local Briefs (Policing, Travel, Community, Letters)
CREATE TABLE IF NOT EXISTS news_briefs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    edition_month TEXT NOT NULL CHECK (
        edition_month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
    ),
    category TEXT NOT NULL CHECK (
        category IN ('police', 'travel', 'community', 'letters')
    ),
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    source TEXT
);

CREATE INDEX IF NOT EXISTS idx_news_briefs_edition ON news_briefs (edition_month);

-- 9. Parish Vital Events (Monthly Births & Deaths)
CREATE TABLE IF NOT EXISTS vital_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_month TEXT NOT NULL CHECK (
        event_month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
    ),
    event_type TEXT NOT NULL CHECK (
        event_type IN ('birth', 'death')
    ),
    person_id INTEGER NOT NULL REFERENCES people (id) ON DELETE CASCADE,
    event_date TEXT NOT NULL CHECK (
        event_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    notice_ref TEXT NOT NULL UNIQUE,
    notice_title TEXT NOT NULL,
    notice_body TEXT NOT NULL,
    posted_by TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_vital_events_month ON vital_events (event_month);
CREATE INDEX IF NOT EXISTS idx_vital_events_type ON vital_events (event_type);

-- 10. Monthly Housing Turnover (Vacancies, Re-occupations & HMO Applications)
CREATE TABLE IF NOT EXISTS housing_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_month TEXT NOT NULL CHECK (
        event_month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
    ),
    building_id INTEGER NOT NULL REFERENCES buildings (id) ON DELETE CASCADE,
    event_type TEXT NOT NULL CHECK (
        event_type IN ('vacated', 'reoccupied', 'hmo_applied')
    ),
    household_id INTEGER,
    available_from_month TEXT CHECK (
        available_from_month IS NULL OR available_from_month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
    ),
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_housing_events_month ON housing_events (event_month);
CREATE INDEX IF NOT EXISTS idx_housing_events_bldg ON housing_events (building_id);

-- 11. Community Noticeboard Slips (SQLite-backed with expiry dates)
CREATE TABLE IF NOT EXISTS noticeboard_slips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ref TEXT NOT NULL UNIQUE,
    section_id TEXT NOT NULL CHECK (
        section_id IN ('small-ads', 'lost-found', 'clubs-events', 'services-trades')
    ),
    format TEXT NOT NULL DEFAULT 'typed' CHECK (
        format IN ('postcard', 'typed', 'flyer', 'trade', 'official')
    ),
    kicker TEXT,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    posted_by TEXT NOT NULL DEFAULT 'Clerk',
    expires_label TEXT NOT NULL DEFAULT 'Indefinite',
    expires_on TEXT CHECK (
        expires_on IS NULL OR expires_on GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    posted_date TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d', 'now')),
    person_id INTEGER REFERENCES people (id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (
        status IN ('active', 'expired', 'archived')
    ),
    sort_order INTEGER NOT NULL DEFAULT 100,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_noticeboard_slips_section ON noticeboard_slips (section_id, status);
CREATE INDEX IF NOT EXISTS idx_noticeboard_slips_expires ON noticeboard_slips (expires_on);

-- 12. Discrete-Event Simulation Queue
CREATE TABLE IF NOT EXISTS sim_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_key TEXT UNIQUE,
    scheduled_date TEXT NOT NULL CHECK (
        scheduled_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    event_type TEXT NOT NULL,
    tier TEXT NOT NULL DEFAULT 'auto' CHECK (
        tier IN ('auto', 'editorial', 'signoff')
    ),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (
        status IN ('pending', 'drafted', 'done', 'skipped')
    ),
    parent_event_id INTEGER REFERENCES sim_events (id) ON DELETE SET NULL,
    payload_json TEXT NOT NULL DEFAULT '{}' CHECK (
        json_valid(payload_json) AND json_type(payload_json) = 'object'
    ),
    result_note TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    processed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_sim_events_sched ON sim_events (scheduled_date, status);
CREATE INDEX IF NOT EXISTS idx_sim_events_type ON sim_events (event_type, status);

-- 13. Discrete-Event Simulation Key-Value State
CREATE TABLE IF NOT EXISTS sim_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- 14. Structured Lore Thread Tracker (Cooldowns & Guardrails)
CREATE TABLE IF NOT EXISTS sim_threads (
    slug TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    category TEXT NOT NULL CHECK (
        category IN ('uncanny', 'civic', 'annual', 'character')
    ),
    status TEXT NOT NULL DEFAULT 'active' CHECK (
        status IN ('active', 'dormant', 'resolved')
    ),
    last_touched_date TEXT CHECK (
        last_touched_date IS NULL OR last_touched_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    cooldown_days INTEGER NOT NULL DEFAULT 28,
    never_explain INTEGER NOT NULL DEFAULT 0 CHECK (never_explain IN (0, 1)),
    notes TEXT
);

-- 15. Report-It Municipal Fault Ledger
CREATE TABLE IF NOT EXISTS report_it_faults (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ref TEXT NOT NULL UNIQUE,
    logged_date TEXT NOT NULL CHECK (
        logged_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    updated_date TEXT NOT NULL CHECK (
        updated_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    ward TEXT NOT NULL,
    location TEXT NOT NULL,
    category TEXT NOT NULL,
    summary TEXT NOT NULL,
    status TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'Priority C',
    assigned_to TEXT NOT NULL DEFAULT 'North Daleshire Highways',
    clerk_note TEXT,
    reporter_person_id INTEGER REFERENCES people (id) ON DELETE SET NULL,
    is_canonical INTEGER NOT NULL DEFAULT 0 CHECK (is_canonical IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_report_it_status ON report_it_faults (status);
CREATE INDEX IF NOT EXISTS idx_report_it_logged ON report_it_faults (logged_date DESC);

-- 16. Dregthorpe Albion F.C. — North Daleshire Senior League Division Two
CREATE TABLE IF NOT EXISTS albion_league_teams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL UNIQUE,
    ground TEXT NOT NULL,
    strength INTEGER NOT NULL DEFAULT 50 CHECK (strength >= 1 AND strength <= 100),
    is_albion INTEGER NOT NULL DEFAULT 0 CHECK (is_albion IN (0, 1))
);

CREATE TABLE IF NOT EXISTS albion_fixtures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    season TEXT NOT NULL DEFAULT '2026-27',
    matchweek INTEGER NOT NULL,
    match_date TEXT NOT NULL CHECK (
        match_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    kickoff TEXT NOT NULL DEFAULT '14:00',
    competition TEXT NOT NULL DEFAULT 'North Daleshire Senior League Div 2',
    home_team_id INTEGER NOT NULL REFERENCES albion_league_teams (id) ON DELETE CASCADE,
    away_team_id INTEGER NOT NULL REFERENCES albion_league_teams (id) ON DELETE CASCADE,
    home_goals INTEGER,
    away_goals INTEGER,
    status TEXT NOT NULL DEFAULT 'scheduled' CHECK (
        status IN ('scheduled', 'played', 'postponed')
    ),
    attendance INTEGER,
    scorers_json TEXT NOT NULL DEFAULT '[]' CHECK (
        json_valid(scorers_json) AND json_type(scorers_json) = 'array'
    ),
    match_note TEXT,
    CHECK (home_team_id != away_team_id),
    UNIQUE (season, matchweek, home_team_id, away_team_id)
);

CREATE INDEX IF NOT EXISTS idx_albion_fixtures_date ON albion_fixtures (match_date, status);
CREATE INDEX IF NOT EXISTS idx_albion_fixtures_week ON albion_fixtures (season, matchweek);

CREATE TABLE IF NOT EXISTS albion_squad (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER REFERENCES people (id) ON DELETE SET NULL,
    full_name TEXT NOT NULL,
    role_type TEXT NOT NULL CHECK (role_type IN ('player', 'committee')),
    shirt_number INTEGER,
    position TEXT NOT NULL,
    occupation_note TEXT,
    appearances INTEGER NOT NULL DEFAULT 0,
    goals INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    sort_order INTEGER NOT NULL DEFAULT 100
);

CREATE INDEX IF NOT EXISTS idx_albion_squad_role ON albion_squad (role_type, active, sort_order);
