-- Database schema for the Ottawa 311 analysis

CREATE TABLE wards (
    ward            INTEGER PRIMARY KEY,
    ward_name       TEXT NOT NULL,
    population_2021 INTEGER,
    sector          TEXT            -- Urban, Suburban or Rural
);

CREATE TABLE service_requests (
    request_id      TEXT PRIMARY KEY,
    status          TEXT,           -- Resolved, Active or Cancelled
    category        TEXT,           -- e.g. Garbage and Recycling
    description     TEXT,           -- detailed request type
    channel         TEXT,           -- e.g. Web, Phone, Dispatch
    ward            INTEGER REFERENCES wards(ward),
    opened_date     TEXT,           -- YYYY-MM-DD
    closed_date     TEXT,
    latitude        REAL,
    longitude       REAL,
    channel_group   TEXT,           -- Online, Phone, In person, City staff
    resolution_days INTEGER,        -- only for resolved requests, empty for bulk closures
    bulk_closed     INTEGER         -- 1 if closed in the May 2026 mass closure
);
