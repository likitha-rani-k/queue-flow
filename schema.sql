-- QueueFlow Hospital OPD schema (PostgreSQL)
-- Stores every daily visit token and an immutable audit log of every action.

CREATE TABLE IF NOT EXISTS visits (
    id BIGSERIAL PRIMARY KEY,
    service_date DATE NOT NULL,
    token VARCHAR(16) NOT NULL,
    name VARCHAR(120) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    department_code VARCHAR(10) NOT NULL,
    level SMALLINT NOT NULL CHECK (level BETWEEN 1 AND 4),
    declared_priority BOOLEAN NOT NULL DEFAULT FALSE,
    priority_reason VARCHAR(40) NOT NULL DEFAULT '',
    priority_verified BOOLEAN NOT NULL DEFAULT FALSE,
    emergency_flag BOOLEAN NOT NULL DEFAULT FALSE,
    status VARCHAR(20) NOT NULL,
    in_review_queue BOOLEAN NOT NULL DEFAULT FALSE,
    registered_at DOUBLE PRECISION NOT NULL,
    arrived_at DOUBLE PRECISION,
    queued_time DOUBLE PRECISION,
    called_at DOUBLE PRECISION,
    consult_started_at DOUBLE PRECISION,
    completed_at DOUBLE PRECISION,
    doctor_id VARCHAR(20),
    miss_count SMALLINT NOT NULL DEFAULT 0 CHECK (miss_count >= 0),
    secret_code VARCHAR(64) NOT NULL UNIQUE,
    UNIQUE (service_date, token)
);

CREATE TABLE IF NOT EXISTS events (
    id BIGSERIAL PRIMARY KEY,
    service_date DATE NOT NULL,
    token VARCHAR(16),
    action VARCHAR(40) NOT NULL,
    actor VARCHAR(40) NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_visits_service_date_status
    ON visits (service_date, status);

CREATE INDEX IF NOT EXISTS idx_events_service_date_id
    ON events (service_date, id);
