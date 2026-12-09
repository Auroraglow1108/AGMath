"""Backward-compatible per-textbook reading conversations and scope preference."""
import json
import core


def initialize():
    with core.connection() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS studio_read_chat(
            id INTEGER PRIMARY KEY,book TEXT,page INTEGER,question TEXT,answer TEXT,pages TEXT)''')
        fields = {r[1] for r in c.execute('PRAGMA table_info(studio_read_chat)')}
        for name, declaration in [('scope', "TEXT NOT NULL DEFAULT 'page'"),
                                  ('scope_title', "TEXT NOT NULL DEFAULT '当页'"),
                                  ('start_page', 'INTEGER'), ('end_page', 'INTEGER')]:
            if name not in fields:
                c.execute(f'ALTER TABLE studio_read_chat ADD COLUMN {name} {declaration}')
        c.execute('CREATE INDEX IF NOT EXISTS read_chat_book_order ON studio_read_chat(book,id)')
        c.execute('CREATE TABLE IF NOT EXISTS studio_read_preferences(book TEXT PRIMARY KEY,mode TEXT NOT NULL)')


def exchanges(book, before=None, limit=20):
    with core.connection() as c:
        rows = c.execute('SELECT * FROM studio_read_chat WHERE book=?' + (' AND id<?' if before else '')
                         + ' ORDER BY id DESC LIMIT ?', (book, before, limit) if before else (book, limit)).fetchall()
    result = [dict(r) for r in rows][::-1]
    for row in result:
        try:
            pages = json.loads(row['pages'])
        except (TypeError, ValueError):
            pages = []
        row['pages'] = list(dict.fromkeys(p for p in pages if type(p) is int and p >= 1)) if isinstance(pages, list) else []
    return result


def remember(book, page, question, result):
    with core.connection() as c:
        cursor = c.execute('''INSERT INTO studio_read_chat
            (book,page,question,answer,pages,scope,scope_title,start_page,end_page) VALUES(?,?,?,?,?,?,?,?,?)''',
            (book, page, question, result['answer'], json.dumps(result['pages']), result.get('scope', 'page'),
             result.get('scope_title', '当页'), result.get('start_page', page), result.get('end_page', page)))
        ident = cursor.lastrowid
    return exchanges(book, before=ident+1, limit=1)[0]


def preference(book, mode=None):
    with core.connection() as c:
        if mode in ('page', 'chapter'):
            c.execute('INSERT OR REPLACE INTO studio_read_preferences VALUES(?,?)', (book, mode))
            return mode
        row = c.execute('SELECT mode FROM studio_read_preferences WHERE book=?', (book,)).fetchone()
    return row[0] if row and row[0] in ('page', 'chapter') else 'page'
