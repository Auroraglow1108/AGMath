"""Calibrate a printed contents page using page numbers visible in the book."""
import re
import unicodedata
from collections import defaultdict


_FOLIO = re.compile(r'(?:第\s*|page\s+)?(\d{1,4})(?:\s*页)?', re.I)


def _number(text):
    label = unicodedata.normalize('NFKC', text).strip(' \t\n—–-·•|')
    match = _FOLIO.fullmatch(label.strip())
    return int(match[1]) if match and int(match[1]) > 0 else None


def _margins(page):
    from pymupdf import Rect
    r = page.rect
    height = r.height * .10
    return (Rect(r.x0, r.y0, r.x1, r.y0 + height), Rect(r.x0, r.y1 - height, r.x1, r.y1))


def _text_numbers(page):
    numbers = set()
    for margin in _margins(page):
        lines = defaultdict(list)
        for x, _, _, _, word, block, line, _ in page.get_text('words', clip=margin):
            lines[block, line].append((x, word))
        for words in lines.values():
            value = _number(' '.join(word for _, word in sorted(words)))
            if value:
                numbers.add(value)
    return numbers


def _image_numbers(page):
    import numpy as np
    from pymupdf import Matrix, csRGB
    from local_ocr import engine
    numbers = set()
    for margin in _margins(page):
        scale = min(3.0, 1450 / max(1, margin.width))
        image = page.get_pixmap(matrix=Matrix(scale, scale), clip=margin, colorspace=csRGB, alpha=False)
        pixels = np.frombuffer(image.samples, dtype=np.uint8).reshape(image.height, image.width, 3)
        rows, _ = engine()(pixels, use_cls=False)
        for _, text, score in rows or []:
            value = _number(text)
            if value and float(score) >= .70:
                numbers.add(value)
    return numbers


def visible_labels(document, contents_end, first_printed, progress, cancel):
    """Accept a unique offset corroborated by at least three separate pages."""
    remaining = len(document) - contents_end
    if remaining < 3:
        return []
    probes = sorted({contents_end + n for n in (1, 3, 5, remaining//4, remaining//2,
                    3*remaining//4, remaining-2) if 1 <= n <= remaining})
    evidence = defaultdict(set)
    image_pages = []

    def record(page_number, numbers):
        for printed in numbers:
            offset = page_number - printed
            if contents_end < first_printed + offset <= len(document):
                evidence[offset].add((printed, page_number))

    def agreed():
        candidates = sorted(evidence.values(), key=len, reverse=True)
        if candidates and len(candidates[0]) >= 3 and (len(candidates) == 1 or
                len(candidates[0]) >= len(candidates[1]) + 2):
            return sorted(candidates[0])
        return []

    for page_number in probes:
        if cancel and cancel.is_set():
            raise InterruptedError('已停止核对目录页码。')
        page = document[page_number - 1]
        numbers = _text_numbers(page)
        record(page_number, numbers)
        if not numbers and len(page.get_text().strip()) < 40:
            image_pages.append(page_number)
    anchors = agreed()
    if anchors:
        return anchors
    for page_number in image_pages:
        if cancel and cancel.is_set():
            raise InterruptedError('已停止核对目录页码。')
        progress(f'核对正文印刷页码 · PDF 第 {page_number} 页')
        record(page_number, _image_numbers(document[page_number - 1]))
    return agreed()
