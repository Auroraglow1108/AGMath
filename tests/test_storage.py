import json,os,sys,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from _isolated_env import temporary
import core,studio_paths,studio_errors

class StorageTests(unittest.TestCase):
 def test_install_relative_and_legacy_locations(self):
  folder=core.ROOT/'custom-install';folder.mkdir(exist_ok=True)
  self.assertEqual(studio_paths.default_root(folder),folder/'library')
  old=core.ROOT/'legacy';(old/'library/data').mkdir(parents=True,exist_ok=True);(old/'library/data/library.sqlite3').touch()
  self.assertEqual(studio_paths.default_root(old/'app'),old/'library')
 def test_root_not_restricted_to_a_drive(self):
  with patch.dict(os.environ,{'AGMATH_HOME':str(core.ROOT/'different-drive-setting')}):
   self.assertEqual(studio_paths.select_root(),core.ROOT/'different-drive-setting')
 def test_moved_library_uses_current_book_copy(self):
  source=core.ROOT/'portable-fixture.pdf'
  with core.fitz.open() as doc:doc.new_page().insert_text((50,50),'Portable PDF');doc.save(source)
  bid=core.scan_book(source)
  with core.connection() as c:c.execute('UPDATE books SET path=? WHERE id=?',('Z:/missing-old-computer/library/books/'+bid+'.pdf',bid))
  self.assertEqual(Path(core.book(bid)['path']),core.ROOT/'books'/(bid+'.pdf'))
 def test_missing_builtin_restores_from_bundle(self):
  import hashlib
  assets=core.ROOT/'fixture-assets';(assets/'textbooks').mkdir(parents=True,exist_ok=True)
  file=assets/'textbooks/sample.pdf'
  with core.fitz.open() as doc:doc.new_page().insert_text((50,50),'Restore fixture');doc.save(file)
  bid=hashlib.sha256(file.read_bytes()).hexdigest()
  (assets/'textbooks/catalog.json').write_text(json.dumps([dict(sha256=bid,file='textbooks/sample.pdf')]),'utf8')
  with core.connection() as c:c.execute('INSERT OR REPLACE INTO books(id,title,path,pages,index_json) VALUES(?,?,?,?,?)',(bid,'Test','Z:/gone.pdf',1,'{}'))
  with patch.object(core,'ASSETS',assets):self.assertTrue(Path(core.book(bid)['path']).is_file())
 def test_error_reports_real_filename_and_stage_in_log(self):
  error=FileNotFoundError(2,'File missing','missing-example.pdf');message=studio_errors.explain(error)
  self.assertIn('missing-example.pdf',message);self.assertNotIn('E 盘',message)
  studio_errors.record(error,'读取当前教材原页')
  log=json.loads((core.ROOT/'data/last-task-error.json').read_text('utf8'))
  self.assertEqual(log['stage'],'读取当前教材原页');self.assertEqual(log['type'],'FileNotFoundError')
 def test_exports_allow_other_drives(self):
  from app import Window
  self.assertTrue(Window.export_on_e(None,'F:/exports/example.pdf'))
  self.assertFalse(Window.export_on_e(None,''))
