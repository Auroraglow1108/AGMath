import sys,json,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'source'))
from _isolated_env import temporary
import core
class DeleteBookTests(unittest.TestCase):
 def test_delete_retains_history_file_and_restore(self):
  assert core.ROOT==Path(temporary.name)
  p=core.ROOT/'books/delete-test.pdf';p.write_bytes(b'original-book-bytes')
  with core.connection() as c:
   c.execute('INSERT INTO books(id,title,path,pages,index_json) VALUES(?,?,?,?,?)',('delete-test','Delete test',str(p),1,'{}'))
   rid=c.execute('INSERT INTO reports(book,result,files) VALUES(?,?,?)',('delete-test','{"items":[]}','[]')).lastrowid
   c.execute('INSERT INTO chats(report,role,text) VALUES(?,?,?)',(rid,'user','Keep discussion'))
  core.archive_book('delete-test')
  self.assertNotIn('delete-test',[b['id'] for b in core.books()]);self.assertTrue(core.book('delete-test')['archived']);self.assertEqual(p.read_bytes(),b'original-book-bytes')
  with core.connection() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM reports WHERE id=?',(rid,)).fetchone()[0],1);self.assertEqual(c.execute('SELECT text FROM chats WHERE report=?',(rid,)).fetchone()[0],'Keep discussion')
  core.archive_book('delete-test',False);self.assertIn('delete-test',[b['id'] for b in core.books()])
 def test_unknown_book_rejected(self):
  with self.assertRaises(ValueError):core.archive_book('nonexistent-delete-test')
if __name__=='__main__':unittest.main()
