-- ============================================================
--  STITCH CHATBOT  –  Supabase SQL Setup
--  Run this entire file in: Supabase → SQL Editor → Run
-- ============================================================


-- ── TABLE 1: users  (login / signup) ────────────────────────
CREATE TABLE IF NOT EXISTS users (
  id            UUID        DEFAULT gen_random_uuid() PRIMARY KEY,
  username      TEXT        UNIQUE NOT NULL,
  email         TEXT        UNIQUE NOT NULL,
  password_hash TEXT        NOT NULL,
  age           INTEGER     DEFAULT 8,
  created_at    TIMESTAMPTZ DEFAULT NOW()
);


-- ── TABLE 2: user_memory  (linked to users) ─────────────────
-- Each row stores ONE memory fact for ONE user.
-- e.g. key="name"  value="Ravi"
--      key="age"   value="9"
--      key="favourite_colour" value="blue"
CREATE TABLE IF NOT EXISTS user_memory (
  id         UUID        DEFAULT gen_random_uuid() PRIMARY KEY,
  user_id    UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  key        TEXT        NOT NULL,
  value      TEXT        NOT NULL,
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE(user_id, key)          -- one row per user per key
);


-- ── TABLE 3: chat_history  (every message per user) ─────────
CREATE TABLE IF NOT EXISTS chat_history (
  id         UUID        DEFAULT gen_random_uuid() PRIMARY KEY,
  user_id    UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  message    TEXT        NOT NULL,   -- what the child typed
  reply      TEXT        NOT NULL,   -- what Stitch replied
  created_at TIMESTAMPTZ DEFAULT NOW()
);


-- ── TABLE 4: learned_answers  (user-taught Q&A pairs) ───────
CREATE TABLE IF NOT EXISTS learned_answers (
  id         UUID        DEFAULT gen_random_uuid() PRIMARY KEY,
  user_id    UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  question   TEXT        NOT NULL,
  answer     TEXT        NOT NULL,
  topic      TEXT        DEFAULT 'general',
  keywords   TEXT,           -- space-separated keywords
  approved   BOOLEAN     DEFAULT FALSE,
  status     TEXT        DEFAULT 'pending',
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Existing projects may already have learned_answers without approval columns.
ALTER TABLE learned_answers
  ADD COLUMN IF NOT EXISTS approved BOOLEAN DEFAULT FALSE;

ALTER TABLE learned_answers
  ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'pending';


-- ── TABLE 5: feedback  (user ratings & satisfaction) ────────
CREATE TABLE IF NOT EXISTS feedback (
  id         UUID        DEFAULT gen_random_uuid() PRIMARY KEY,
  user_id    UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  message    TEXT,            -- original user message
  reply      TEXT,            -- bot's reply
  rating     INTEGER     CHECK (rating >= 1 AND rating <= 5),
  created_at TIMESTAMPTZ DEFAULT NOW()
);


-- ── INDEXES for fast lookup ──────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_memory_user     ON user_memory (user_id);
CREATE INDEX IF NOT EXISTS idx_history_user    ON chat_history (user_id);
CREATE INDEX IF NOT EXISTS idx_history_time    ON chat_history (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_learned_user    ON learned_answers (user_id);
CREATE INDEX IF NOT EXISTS idx_learned_approved ON learned_answers (approved);
CREATE INDEX IF NOT EXISTS idx_learned_status   ON learned_answers (status);
CREATE INDEX IF NOT EXISTS idx_feedback_user   ON feedback (user_id);
CREATE INDEX IF NOT EXISTS idx_feedback_rating ON feedback (rating);


-- ── ROW LEVEL SECURITY (optional but recommended) ────────────
-- Disable RLS so Flask backend can read/write freely
ALTER TABLE users             DISABLE ROW LEVEL SECURITY;
ALTER TABLE user_memory       DISABLE ROW LEVEL SECURITY;
ALTER TABLE chat_history      DISABLE ROW LEVEL SECURITY;
ALTER TABLE learned_answers   DISABLE ROW LEVEL SECURITY;
ALTER TABLE feedback          DISABLE ROW LEVEL SECURITY;


-- ── Done! ─────────────────────────────────────────────────────
-- You should see 5 new tables in your Supabase Table Editor.
