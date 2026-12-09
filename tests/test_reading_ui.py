import json
import time
import uuid
from unittest import TestCase, mock
from _isolated_env import temporary
from PySide6.QtCore import QCoreApplication, QEvent, Qt, QThreadPool, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget, QLabel, QPushButton
import chat_sessions
import core
import reading_store as store
from reading_chat import ReadingChat
from workspace import FocusWorkspace


class Owner(QWidget):
    def __init__(self):
        super().__init__()
        self.light = False
        self.busy = False
        self.status = QLabel('')
        self.notes = []
        self.opened = []
        self.read_workspace = mock.Mock()

    def abort(self):
        self.busy = False

    def run_task(self, work, done):
        self.busy = True
        self.work, self.done = work, done

    def note(self, text):
        self.notes.append(text)

    def open_studio_page(self, bid, page):
        self.opened.append((bid, page))


class ReadingUiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        store.initialize()
        self.bids = ['ui-reading-'+uuid.uuid4().hex for _ in range(2)]
        path = core.ROOT/'ui-reading.pdf'
        if not path.exists():
            with core.fitz.open() as d:
                for _ in range(6):
                    d.new_page()
                d.save(path)
        with core.connection() as c:
            for bid in self.bids:
                c.execute('INSERT INTO books(id,title,path,pages,index_json) VALUES(?,?,?,?,?)',
                          (bid, '阅读测试', str(path), 6, json.dumps({'toc':[dict(title='第1章 向量',page=2,level=1)]})))
        self.owner = Owner()
        self.chat = ReadingChat(self.owner)
        self.chat.resize(470, 700)
        self.chat.set_context(self.bids[0], 3)
        self.chat.show()

    def tearDown(self):
        self.wait_render()
        self.chat.poll.stop()
        self.assertTrue(QThreadPool.globalInstance().waitForDone(5000))
        self.chat.close()
        self.owner.close()
        self.chat.deleteLater()
        self.owner.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait_render(self):
        deadline = time.monotonic()+15
        while self.chat.layout_queue.active and time.monotonic()<deadline:
            QTest.qWait(20)
        self.assertIsNone(self.chat.layout_queue.active)
        self.app.processEvents()

    def test_multiple_exchanges_render_bubbles_links_and_copy(self):
        for n in (3,4):
            store.remember(self.bids[0], n, '解释第'+str(n)+'页', dict(answer='定义与条件。',pages=[n]))
        self.chat.set_context(None, 1)
        self.chat.set_context(self.bids[0], 3)
        self.wait_render()
        self.assertEqual(len(self.chat.messages), 4)
        self.assertEqual([m.role for m in self.chat.messages], ['user','assistant','user','assistant'])
        self.assertIn('定义与条件', self.chat.messages[1].body.toPlainText())
        self.chat.messages[1].copy.click()
        self.assertEqual(QApplication.clipboard().text(), '定义与条件。')
        self.chat.jump(QUrl('studio-page:4'))
        self.assertEqual(self.owner.opened, [(self.bids[0],4)])
        self.owner.read_workspace.choose.assert_called_with('教材与 AI')
        self.chat.jump(QUrl('studio-page:99'))
        self.assertEqual(len(self.owner.opened), 1)
        self.chat.resize(310,560)
        self.app.processEvents()
        self.assertLessEqual(self.chat.send.mapTo(self.chat,self.chat.send.rect().bottomRight()).y(),self.chat.height())

    def test_scope_and_draft_are_book_specific(self):
        self.chat.scope.setCurrentIndex(1)
        self.chat.input.setPlainText('待发送问题')
        self.assertIn('PDF 2–6',self.chat.context.text())
        self.chat.set_context(self.bids[1], 3)
        self.assertEqual(self.chat.scope.currentData(),'page')
        self.assertEqual(self.chat.input.toPlainText(),'')
        self.chat.set_context(self.bids[0],4)
        self.assertEqual(self.chat.scope.currentData(),'chapter')
        self.assertEqual(self.chat.input.toPlainText(),'待发送问题')

    def test_pending_cancellation_retains_question_without_saving_fake_answer(self):
        self.chat.input.setPlainText('请解释')
        self.chat.ask()
        self.assertEqual(len(self.chat.messages),2)
        self.assertIsNotNone(self.chat.pending)
        self.assertFalse(self.chat.send.isEnabled())
        self.owner.abort()
        self.chat.task_state()
        self.assertIsNone(self.chat.pending)
        self.assertEqual(store.exchanges(self.bids[0]),[])
        self.assertEqual(self.chat.input.toPlainText(),'请解释')
        self.assertTrue(self.chat.send.isEnabled())

    def test_new_and_clear_buttons_invalidate_pending_history(self):
        bid = self.bids[0]
        store.remember(bid, 3, '要归档的问题', dict(answer='已有回答', pages=[3]))
        self.chat.set_context(None, 1)
        self.chat.set_context(bid, 3)
        self.chat.input.setPlainText('正在等待的问题')
        self.chat.ask()
        buttons = {button.text(): button for button in self.chat.actions.findChildren(QPushButton)}

        buttons['新对话'].click()
        self.owner.done(dict(answer='旧对话的迟到回答', pages=[3]))
        self.assertFalse(self.owner.busy)
        self.assertEqual(store.exchanges(bid), [])
        self.assertEqual(self.chat.messages, [])
        self.assertEqual(self.chat.input.toPlainText(), '')
        archived = chat_sessions.history('book', bid)[0]
        with mock.patch('reading_chat.pick_saved_chat', return_value=archived['id']):
            self.chat.saved_chats()
        self.assertEqual(len(self.chat.messages), 2)

        with mock.patch('reading_chat.confirm_clear_chat', return_value=True):
            buttons['清屏'].click()
        self.assertEqual(store.exchanges(bid), [])
        self.assertEqual(self.chat.messages, [])
        self.assertEqual(chat_sessions.history('book', bid), [])

    def test_switch_book_during_answer_does_not_show_wrong_book_history(self):
        self.chat.input.setPlainText('旧书问题')
        self.chat.ask()
        self.chat.set_context(self.bids[1],3)
        self.chat.input.setPlainText('新书草稿')
        self.owner.busy=False
        self.owner.done(dict(answer='旧书回答',pages=[3],scope='page',scope_title='当页',start_page=2,end_page=4))
        self.assertEqual(self.chat.rows,[])
        self.assertEqual(self.chat.input.toPlainText(),'新书草稿')
        self.assertEqual(store.exchanges(self.bids[0])[0]['answer'],'旧书回答')
        self.chat.set_context(self.bids[0],3)
        self.wait_render()
        self.assertEqual(self.chat.input.toPlainText(),'')
        self.assertEqual(len(self.chat.messages),2)

    def test_theme_change_repaints_existing_bubbles(self):
        store.remember(self.bids[0],3,'问题',dict(answer='解释',pages=[3]))
        self.chat.set_context(None,1)
        self.chat.set_context(self.bids[0],3)
        self.wait_render()
        self.owner.light=True
        self.chat.apply_theme()
        self.wait_render()
        self.assertTrue(all(m.light for m in self.chat.messages))
        self.assertIn('#ffffff',self.chat.messages[1].frame.styleSheet())

    def test_reading_split_defaults_sixty_forty_and_remembers_dragged_size(self):
        reader, assistant = QWidget(), QWidget()
        workspace=FocusWorkspace(self.owner,[('教材',reader),('AI',assistant)],
            [('教材',('教材',)),('教材与 AI',('教材','AI'))],'教材',
            ratios={'教材与 AI':{'教材':6,'AI':4}})
        workspace.resize(1200,700)
        workspace.show()
        workspace.choose('教材与 AI')
        self.app.processEvents()
        sizes=workspace.splitter.sizes()
        self.assertAlmostEqual(sizes[0]/sum(sizes),.6,delta=.02)
        workspace.resize(1400,800)
        self.app.processEvents()
        sizes=workspace.splitter.sizes()
        self.assertAlmostEqual(sizes[0]/sum(sizes),.6,delta=.02)
        workspace.splitter.setSizes([650,650])
        workspace.choose('教材')
        workspace.choose('教材与 AI')
        self.app.processEvents()
        sizes=workspace.splitter.sizes()
        self.assertAlmostEqual(sizes[0]/sum(sizes),.5,delta=.02)
        workspace.watch.stop()
        workspace.close()
        workspace.deleteLater()
        QCoreApplication.sendPostedEvents(workspace, QEvent.Type.DeferredDelete)
