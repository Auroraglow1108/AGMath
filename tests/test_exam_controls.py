import json,time,uuid
from threading import Event
from unittest import TestCase,mock
from _isolated_env import temporary
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QWidget
from exam_controls import StepCard,CardsGrid
from studio_ui import PaperDialog,render_question
import studio_exam as exam

class ControlsTests(TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_counter_buttons_limits_and_keyboard_editing(self):
        card=StepCard('选择题',0,20,3);card.apply_theme(False);card.show()
        QTest.mouseClick(card.plus,Qt.LeftButton);self.assertEqual(card.spin.value(),4)
        QTest.mouseClick(card.minus,Qt.LeftButton);self.assertEqual(card.spin.value(),3)
        card.spin.setValue(0);self.assertFalse(card.minus.isEnabled())
        card.spin.setValue(20);self.assertFalse(card.plus.isEnabled())
        edited=[];card.spin.valueChanged.connect(edited.append)
        card.spin.setFocus();card.spin.selectAll();QTest.keyClicks(card.spin,'12');self.assertEqual(edited[-1],12);QTest.keyClick(card.spin,Qt.Key_Return)
        self.assertEqual(card.spin.value(),12)
        card.close()
    def test_settings_cards_reflow_without_changing_values(self):
        cards=[StepCard(str(n),0,20,n) for n in range(4)]
        grid=CardsGrid(cards);grid.resize(1000,112);grid.show();self.app.processEvents()
        self.assertEqual(grid.columns,4)
        grid.resize(600,112);self.app.processEvents();self.assertEqual(grid.columns,2)
        self.assertEqual([c.spin.value() for c in cards],[0,1,2,3])
        for i,c in enumerate(cards):
            for other in cards[i+1:]:self.assertFalse(c.geometry().intersects(other.geometry()))
        grid.close()
    def test_choice_card_whole_area_saves_selection_and_small_dialog_keeps_navigation(self):
        ident='controls-'+uuid.uuid4().hex
        paper=[dict(id='1',kind='choice',question='计算1+1。',options=['1','2','3','4'],answer='B',solution='2',accepted=[],page=1),
               dict(id='2',kind='blank',question='方程正根',options=[],answer='3',solution='3',accepted=[],page=1)]
        with exam.db() as c:
            c.execute('INSERT INTO studio_attempts(id,book,title,config,paper,status,started) VALUES(?,?,?,?,?,?,?)',
                      (ident,'fixture','按钮测试',json.dumps(dict(pages=[1],labels=['测试'],difficulty=4,minutes=0)),json.dumps(paper),'ready',time.time()))
        exam.begin(ident);owner=QWidget();owner.light=False
        dialog=PaperDialog(owner,exam.view(ident),{'1':'<p>计算1+1。A.1　B.2　C.3　D.4</p>','2':'<p>填写答案</p>'})
        dialog.resize(620,560);dialog.show();self.app.processEvents()
        button=dialog.group.button(ord('C'))
        QTest.mouseClick(button,Qt.LeftButton,pos=QPoint(button.width()-8,button.height()-8))
        self.assertEqual(exam.view(ident)['answers']['1'],'C')
        button.setFocus();QTest.keyClick(button,Qt.Key_Right)
        self.assertEqual(exam.view(ident)['answers']['1'],'D')
        QTest.mouseClick(button,Qt.LeftButton)
        dialog.move(1);dialog.entry.setText('3');dialog.move(-1)
        self.assertTrue(button.isChecked())
        dialog.clear_answer();self.assertIsNone(dialog.group.checkedButton())
        self.assertLessEqual(dialog.jump.mapTo(dialog,QPoint(0,dialog.jump.height())).y(),dialog.height())
        late=[];dialog.fit_timer.timeout.connect(lambda:late.append(True));dialog.fit_timer.start(0)
        dialog.finish();self.app.processEvents();self.assertEqual(late,[]);owner.close();self.app.processEvents()
    def test_formula_update_preserves_current_answer_and_ignores_previous_question(self):
        ident='controls-'+uuid.uuid4().hex
        paper=[dict(id=str(n),kind='blank',question=fr'第 {n} 道计算题 \(x^{n+11}\)。',
                    options=[],answer='3',solution='3',accepted=[],page=1) for n in (1,2)]
        with exam.db() as c:
            c.execute('INSERT INTO studio_attempts(id,book,title,config,paper,status,started) VALUES(?,?,?,?,?,?,?)',
                      (ident,'fixture','排版测试',json.dumps(dict(pages=[1],labels=['测试'],difficulty=4,minutes=0)),json.dumps(paper),'ready',time.time()))
        exam.begin(ident)
        ready=Event()
        def render(question,color,*,defer_math=False,cancelled=None):
            if not defer_math:ready.wait(5)
            return render_question(question,color,defer_math=defer_math,cancelled=cancelled)
        owner=QWidget()
        with mock.patch('studio_ui.render_question',render):
            dialog=PaperDialog(owner,exam.view(ident))
            try:
                self.assertIn('第 1 道计算题',dialog.question.toPlainText())
                dialog.move(1)
                dialog.entry.setText('在线作答')
                self.assertIn('第 2 道计算题',dialog.question.toPlainText())
                ready.set()
                deadline=time.monotonic()+8
                while '<img' not in dialog.question.toHtml() and time.monotonic()<deadline:
                    QTest.qWait(10)
                self.assertIn('<img',dialog.question.toHtml())
                self.assertIn('第 2 道计算题',dialog.question.toPlainText())
                self.assertEqual(dialog.entry.text(),'在线作答')
                self.assertEqual(exam.view(ident)['answers']['2'],'在线作答')
            finally:
                ready.set()
                dialog.finish()
                owner.close()
