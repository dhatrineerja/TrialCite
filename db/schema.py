"""Database schema. Applying it is idempotent (CREATE ... IF NOT EXISTS).

Version 1 (Stage 1): trials, areas, sites, rules, runs.
Version 2 (Stage 2): trial_chunks with pgvector embeddings.
Version 3 (Stage 4): rule_facts, the structured facts extracted from rules.
"""

SCHEMA_VERSION = 3  # 3: rule_facts (Stage 4)

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS schema_info (
    version integer NOT NULL
);

CREATE TABLE IF NOT EXISTS trials (
    nct_id             text PRIMARY KEY,
    title              text NOT NULL,
    conditions         text[] NOT NULL,
    conditions_text    text NOT NULL,
    phases             text[] NOT NULL,
    overall_status     text NOT NULL,
    study_type         text,
    min_age_years      real,
    max_age_years      real,
    sex                text,
    healthy_volunteers boolean,
    std_ages           text[] NOT NULL,
    last_update_date   date,
    criteria_text      text NOT NULL,
    content_hash       text NOT NULL,
    first_seen_at      timestamptz NOT NULL DEFAULT now(),
    synced_at          timestamptz NOT NULL DEFAULT now(),
    search_tsv         tsvector GENERATED ALWAYS AS (
        to_tsvector('english', title || ' ' || conditions_text)
    ) STORED
);
CREATE INDEX IF NOT EXISTS trials_search_tsv ON trials USING gin (search_tsv);

-- A trial can belong to several areas (for example "breast cancer" and "cancer").
CREATE TABLE IF NOT EXISTS trial_areas (
    nct_id       text NOT NULL REFERENCES trials (nct_id) ON DELETE CASCADE,
    area         text NOT NULL,
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (nct_id, area)
);
CREATE INDEX IF NOT EXISTS trial_areas_area ON trial_areas (area);

-- No contact details: ClinicalTrials.gov terms, and TrialCite doesn't need them.
CREATE TABLE IF NOT EXISTS locations (
    nct_id   text NOT NULL REFERENCES trials (nct_id) ON DELETE CASCADE,
    idx      integer NOT NULL,
    facility text,
    city     text,
    state    text,
    zip      text,
    country  text,
    status   text,
    lat      double precision,
    lon      double precision,
    PRIMARY KEY (nct_id, idx)
);

CREATE TABLE IF NOT EXISTS rules (
    rule_id        text PRIMARY KEY,
    nct_id         text NOT NULL REFERENCES trials (nct_id) ON DELETE CASCADE,
    section        text NOT NULL CHECK (section IN ('inclusion', 'exclusion', 'unspecified')),
    group_label    text,
    ordinal        integer NOT NULL,
    depth          integer NOT NULL,
    parent_rule_id text,
    start_offset   integer NOT NULL,
    end_offset     integer NOT NULL,
    text           text NOT NULL,
    tsv            tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    UNIQUE (nct_id, ordinal),
    CHECK (end_offset > start_offset)
);
CREATE INDEX IF NOT EXISTS rules_nct_id ON rules (nct_id);
CREATE INDEX IF NOT EXISTS rules_tsv ON rules USING gin (tsv);

CREATE TABLE IF NOT EXISTS ingest_runs (
    run_id         bigserial PRIMARY KEY,
    area           text NOT NULL,
    started_at     timestamptz NOT NULL,
    finished_at    timestamptz,
    data_timestamp text,
    n_fetched      integer,
    n_new          integer,
    n_changed      integer,
    n_unchanged    integer,
    n_not_seen     integer
);

-- Stage 2: text chunks of each trial with their embeddings (ADR-0003).
-- Only titles, conditions and inclusion rules are embedded, never exclusion rules.
CREATE TABLE IF NOT EXISTS trial_chunks (
    nct_id      text NOT NULL REFERENCES trials (nct_id) ON DELETE CASCADE,
    chunk_idx   integer NOT NULL,
    text        text NOT NULL,
    embedding   vector(384) NOT NULL,
    model       text NOT NULL,
    source_hash text NOT NULL,  -- trials.content_hash the chunk was built from
    PRIMARY KEY (nct_id, chunk_idx)
);

-- Stage 4: facts extracted from each rule, one row per extraction version.
-- When a trial changes its rules are replaced, so its facts go too (cascade)
-- and those rules are left to the LLM until they are extracted again.
CREATE TABLE IF NOT EXISTS rule_facts (
    rule_id   text NOT NULL REFERENCES rules (rule_id) ON DELETE CASCADE,
    version   integer NOT NULL,  -- extract.fields.EXTRACT_VERSION
    model     text NOT NULL,
    facts     jsonb NOT NULL,
    join_type text NOT NULL CHECK (join_type IN ('all', 'any')),
    complete  boolean NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (rule_id, version)
);
"""
