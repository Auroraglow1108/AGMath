import sys,json,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'source'))
from _isolated_env import temporary
import core,ag_notebook as store
from PySide6.QtWidgets import QApplication,QWidget,QLabel,QVBoxLayout
from PySide6.QtCore import QThreadPool,Qt
class Owner(QWidget):
 light=False
 result=None
 def __init__(self):
  super().__init__();self.status=QLabel();self.exported=None
 def export_scorecard(self):pass
 def choose_pdf(self,rows,notebook):self.exported=(rows,notebook)
 def dialog_layout(self,dialog):return QVBoxLayout(dialog)
class RecordsTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
 def tearDown(self):QThreadPool.globalInstance().waitForDone()
 def test_groups_names_and_history(self):
  assert core.ROOT==Path(temporary.name)
  store.setup()
  with core.connection() as c:
   c.execute("DELETE FROM notebook");c.execute("DELETE FROM reports")
  from study_records import NotebookPage,StudyHub
  item={'id':'fixture-topic','number':'7(2)','question':'求行列式的值','verdict':'incorrect','recognized':'','solution':'D=0','reason':'行列式计算错误','first_error':'符号','improvements':[]}
  ids=[]
  with core.connection() as c:
   for bid,path in [('book-A','C:/one/HOMEWORK.pdf'),('book-A','C:/two/homework.PDF'),('book-B','C:/three/homework.pdf')]:
    result={'book':bid,'items':[item],'chapters':['第一章']};rid=c.execute('INSERT INTO reports(book,result,files) VALUES(?,?,?)',(bid,json.dumps(result),json.dumps([path]))).lastrowid;ids.append((rid,result))
  for rid,result in ids:store.collect(rid,result,item)
  owner=Owner();hub=StudyHub(owner);notebook=NotebookPage(owner)
  self.assertEqual([hub.tabs.tabText(i) for i in range(hub.tabs.count())],['成绩单','提交历史'])
  self.assertEqual(notebook.book_filter.count(),2);self.assertEqual(hub.history.topLevelItemCount(),2)
  roots=[hub.history.topLevelItem(i) for i in range(2)];group=next(r for r in roots if r.childCount());self.assertEqual(group.childCount(),1);self.assertFalse(group.isExpanded());self.assertEqual(group.data(0,Qt.UserRole),ids[1][0]);self.assertEqual(group.child(0).data(0,Qt.UserRole),ids[0][0])
  notebook.book_filter.setCurrentIndex(notebook.book_filter.findData('book-A'))
  self.assertEqual(notebook.list.count(),2)
  self.assertIn('行列式',notebook.list.item(0).text())
  self.assertNotIn('7(2)',notebook.list.item(0).text())
  notebook.topic_name.setText('余子式符号');notebook.rename_topic();nid=notebook.current_id
  notebook.list.item(1).setCheckState(Qt.Unchecked)
  notebook.checks['extension'].setChecked(False)
  notebook.reload()
  self.assertEqual(next(r for r in store.entries() if r['id']==nid)['title'],'余子式符号')
  self.assertIn('7(2)',notebook.edits['question'].toPlainText())
  self.assertEqual(notebook.list.item(1).checkState(),Qt.Unchecked)
  notebook.search.setText('符号');self.assertEqual(notebook.list.count(),1)
  notebook.export()
  rows,is_notebook=owner.exported
  self.assertTrue(is_notebook)
  self.assertEqual([row['id'] for row in rows],[nid])
  self.assertNotIn('extension',json.loads(rows[0]['fields_json'])['included'])
  notebook.search.setText('无此考点')
  self.assertFalse(notebook.export_button.isEnabled())
  notebook.collect_all()
  self.assertTrue(owner.status.text().startswith('没有新的'))
  notebook.close();hub.close();owner.close()
 def test_api_control_escape_recovers(self):
  from math_render import normalize_formula
  self.assertEqual(normalize_formula("|-"+chr(12)+"rac13|<1"),r"|-\frac{1}{3}|<1")
 def test_json_shorthand_fraction_does_not_become_formfeed(self):
  self.assertEqual(core.parse_json(r'{"solution":"|-\frac13|<1"}')['solution'],r'|-\frac13|<1')
 def test_unclosed_display_keeps_arrow_and_matrix_together(self):
  from math_render import readable_input,pieces
  f=r"\begin{vmatrix}1&2\\3&4\end{vmatrix}\xrightarrow[r_2-r_1]{r_1+r_2}\begin{vmatrix}1&2\\2&2\end{vmatrix}"
  self.assertEqual(list(pieces(readable_input("证明："+r"\["+f))),[(False,"证明："),(True,f)])
 def test_windows_path_is_not_math(self):
  from math_render import readable_input,pieces
  self.assertEqual(list(pieces(readable_input(r"D:\AGHomework\data\image.png"))),[(False,r"D:\AGHomework\data\image.png")])
 def test_shorthand_preserves_tex_values(self):
  from math_render import normalize_formula
  self.assertEqual(normalize_formula(r'|-\frac13|<1'),r'|-\frac{1}{3}|<1');self.assertEqual(normalize_formula(r'\frac{12}{34}'),r'\frac{12}{34}')
if __name__=='__main__':unittest.main()
