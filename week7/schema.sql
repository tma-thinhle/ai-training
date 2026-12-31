CREATE SCHEMA IF NOT EXISTS week7;
SET LOCAL search_path=week7,public;
CREATE TABLE IF NOT EXISTS users (actor text PRIMARY KEY, active boolean NOT NULL DEFAULT true);
CREATE TABLE IF NOT EXISTS account_passwords (
 actor text PRIMARY KEY REFERENCES users ON DELETE CASCADE, salt bytea NOT NULL, digest bytea NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_sessions (
 id uuid PRIMARY KEY, actor text NOT NULL REFERENCES users ON DELETE CASCADE,
 expires_at timestamptz NOT NULL, revoked_at timestamptz
);
CREATE INDEX IF NOT EXISTS auth_sessions_actor ON auth_sessions(actor);
CREATE INDEX IF NOT EXISTS auth_sessions_expiration ON auth_sessions(expires_at);
CREATE TABLE IF NOT EXISTS auth_tokens (
 digest bytea PRIMARY KEY, session_id uuid NOT NULL REFERENCES auth_sessions ON DELETE CASCADE,
 kind text NOT NULL CHECK (kind IN ('access','refresh')), expires_at timestamptz NOT NULL, used_at timestamptz
);
CREATE INDEX IF NOT EXISTS auth_tokens_session ON auth_tokens(session_id);
CREATE TABLE IF NOT EXISTS auth_attempts (
 subject bytea PRIMARY KEY, attempts int NOT NULL, until_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS auth_attempts_expiration ON auth_attempts(until_at);
CREATE TABLE IF NOT EXISTS projects (project_id text PRIMARY KEY);
CREATE TABLE IF NOT EXISTS memberships (
 actor text REFERENCES users, project_id text REFERENCES projects, role text NOT NULL CHECK(role IN ('member','pm')), PRIMARY KEY(actor,project_id)
);
CREATE TABLE IF NOT EXISTS documents (
 doc_id text PRIMARY KEY, project_id text REFERENCES projects NOT NULL, title text NOT NULL,
 source text NOT NULL, body text NOT NULL, version int NOT NULL DEFAULT 1, approved boolean NOT NULL,
 effective date NOT NULL, content_hash text NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
 chunk_id text PRIMARY KEY, doc_id text REFERENCES documents NOT NULL, position int NOT NULL,
 start_char int NOT NULL, end_char int NOT NULL, excerpt text NOT NULL, UNIQUE(doc_id,position)
);
CREATE TABLE IF NOT EXISTS runs (
 run_id uuid PRIMARY KEY, actor text REFERENCES users NOT NULL, project_id text REFERENCES projects NOT NULL,
 sprint_id int NOT NULL, as_of date NOT NULL, mode text NOT NULL, outcome text NOT NULL,
 duration_ms int NOT NULL, steps jsonb NOT NULL, warnings jsonb NOT NULL, created timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS reports (
 id uuid PRIMARY KEY, run_id uuid UNIQUE REFERENCES runs NOT NULL, project_id text REFERENCES projects NOT NULL,
 creator text REFERENCES users NOT NULL, revision int NOT NULL DEFAULT 1, complete boolean NOT NULL,
 state text NOT NULL DEFAULT 'draft' CHECK(state IN ('draft','awaiting_review','approved','rejected','sent')),
 evidence jsonb NOT NULL, created timestamptz DEFAULT now(), updated timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS report_versions (
 id uuid REFERENCES reports, revision int, sections jsonb NOT NULL, editor text REFERENCES users NOT NULL,
 created timestamptz DEFAULT now(), PRIMARY KEY(id,revision)
);
ALTER TABLE report_versions ADD COLUMN IF NOT EXISTS title text NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS review_events (
 event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, id uuid NOT NULL, revision int NOT NULL,
 actor text REFERENCES users NOT NULL, previous text NOT NULL, state text NOT NULL, action text NOT NULL,
 reason text, created timestamptz DEFAULT clock_timestamp(), FOREIGN KEY(id,revision) REFERENCES report_versions
);
CREATE TABLE IF NOT EXISTS send_receipts (
 id uuid, revision int, approval bigint UNIQUE REFERENCES review_events NOT NULL, sender text REFERENCES users NOT NULL,
 destination text NOT NULL DEFAULT 'Local simulation', created timestamptz DEFAULT now(),
 PRIMARY KEY(id,revision), FOREIGN KEY(id,revision) REFERENCES report_versions
);
CREATE TABLE IF NOT EXISTS report_jobs (
 job_id uuid PRIMARY KEY, requested_by text REFERENCES users NOT NULL,
 project_id text REFERENCES projects NOT NULL, sprint_id int NOT NULL, as_of date NOT NULL,
 request_key uuid NOT NULL, status text NOT NULL DEFAULT 'queued'
   CHECK(status IN ('queued','running','ready','failed')),
 report_id uuid UNIQUE REFERENCES reports, run_id uuid REFERENCES runs, error text,
 created timestamptz NOT NULL DEFAULT clock_timestamp(), started timestamptz, finished timestamptz,
 UNIQUE(requested_by,request_key)
);
CREATE INDEX IF NOT EXISTS report_jobs_waiting ON report_jobs(created,job_id) WHERE status='queued';
CREATE INDEX IF NOT EXISTS report_jobs_recent ON report_jobs(created DESC,job_id DESC);
ALTER TABLE report_jobs ADD COLUMN IF NOT EXISTS demo_scenario text;
ALTER TABLE report_jobs ADD COLUMN IF NOT EXISTS attempt integer NOT NULL DEFAULT 0;
ALTER TABLE report_jobs ADD COLUMN IF NOT EXISTS error_code text;
ALTER TABLE report_jobs ADD COLUMN IF NOT EXISTS telemetry_gap boolean NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS report_jobs_running ON report_jobs(started,job_id) WHERE status='running';
CREATE TABLE IF NOT EXISTS report_job_events (
 event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 job_id uuid NOT NULL REFERENCES report_jobs ON DELETE CASCADE,
 run_id uuid,
 created timestamptz NOT NULL DEFAULT clock_timestamp(),
 stage text NOT NULL, outcome text NOT NULL, details jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS report_job_events_job ON report_job_events(job_id,event_id);
CREATE TABLE IF NOT EXISTS model_reservations (
 id uuid PRIMARY KEY, job_id uuid, day date NOT NULL DEFAULT CURRENT_DATE,
 category text NOT NULL CHECK(category IN ('reviewer','evaluation')),
 input_tokens integer NOT NULL, output_tokens integer NOT NULL,
 cost_microusd bigint NOT NULL, settled boolean NOT NULL DEFAULT false
);
ALTER TABLE model_reservations DROP CONSTRAINT IF EXISTS model_reservations_job_id_fkey;
CREATE INDEX IF NOT EXISTS model_reservations_daily ON model_reservations(day,category);
CREATE INDEX IF NOT EXISTS model_reservations_job ON model_reservations(job_id);
