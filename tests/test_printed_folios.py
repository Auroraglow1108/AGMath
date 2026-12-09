import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'source'))
from book_index import build
from directory_scan import printed_labels


class PrintedFoliosTests(unittest.TestCase):
    directory = {2: [('Foundations', 1), ('Energy', 5), ('Patterns', 8), ('Exercises', 11)]}

    def document(self, folio):
        doc = pymupdf.open()
        self.addCleanup(doc.close)
        for n in range(1, 23):
            page = doc.new_page(width=420, height=600)
            page.insert_text((45, 220), 'A paragraph of body text, long enough to be read without image recognition.')
            if n >= 4:
                page.insert_text((350, 578), str(folio(n)))
        return doc

    def test_sheet_labels_and_one_bookmark_do_not_override_printed_folios(self):
        doc = self.document(lambda n: n - 3)
        doc.set_page_labels([{'startpage': 0, 'prefix': '', 'style': 'D', 'firstpagenum': 1}])
        outline = [[1, 'Contents', 2], [1, 'Chapter 1', 4],
                   *[[2, str(n), n] for n in range(1, 23)]]
        with patch('printed_folios._image_numbers', side_effect=AssertionError('unexpected OCR')):
            labels = printed_labels(doc, self.directory, outline, lambda _: None, None)
        result = build([''] * len(doc), outline, scanned_contents=self.directory, page_labels=labels)
        self.assertEqual(result['printed_offset'], 3)
        self.assertEqual([(r['title'], r['page']) for r in result['toc'] if r.get('contents_page')],
                         [('Foundations', 4), ('Energy', 8), ('Patterns', 11), ('Exercises', 14)])

    def test_repeated_margin_numbers_are_not_page_labels(self):
        doc = self.document(lambda _: 2)
        self.assertEqual(printed_labels(doc, self.directory, [], lambda _: None, None), [])

    def test_section_only_scan_can_use_numbers_visible_in_page_images(self):
        doc = pymupdf.open()
        self.addCleanup(doc.close)
        for _ in range(22):
            doc.new_page()
        with patch('printed_folios._image_numbers', side_effect=lambda page: {page.number-2} if page.number>=3 else set()):
            labels = printed_labels(doc, self.directory, [], lambda _: None, None)
        self.assertGreaterEqual(len(labels), 3)
        self.assertEqual({pdf_page - printed for printed, pdf_page in labels}, {3})
