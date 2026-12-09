CREATE TABLE IF NOT EXISTS books (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    title TEXT NOT NULL,
    page INTEGER NOT NULL DEFAULT 1,
    bytes INTEGER NOT NULL,
    ready INTEGER NOT NULL DEFAULT 0,
    created INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS books_owner_created ON books(owner, created DESC);
CREATE TABLE IF NOT EXISTS book_parts (
    book TEXT NOT NULL,
    position INTEGER NOT NULL,
    PRIMARY KEY (book, position)
);
CREATE TABLE IF NOT EXISTS threads (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    book TEXT NOT NULL,
    title TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    created INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS threads_owner_book ON threads(owner, book, created DESC);
CREATE TABLE IF NOT EXISTS turns (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    thread TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    page INTEGER NOT NULL,
    created INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS turns_owner_thread ON turns(owner, thread, created DESC);
CREATE TABLE IF NOT EXISTS exams (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    title TEXT NOT NULL,
    paper TEXT NOT NULL,
    answers TEXT NOT NULL DEFAULT '{}',
    outcome TEXT,
    deadline INTEGER,
    created INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS exams_owner_created ON exams(owner, created DESC);
