"""Actual PDF page ranges and page-grounded model inputs."""
import json, re
import core
from book_index import directory_rows

def chapters(book):
    rows = directory_rows(core.index_of(book))
    n = book['pages']
    valid = [r for r in rows if not r.get('unresolved') and type(r.get('page')) is int
             and 1 <= r['page'] <= n and r.get('title')]
    out = []
    for i, row in enumerate(valid):
        start = row['page']
        level = row.get('level', 1)
        end = next((r['page'] - 1 for r in valid[i+1:]
                    if r['page'] > start and r.get('level', 1) <= level), n)
        out.append((row['title'], start, end))
    return out

def selected_pages(book, spans):
    pages = set()
    for start, end in spans:
        if type(start) is not int or type(end) is not int or not 1 <= start <= end <= book['pages']:
            raise ValueError('请选择有效的实际 PDF 页码。')
        pages.update(range(start, end+1))
    if not pages:
        raise ValueError('请选择至少一页教材。')
    return sorted(pages)

def printed_label(book, page):
    idx = core.index_of(book)
    offset = idx.get('printed_offset')
    if type(offset) is int and idx.get('offset_support', 0) >= 2 and page > offset:
        return str(page - offset) + '（由目录校准）'
    return '未校准'

def parse_scope(book,text):
    text=str(text).strip()
    spans=[]
    text=re.sub(r'\s*([-–—~～])\s*',r'\1',text)
    for token in re.split(r'[，、；;\s,]+',text):
        match=re.fullmatch(r'(\d+)(?:[-–—~～](\d+))?',token)
        if not match:raise ValueError('页码格式不正确。示例：37-40，45；或选择“整本教材”。')
        spans.append((int(match[1]),int(match[2] or match[1])))
    return selected_pages(book,spans)

def page_parts(book, pages, client, progress, *, visual_limit=None):
    pages = selected_pages(book, [(p,p) for p in pages])
    with core.fitz.open(book['path']) as doc:
        if doc.needs_pass or max(pages) > len(doc):
            raise ValueError('教材 PDF 页码与索引不一致，请重新导入。')
        texts = core.index_of(book).get('texts', [])
        # Scanned pages and formula-heavy pages use images with a vision model.
        pairs = [(p, texts[p-1] if p <= len(texts) and isinstance(texts[p-1],str) else doc[p-1].get_text()) for p in pages]
        def image_needed(t):
            return len(t.strip()) < 45 or bool(re.search(r'[∫∑∏√∞≤≥≠∂∀∃]|\blim\b',t))
        visual = [p for p,t in pairs if image_needed(t)]
        if visual and not client.cfg.get('vision', True):
            raise ValueError('所选页含扫描或公式，需在 AI 接入启用支持图片的模型。')
        parts = []
        for i,(p,t) in enumerate(pairs,1):
            client.check()
            if p in visual:
                progress(f'准备教材原页 {i}/{len(pairs)}')
                parts.append({'type':'text','text':f'教材实际 PDF 第 {p} 页，以下是该页原图：'})
                parts.append(core.image_part(core.png_page(book['path'],p,1.7)))
            else:
                parts.append({'type':'text','text':f'教材实际 PDF 第 {p} 页正文：\n'+t})
    return parts

def answer_reading(book, page, question, history, cancel, progress, mode='page'):
    from reading_context import answer_reading as answer
    return answer(book, page, question, history, cancel, progress, mode)
