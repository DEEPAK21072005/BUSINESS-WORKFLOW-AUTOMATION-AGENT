-- FlowPilot SQLite schema: Users/Roles, Documents, and HITL Requests

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role_name TEXT NOT NULL DEFAULT 'employee' CHECK (role_name IN ('admin', 'manager', 'employee', 'it_team')),
    department TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    document_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    scope TEXT NOT NULL DEFAULT 'shared' CHECK (scope IN ('personal', 'shared')),
    title TEXT NOT NULL,
    filename TEXT NOT NULL,
    content_type TEXT,
    size_bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    text_content TEXT NOT NULL,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS requests (
    request_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    request_type TEXT NOT NULL DEFAULT 'general' CHECK (request_type IN ('general', 'qa_review')),
    title TEXT NOT NULL,
    question TEXT NOT NULL,
    proposed_answer TEXT,
    approved_answer TEXT,
    answer_chunk_doc_id TEXT,
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED')),
    decided_by_user_id TEXT REFERENCES users (user_id),
    decision_note TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    decided_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_documents_scope_created
    ON documents (scope, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_documents_owner_created
    ON documents (owner_user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_requests_user_created
    ON requests (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_requests_status_expires
    ON requests (status, expires_at);
