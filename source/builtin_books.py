"""One-time local import of bundled PDFs; never overwrite existing user books."""
import json
from functools import lru_cache
import core

def entries():
    file=core.ASSETS/'textbooks/catalog.json'
    return json.loads(file.read_text('utf8')) if file.exists() else []

@lru_cache(maxsize=1)
def verified_indexes():
    file=core.ASSETS/'textbooks/verified-indexes.json'
    return json.loads(file.read_text('utf8')) if file.exists() else {}

def merge_verified(book_id,index):
    record=verified_indexes().get(book_id)
    if not record or len(index.get('texts',[]))!=record['pages']:return index
    updated={**index,**{k:v for k,v in record.items() if k!='pages'}}
    if 'manual_exercises' in index:updated['exercises']=index['manual_exercises']
    from book_index import finish
    return finish(updated,record['pages'])

def indexes_pending():
    expected=verified_indexes()
    with core.connection() as c:
        rows=c.execute("SELECT id,json_extract(index_json,'$.verified_index_version') FROM books").fetchall()
    return [bid for bid,version in rows if bid in expected and version!=expected[bid]['verified_index_version']]

def refresh_verified(progress,cancel):
    for bid in indexes_pending():
        if cancel and cancel.is_set():raise InterruptedError('已停止更新教材索引。')
        with core.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT title,index_json FROM books WHERE id=?',(bid,)).fetchone()
            if not row:continue
            updated=merge_verified(bid,json.loads(row['index_json']))
            c.execute('UPDATE books SET index_json=? WHERE id=?',(json.dumps(updated,ensure_ascii=False),bid))
        progress('已校准目录与习题：'+row['title'])

def pending():
    with core.connection() as c:
        c.execute('CREATE TABLE IF NOT EXISTS studio_shelf(key TEXT PRIMARY KEY,book TEXT)')
        existing=dict(c.execute('SELECT key,book FROM studio_shelf'))
    return [r for r in entries() if r['key'] not in existing]

def install(progress=lambda s:None,cancel=None):
    for row in pending():
        if cancel and cancel.is_set():raise InterruptedError('书架准备已停止，下次打开继续。')
        file=core.ASSETS/row['file']
        if not file.is_file():raise FileNotFoundError('内置教材缺失：'+row['title'])
        progress('正在入库：'+row['title'])
        bid=core.scan_book(file,lambda _:None,cancel)
        if bid!=row['sha256']:raise ValueError('内置教材校验不符：'+row['title'])
        with core.connection() as c:
            c.execute('UPDATE books SET title=? WHERE id=?',(row['title'],bid))
            c.execute('INSERT OR REPLACE INTO studio_shelf VALUES(?,?)',(row['key'],bid))
    refresh_verified(progress,cancel)
    from bookshelf_ui import make_cover
    for b in core.books():
        if cancel and cancel.is_set():raise InterruptedError('书架准备已停止，下次打开继续。')
        make_cover(b)
