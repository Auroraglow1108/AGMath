import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'source'))
import _isolated_env
import core
from app import Window
from book_index import INDEX_VERSION
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication


class DirectoryUpgradeTests(unittest.TestCase):
 def setUp(self):
  self.qt = QApplication.instance() or QApplication([])
  folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir=_isolated_env.temporary.name)))
  suite_library = core.ROOT / 'data' / 'library.sqlite3'
  connect = sqlite3.connect
  def connect_fixture(database, *args, **kwargs):
   if database == suite_library or database == str(suite_library):
    database = folder / 'library.sqlite3'
   return connect(database, *args, **kwargs)
  self.enterContext(patch.object(sqlite3, 'connect', connect_fixture))
  self.bid = 'toc-upgrade-' + uuid4().hex
  self.pdf = folder / 'original.pdf'
  front = [(1, '封面', 1), (1, '书名', 2), (1, '版权', 3), (1, '前言', 4), (1, '目录', 5)]
  outline = front + [(1, str(p-6), p) for p in range(7, 24)] + [(1, '封底', 24)]
  with core.fitz.open() as doc:
   for _ in range(24):doc.new_page()
   doc.set_toc(outline)
   doc.save(self.pdf)
  rows = [dict(level=level, title=title, page=page, source='PDF书签') for level,title,page in outline]
  self.old = dict(toc=rows, texts=['']*24, exercises=[], scanned=24, index_version=4)
  with core.connection() as db:
   db.execute('INSERT INTO books(id,title,path,pages,index_json) VALUES(?,?,?,?,?)',
              (self.bid, '测试教材', str(self.pdf), 24, json.dumps(self.old)))
  self.scanned = {5: [('第1章 导数', 1), ('1.1 定义', 1), ('习题', 4),
                      ('第2章 积分', 9), ('2.1 积分法', 9), ('习题', 14)]}

 def test_current_reader_replaces_legacy_bookmarks_without_reopening_pdf(self):
  entered, release = threading.Event(), threading.Event()
  main_thread = threading.get_ident()
  def inspect(*args,on_contents=None):
   self.assertNotEqual(main_thread, threading.get_ident())
   on_contents({5: self.scanned[5][:3]})
   entered.set()
   if not release.wait(8):raise RuntimeError('Timed out waiting for test reader')
   return self.scanned
  window = Window()
  try:
   window.reload_books(self.bid)
   self.assertEqual(window.toc.count(), 6)
   self.assertEqual(core.pending_directory_repairs(), [self.bid])
   with patch('directory_scan.inspect_document', side_effect=inspect), patch('directory_scan.verify_chapter_openings',return_value=False), patch.object(window.continuous, 'load') as reload_pdf:
    window.start_directory_updates()
    self.assertTrue(entered.wait(5))
    self.qt.processEvents()
    self.assertTrue(window.toc.findItems('1.1 定义',Qt.MatchContains))
    self.assertFalse(window.toc.findItems('第2章 积分',Qt.MatchContains))
    self.assertEqual(core.index_of(core.book(self.bid))['index_version'],4)
    self.assertFalse(window.busy)
    window.jump_to(12)
    self.assertEqual(window.page_number.value(), 12)
    release.set()
    end = time.monotonic() + 8
    while window.directory_task is not None and time.monotonic() < end:
     self.qt.processEvents()
     time.sleep(.01)
    self.assertIsNone(window.directory_task)
    reload_pdf.assert_not_called()
    self.assertEqual(window.read_index['index_version'], INDEX_VERSION)
    self.assertEqual(window.page_number.value(), 12)
    self.assertNotIn(self.bid, core.pending_directory_repairs())
    self.assertEqual(window.exercises.count(), 2)
    self.assertEqual(window.chapter_list.count(), 2)
    row = window.toc.findItems('第2章 积分', Qt.MatchContains)[0]
    window.goto_item(row)
    self.assertEqual(window.page_number.value(), 15)
  finally:
   release.set()
   window.close()
   self.qt.processEvents()

 def test_concurrent_manual_corrections_are_not_replaced_by_old_worker(self):
  edited = {**self.old, 'manual_exercises': [{'title':'习题 1','page':10,'end_page':12}]}
  def inspect(*args,**kwargs):
   with core.connection() as db:
    db.execute('UPDATE books SET index_json=? WHERE id=?', (json.dumps(edited), self.bid))
   return self.scanned
  with patch('directory_scan.inspect_document', side_effect=inspect), patch('directory_scan.verify_chapter_openings',return_value=False):
   core.rebuild_book_index(self.bid)
  self.assertEqual(core.index_of(core.book(self.bid)), edited)
  with patch('directory_scan.inspect_document', return_value=self.scanned), patch('directory_scan.verify_chapter_openings',return_value=False):
   core.rebuild_book_index(self.bid)
  result = core.index_of(core.book(self.bid))
  self.assertEqual(result['index_version'], INDEX_VERSION)
  self.assertEqual(result['manual_exercises'], edited['manual_exercises'])

 def test_cover_numbering_cannot_supply_preview_destinations(self):
  numbers=[(1,str(p),p) for p in range(1,25)]
  self.assertEqual(core.preview_directory(numbers,self.scanned,24),[])

 def test_automatic_merge_upgrade_reuses_verified_scan_but_manual_rebuild_reads_pdf(self):
  stored={**self.old,'index_version':6,'scanned_contents':self.scanned}
  for automatic in (True,False):
   with self.subTest(automatic=automatic),core.connection() as db:
    db.execute('UPDATE books SET index_json=? WHERE id=?',(json.dumps(stored),self.bid))
   with patch('directory_scan.inspect_document',return_value=self.scanned) as inspect, patch('directory_scan.verify_chapter_openings',return_value=False):
    core.rebuild_book_index(self.bid,automatic=automatic)
   self.assertEqual(inspect.call_args.args[5],{'5':[[a,b] for a,b in self.scanned[5]]} if automatic else None)
