-- ============================================================================
-- ЛР12. Зіркова схема OLAP-куба «Міська мобільність»
-- СУБД: DuckDB 1.4+ (перевірено на duckdb 1.4.1)
-- Зерно факту: одне спостереження «рейс -- зупинка -- час» (trip-stop event).
-- ============================================================================

CREATE OR REPLACE TABLE dim_date (
    date_key      INTEGER PRIMARY KEY,
    date          DATE    NOT NULL,
    year          INTEGER NOT NULL,
    quarter       INTEGER NOT NULL,
    month         INTEGER NOT NULL,
    month_name    VARCHAR NOT NULL,
    week          INTEGER NOT NULL,
    day_of_week   INTEGER NOT NULL,
    day_name      VARCHAR NOT NULL,
    is_weekend    BOOLEAN NOT NULL,
    is_holiday    BOOLEAN NOT NULL
);

CREATE OR REPLACE TABLE dim_time (
    time_key   INTEGER PRIMARY KEY,
    hour       INTEGER NOT NULL,
    minute     INTEGER NOT NULL,
    time_band  VARCHAR NOT NULL,
    is_peak    BOOLEAN NOT NULL
);

CREATE OR REPLACE TABLE dim_route (
    route_key    INTEGER PRIMARY KEY,
    route_id     VARCHAR NOT NULL UNIQUE,
    route_label  VARCHAR NOT NULL,
    route_type   VARCHAR NOT NULL,
    mode         VARCHAR NOT NULL,
    agency       VARCHAR NOT NULL,
    is_electric  BOOLEAN NOT NULL,
    valid_from   DATE    NOT NULL,
    valid_to     DATE    NOT NULL,
    is_current   BOOLEAN NOT NULL
);

-- SCD Type 2: зміна доступності зупинки створює нову версію рядка.
CREATE OR REPLACE TABLE dim_stop (
    stop_key               INTEGER PRIMARY KEY,
    stop_id                VARCHAR NOT NULL,
    stop_name              VARCHAR NOT NULL,
    district               VARCHAR NOT NULL,
    is_interchange         BOOLEAN NOT NULL,
    wheelchair_accessible  BOOLEAN NOT NULL,
    latitude               DOUBLE  NOT NULL,
    longitude              DOUBLE  NOT NULL,
    valid_from             DATE    NOT NULL,
    valid_to               DATE    NOT NULL,
    is_current             BOOLEAN NOT NULL,
    scd_version            INTEGER NOT NULL
);

CREATE OR REPLACE TABLE dim_vehicle (
    vehicle_key  INTEGER PRIMARY KEY,
    vehicle_id   VARCHAR NOT NULL UNIQUE,
    mode         VARCHAR NOT NULL,
    capacity     INTEGER NOT NULL,
    operator     VARCHAR NOT NULL,
    age_years    INTEGER NOT NULL
);

-- Таксономія ЛР5/ЛР7 як вимір: вузол онтології з IRI та батьківським IRI.
CREATE OR REPLACE TABLE dim_taxonomy (
    taxonomy_key  INTEGER PRIMARY KEY,
    taxonomy_id   VARCHAR NOT NULL UNIQUE,
    iri           VARCHAR NOT NULL UNIQUE,
    label_uk      VARCHAR NOT NULL,
    definition    VARCHAR NOT NULL,
    parent_id     VARCHAR,
    parent_iri    VARCHAR,
    level         INTEGER NOT NULL,
    group_name    VARCHAR NOT NULL,
    is_extension  BOOLEAN NOT NULL
);

CREATE OR REPLACE TABLE fact_trip_stop (
    fact_key             BIGINT PRIMARY KEY,
    date_key             INTEGER NOT NULL REFERENCES dim_date(date_key),
    time_key             INTEGER NOT NULL REFERENCES dim_time(time_key),
    route_key            INTEGER NOT NULL REFERENCES dim_route(route_key),
    stop_key             INTEGER NOT NULL REFERENCES dim_stop(stop_key),
    vehicle_key          INTEGER NOT NULL REFERENCES dim_vehicle(vehicle_key),
    taxonomy_key         INTEGER NOT NULL REFERENCES dim_taxonomy(taxonomy_key),
    trip_id              VARCHAR NOT NULL,
    stop_sequence        INTEGER NOT NULL,
    passengers_boarded   INTEGER NOT NULL,
    passengers_alighted  INTEGER NOT NULL,
    delay_minutes        DOUBLE  NOT NULL,
    travel_time_minutes  DOUBLE  NOT NULL,
    load_factor          DOUBLE  NOT NULL,
    occupancy            INTEGER NOT NULL,
    revenue_uah          DOUBLE  NOT NULL,
    on_time              BOOLEAN NOT NULL,
    is_cancelled         BOOLEAN NOT NULL
);
