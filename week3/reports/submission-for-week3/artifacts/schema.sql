CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS document_chunks (
    chunk_id text PRIMARY KEY,
    doc_id text NOT NULL,
    project_id text NOT NULL,
    title text NOT NULL,
    source text NOT NULL,
    page integer CHECK (page >= 1),
    start_char integer NOT NULL CHECK (start_char >= 0),
    end_char integer NOT NULL,
    text text NOT NULL,
    token_count integer NOT NULL CHECK (token_count > 0),
    embedding_model text NOT NULL,
    embedding_fingerprint text NOT NULL,
    embedding vector(1536) NOT NULL,
    CHECK (end_char > start_char),
    CHECK (char_length(text) = end_char - start_char)
);

CREATE INDEX IF NOT EXISTS idx_chunks_project
ON document_chunks (project_id);

CREATE INDEX IF NOT EXISTS idx_chunks_embedding
ON document_chunks USING hnsw (embedding vector_cosine_ops);
