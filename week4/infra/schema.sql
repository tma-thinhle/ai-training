-- Initial Week 4 schema only. Applying this file is a separate, explicit step.
-- IF NOT EXISTS permits repeat creation; it does not migrate existing tables.
CREATE SCHEMA IF NOT EXISTS week4;

CREATE TABLE IF NOT EXISTS week4.app_users (
    user_id text PRIMARY KEY,
    is_active boolean NOT NULL DEFAULT true,
    password_hash text,
    CONSTRAINT user_id_not_blank CHECK (btrim(user_id) <> '')
);

CREATE TABLE IF NOT EXISTS week4.access_tokens (
    token_hash text PRIMARY KEY,
    user_id text NOT NULL REFERENCES week4.app_users(user_id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    CONSTRAINT token_hash_format CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    CONSTRAINT token_lifetime CHECK (
        isfinite(created_at) AND isfinite(expires_at) AND expires_at > created_at
    ),
    CONSTRAINT token_revocation_time CHECK (
        revoked_at IS NULL OR (isfinite(revoked_at) AND revoked_at >= created_at)
    )
);

-- Support finding a user's tokens without scanning every token in the system.
CREATE INDEX IF NOT EXISTS access_tokens_user_id_idx ON week4.access_tokens(user_id);

CREATE TABLE IF NOT EXISTS week4.projects (
    project_id text PRIMARY KEY,
    CONSTRAINT project_id_not_blank CHECK (btrim(project_id) <> '')
);

-- Presence of a membership grants project read access, not write/admin rights.
CREATE TABLE IF NOT EXISTS week4.project_memberships (
    user_id text NOT NULL REFERENCES week4.app_users(user_id) ON DELETE CASCADE,
    project_id text NOT NULL REFERENCES week4.projects(project_id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, project_id)
);

-- The primary key already supports user and user/project lookups. This index
-- supports project-side membership lookup and foreign-key deletion checks.
CREATE INDEX IF NOT EXISTS project_memberships_project_idx
    ON week4.project_memberships(project_id);

-- Current documents loaded from JSON; version is an update counter, not history.
CREATE TABLE IF NOT EXISTS week4.documents (
    doc_id text PRIMARY KEY CHECK (btrim(doc_id) <> ''),
    project_id text NOT NULL REFERENCES week4.projects(project_id) ON DELETE RESTRICT,
    title text NOT NULL CHECK (btrim(title) <> ''),
    source text NOT NULL CHECK (btrim(source) <> ''),
    body text NOT NULL CHECK (char_length(body) > 0),
    content_hash text NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    chunking_hash text NOT NULL CHECK (chunking_hash ~ '^[0-9a-f]{64}$'),
    version bigint NOT NULL DEFAULT 1 CHECK (version > 0)
);

CREATE INDEX IF NOT EXISTS documents_project_idx ON week4.documents(project_id);

-- One fixed model: text-embedding-3-small, 1536 dimensions. Exact text identifies
-- reusable vectors; changing the model would require an explicit cache rebuild.
CREATE TABLE IF NOT EXISTS week4.embeddings (
    text_hash text PRIMARY KEY CHECK (text_hash ~ '^[0-9a-f]{64}$'),
    text text NOT NULL CHECK (char_length(text) > 0),
    embedding vector(1536) NOT NULL CHECK (vector_norm(embedding) > 0)
);

-- One UUID per chunk occurrence. Offsets are Python character positions in body:
-- start_char is inclusive, end_char is exclusive. JSON text has no page numbers.
CREATE TABLE IF NOT EXISTS week4.document_chunks (
    chunk_id uuid PRIMARY KEY,
    doc_id text NOT NULL REFERENCES week4.documents(doc_id) ON DELETE CASCADE,
    position integer NOT NULL CHECK (position >= 0),
    start_char integer NOT NULL CHECK (start_char >= 0),
    end_char integer NOT NULL CHECK (end_char > start_char),
    text_hash text NOT NULL REFERENCES week4.embeddings(text_hash) ON DELETE RESTRICT,
    -- Check final positions at commit so chunks can safely swap positions.
    CONSTRAINT document_chunk_position UNIQUE (doc_id, position)
        DEFERRABLE INITIALLY DEFERRED
);

-- The position constraint already indexes doc_id; no second doc_id index needed.
CREATE INDEX IF NOT EXISTS document_chunks_text_hash_idx
    ON week4.document_chunks(text_hash);

-- Application ingestion must verify body/content hashes and exact source slices.
-- No cross-table CHECK is used to claim those relationships are validated here.
-- Design the authorized search query before choosing a vector index.
