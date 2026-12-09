"""Archive or reset one chat without changing its textbook or report."""

import json

from core import connection


def history(kind, scope):
    with connection() as db:
        return db.execute('SELECT id,title,saved_at FROM archived_chats WHERE kind=? AND scope=? ORDER BY id DESC',
                          (kind, scope)).fetchall()


def _snapshot(db, kind, scope):
    if kind == 'book':
        rows = db.execute('SELECT page,question,answer,pages,scope,scope_title,start_page,end_page '
                          'FROM studio_read_chat WHERE book=? ORDER BY id', (scope,)).fetchall()
        return {'rows': [list(row) for row in rows]}
    rows = db.execute('SELECT rowid,role,text FROM chats WHERE report=? ORDER BY rowid', (scope,)).fetchall()
    memory = db.execute('SELECT summary,last_row FROM memories WHERE report=?', (scope,)).fetchone()
    isolated = db.execute('SELECT 1 FROM isolated_report_chats WHERE report=?', (scope,)).fetchone()
    return {'rows': [list(row) for row in rows], 'memory': list(memory) if memory else None,
            'isolated': bool(isolated)}


def _restore(db, kind, scope, snapshot):
    if kind == 'book':
        db.execute('DELETE FROM studio_read_chat WHERE book=?', (scope,))
        if snapshot:
            db.executemany('INSERT INTO studio_read_chat '
                           '(book,page,question,answer,pages,scope,scope_title,start_page,end_page) VALUES(?,?,?,?,?,?,?,?,?)',
                           ((scope, *row) for row in snapshot['rows']))
        return

    db.execute('DELETE FROM chats WHERE report=?', (scope,))
    db.execute('DELETE FROM memories WHERE report=?', (scope,))
    if not snapshot or snapshot['isolated']:
        db.execute('INSERT OR IGNORE INTO isolated_report_chats VALUES(?)', (scope,))
    else:
        db.execute('DELETE FROM isolated_report_chats WHERE report=?', (scope,))
    if not snapshot:
        return

    memory = snapshot['memory']
    last_row = 0
    for former_id, role, text in snapshot['rows']:
        inserted = db.execute('INSERT INTO chats VALUES(?,?,?)', (scope, role, text))
        if memory and former_id <= memory[1]:
            last_row = inserted.lastrowid
    if memory:
        db.execute('INSERT INTO memories VALUES(?,?,?)', (scope, memory[0], last_row))


def change(kind, scope, *, archive=False, restore=None):
    """Switch chats atomically. A fresh chat starts with empty context."""
    if kind not in ('book', 'report'):
        raise ValueError('不支持的对话类型。')
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        target = None
        if restore is not None:
            row = db.execute('SELECT snapshot FROM archived_chats WHERE id=? AND kind=? AND scope=?',
                             (restore, kind, scope)).fetchone()
            if not row:
                raise ValueError('这条对话记录已不可用。')
            target = json.loads(row['snapshot'])
            db.execute('DELETE FROM archived_chats WHERE id=?', (restore,))
        if archive or target:
            current = _snapshot(db, kind, scope)
            rows = current['rows']
            if rows or current.get('memory'):
                if kind == 'book':
                    question = rows[0][1]
                else:
                    question = next((row[2] for row in rows if row[1] == 'user'), '')
                title = ' '.join((question or '').split())
                title = title[:48] + ('…' if len(title) > 48 else '')
                db.execute("INSERT INTO archived_chats(kind,scope,title,saved_at,snapshot) VALUES(?,?,?,datetime('now','localtime'),?)",
                           (kind, scope, title or '历史对话', json.dumps(current, ensure_ascii=False)))
        _restore(db, kind, scope, target)
