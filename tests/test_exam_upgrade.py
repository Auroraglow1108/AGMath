import json,threading,re
from pathlib import Path
from unittest import TestCase,mock
from _isolated_env import temporary
import core,studio_exam as exam
from answer_checks import abstained,set_equivalent,blank_decision
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QTextBrowser
from PySide6.QtTest import QTest

class UpgradeTests(TestCase):
 @classmethod
 def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
 def fixture(self,answer='B^c',student='不知道'):
  q=dict(id='1',kind='blank',question=r'设全集为 \(X\)，\(A,B\) 是其子集。已知 \(A\subseteq B\)，求 \((A\cup B)^c\)。',options=[],answer=answer,accepted=[],solution=r'由 \(A\subseteq B\)，有 \((A\cup B)^c=B^c\)。',page=1)
  import uuid,time
  ident=uuid.uuid4().hex
  with exam.db() as c:c.execute('INSERT INTO studio_attempts(id,book,title,config,paper,answers,status,started) VALUES(?,?,?,?,?,?,?,?)',(ident,'fixture','数学自检',json.dumps(dict(pages=[1],labels=['第一章'],difficulty=4,minutes=0)),json.dumps([q]),json.dumps({'1':student}),'sealed',time.time()))
  return ident
 def test_inline_math_has_no_block_wrapper(self):
  from chat_style import markdown
  h=markdown(r'设全集为 \(X\)，\(A,B\) 是 \(X\) 的子集。')
  self.assertNotIn('<div',h);self.assertNotIn('<br>',h);self.assertEqual(h.count('<img'),3)
  b=QTextBrowser();b.resize(1000,250);b.setHtml(h);b.show();QTest.qWait(10)
  self.assertLess(b.document().size().height(),80);b.close()
 def test_display_math_still_has_its_own_line(self):
  from chat_style import markdown
  self.assertIn('<br>',markdown(r'因此 \[x^2=1\]。'))
 def test_abstention_and_valid_math_are_distinct(self):
  for value in ['不知道','不会做','I don’t know','未作答']:self.assertTrue(abstained(value),value)
  for value in ['不存在','无解','∅','不知道结果，但已推出 x=2']:self.assertFalse(abstained(value),value)
 def test_set_equivalence_obeys_assumptions(self):
  q=r'已知 \(A\subset B\)，求 \((A\cup B)^c\)。'
  self.assertTrue(set_equivalent('B^c',r'A^c\cap B^c',q))
  self.assertFalse(set_equivalent('A^c','B^c',q))
  self.assertFalse(set_equivalent('B^c',r'A^c\cap B^c','设集合 A,B'))
  self.assertIsNone(set_equivalent('__import__("os")','B^c',q))
  self.assertIsNone(set_equivalent('Ac','A',q))
 def test_unknown_is_incorrect_without_ai_and_old_report_can_be_repaired(self):
  ident=self.fixture()
  with mock.patch.object(core,'Client') as client:rid=exam.grade(ident,threading.Event(),lambda _:None);client.assert_not_called()
  self.assertEqual(exam.view(ident)['outcome']['score'],0)
  with exam.db() as c:
   r=json.loads(c.execute('SELECT result FROM reports WHERE id=?',(rid,)).fetchone()[0]);r['items'][0]['verdict']='uncertain';c.execute('UPDATE reports SET result=? WHERE id=?',(json.dumps(r),rid))
  self.assertGreaterEqual(exam.repair_known_results(),1);self.assertEqual(exam.view(ident)['outcome']['max_score'],1)
 def test_regrade_updates_existing_report(self):
  ident=self.fixture(student='B^c');rid=exam.grade(ident,threading.Event(),lambda _:None)
  self.assertEqual(exam.grade(ident,threading.Event(),lambda _:None,True),rid)
 def test_pdf_does_not_expose_key_before_grading(self):
  from exam_pdf import export_exam
  ident=self.fixture(answer='PRIVATE_ANSWER_SENTINEL')
  target=core.ROOT/'test-paper.pdf';export_exam(ident,target)
  with core.fitz.open(target) as pdf:text=''.join(p.get_text() for p in pdf)
  self.assertNotIn('PRIVATE_ANSWER_SENTINEL',text)
  with self.assertRaises(ValueError):export_exam(ident,core.ROOT/'forbidden.pdf',True)
  ident=self.fixture(student='B^c');exam.grade(ident,threading.Event(),lambda _:None)
  export_exam(ident,core.ROOT/'with-key.pdf',True)
  with core.fitz.open(core.ROOT/'with-key.pdf') as pdf:
   text=''.join(p.get_text() for p in pdf);self.assertIn('参考答案',text);self.assertNotIn('\ufffd',text)
 def test_focus_workspace_restores_widget_and_state(self):
  from workspace import FocusWorkspace
  owner=QWidget();owner.abort=lambda:None;owner.busy=False
  layout=QVBoxLayout(owner);a=QTextBrowser();a.setPlainText('retained content');b=QWidget()
  panel=FocusWorkspace(owner,[('a',a),('b',b)],[('A',('a',)),('B',('b',)),('Both',('a','b'))],'A');layout.addWidget(panel);owner.show();QTest.qWait(10)
  self.assertTrue(b.isHidden());panel.choose('B');self.assertTrue(a.isHidden())
  panel.toggle_full();QTest.qWait(10);self.assertTrue(panel.dialog.isFullScreen());panel.dialog.reject();QTest.qWait(10)
  self.assertIsNone(panel.dialog);self.assertIs(panel.parentWidget(),owner);self.assertEqual(a.toPlainText(),'retained content');owner.close()
