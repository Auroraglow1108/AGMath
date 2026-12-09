import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'source'))
import book_index
from directory_scan import inspect_document, verify_chapter_openings, verify_conflicting_targets


class DirectoryDiscoveryTests(unittest.TestCase):
    def test_binding_labels_and_page_counters_are_not_a_directory(self):
        labels = ['封面','封底','版权页','Front cover','Back cover','目录','Page 001','Page 2 of 48','PDF 第 3 页']
        self.assertTrue(book_index.directory_missing({'toc':[{'title':label} for label in labels]}))
        self.assertFalse(book_index.directory_missing({'toc':[{'title':'Chapter 1 Introduction'}]}))

    def test_ordinary_ordinals_are_preserved_inside_titles(self):
        self.assertEqual(book_index.clean('第二章 热力学第一定律'),'第2章 热力学第一定律')

    def inspect_scan(self, bookmarks, saved):
        # This science book has an unmarked two-page contents and one chapter bookmark.
        full=[('Chapter 1 Materials',1),('1.1 Metals',2),('1.2 Polymers',5),('Chapter 2 Flow',7)]
        tail=[('2.1 Viscosity',8),('Exercises',11)]
        def ocr(page, *, columns=False):
            return {2:full,3:tail}.get(page.number,[])
        with pymupdf.open() as document,patch('directory_scan.ocr_page',side_effect=ocr):
            for _ in range(18):
                document.new_page()
            result=inspect_document(document,['']*18,bookmarks,lambda _:None,None,saved)
        self.assertEqual(result,{3:full,4:tail})

    def test_partial_chapter_bookmark_still_discovers_scan_and_sparse_final_page(self):
        self.inspect_scan([(1,'Chapter 1 Materials',6)],{})

    def test_page_one_on_cover_does_not_end_scan_before_contents(self):
        self.inspect_scan([(1,'Page 1',1),(1,'Contents',3)],None)

    def test_misread_chapter_page_is_corrected_at_verified_body_heading(self):
        contents={2:[('Chapter 1 Forces',1),('Exercises',13),('Chapter 2 Moton',7),
                     ('2.0 Introduction',17),('2.1 Velocity',19)]}
        with pymupdf.open() as document:
            for n in range(25):
                page=document.new_page()
                text={4:'Chapter 1 Forces',20:'Chapter 2 Motion'}.get(n+1,'Previous lesson')
                page.insert_text((100,125),text,fontsize=18)
            self.assertTrue(verify_chapter_openings(document,contents,3,lambda _:None,None))
            self.assertEqual(contents[2][2],('Chapter 2 Motion',17))

    def test_equivalent_unnumbered_bookmarks_merge_without_losing_other_rows(self):
        contents={2:[('1 Foundations',1),('1.1 Pressure',1),('1.2 Pressure',1),
                     ('1.3 Temperature',1),('1.4 Exercises',4),('1.5 Exercises',8),
                     ('A Data',10),('A.1 Tables',10)]}
        outline=[(1,'Foundations',6),(2,'Pressure',6),(2,'Temperature',6),(2,'Exercises',9),
                 (2,'Exercises',13),(1,'Data',15),(2,'Tables',15),(2,'Appendix notes',15)]
        index=book_index.build(['']*20,outline,scanned_contents=contents,page_labels=[(1,6),(2,7)])
        self.assertEqual([r['title'] for r in index['toc']], [s for s,_ in contents[2]]+['Appendix notes'])
        self.assertEqual([(r['title'],r['page']) for r in index['exercises']],
                         [('1.4 Exercises',9),('1.5 Exercises',13)])
        self.assertEqual([r['level'] for r in index['toc'][:8]],[1,2,2,2,2,2,1,2])

    def test_integer_in_an_ordinary_title_needs_structure_or_body_evidence(self):
        rows={1:[('1 Forces',1),('1 Important observations',2),('Next topic',6)]}
        self.assertEqual(book_index.bare_chapter_titles(rows,['Chapter 1\nForces']),{'1 Forces':'1'})

    def test_multiple_section_exercises_and_misread_digit_in_a_chapter_start(self):
        contents={2:[('第1章 函数',1),('§1 定义',1),('习题',7),('§2 运算',8),
                     ('习题',16),('第2章 极限',2),('§1 定义',21),('习题',24)]}
        outline=[(1,'第一章 函数',10),(2,'§1 定义',10),(3,'习题',16),(2,'§2 运算',17),
                 (3,'习题',25),(1,'第二章 极限',30),(2,'§1 定义',30),(3,'习题',33)]
        idx=book_index.build(['']*40,outline,scanned_contents=contents,page_labels=[(1,10),(2,11)])
        self.assertEqual([(r['title'],r['page']) for r in idx['toc'] if book_index.chapter_id(r['title'])],
                         [('第1章 函数',10),('第2章 极限',30)])
        self.assertEqual([r['page'] for r in idx['exercises']],[16,25,33])

    def test_equivalent_typographic_quotes_keep_a_single_title(self):
        rows={2:[('3.1 Newton’s Method',7),('3.2 Fixed‑Point Method',10)]}
        outline=[(2,"Newton's Method",12),(2,'Fixed-Point Method',15)]
        idx=book_index.build(['']*20,outline,scanned_contents=rows,page_labels=[(1,6),(2,7)])
        self.assertEqual(len(idx['toc']),2)

    def test_conflicting_index_link_and_dropped_chapter_digit_need_actual_headings(self):
        scanned={2:[('Chapter 15 Integrals',1),('Chapter 6 Fourier series',6),('Index',12)]}
        outline=[[1,'Chapter 15 Integrals',4],[1,'Chapter 16 Fourier series',9],[1,'Index',13]]
        with pymupdf.open() as doc:
            for n in range(1,17):
                page=doc.new_page()
                page.insert_text((72,100),{4:'Chapter 15 Integrals',9:'Chapter 16 Fourier series',
                                            13:'Answers',15:'Index'}.get(n,'Notes'))
            self.assertTrue(verify_conflicting_targets(doc,scanned,outline,3,lambda _:None,None))
            self.assertEqual(scanned[2][1],('Chapter 16 Fourier series',6))
            self.assertEqual(outline[-1][2],15)


if __name__=='__main__':
    unittest.main()
