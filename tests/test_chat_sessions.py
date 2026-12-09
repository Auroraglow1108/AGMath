import threading
import uuid
from unittest import TestCase, mock

from _isolated_env import temporary
import chat_sessions as sessions
import conversation
import core
import reading_store


class ChatSessionTests(TestCase):
    def test_book_clear_removes_current_but_keeps_archived_and_other_books(self):
        book, other = [uuid.uuid4().hex for _ in range(2)]
        reading_store.initialize()
        result = dict(answer='原对话回答', pages=[4], scope='chapter', scope_title='第 1 章', start_page=3, end_page=7)
        reading_store.remember(book, 4, '原来的问题', result)
        reading_store.remember(other, 6, '另一本书', dict(answer='解释', pages=[6]))
        reading_store.preference(book, 'chapter')

        sessions.change('book', book, archive=True)
        self.assertEqual(reading_store.exchanges(book), [])
        saved = sessions.history('book', book)[0]
        self.assertEqual(saved['title'], '原来的问题')
        reading_store.remember(book, 5, '新问题', dict(answer='新回答', pages=[5]))
        sessions.change('book', book)
        self.assertEqual(reading_store.exchanges(book), [])
        self.assertEqual(reading_store.exchanges(other)[0]['question'], '另一本书')
        self.assertEqual(reading_store.preference(book), 'chapter')

        sessions.change('book', book, restore=saved['id'])
        restored = reading_store.exchanges(book)[0]
        self.assertEqual({name: restored[name] for name in result}, result)
        self.assertEqual(sessions.history('book', book), [])

    def test_report_archives_memory_and_fresh_chat_has_no_previous_context(self):
        with core.connection() as db:
            book = uuid.uuid4().hex
            report = db.execute('INSERT INTO reports(book) VALUES(?)', (book,)).lastrowid
            other = db.execute('INSERT INTO reports(book) VALUES(?)', (book,)).lastrowid
        event = threading.Event()
        conversation.remember_exchange(report, '需要归档的问题', '需要归档的回答', event)
        conversation.remember_exchange(other, '相关旧作业', '相关旧作业回答', event)
        with core.connection() as db:
            mark = db.execute('SELECT min(rowid) FROM chats WHERE report=?', (report,)).fetchone()[0]
            db.execute('UPDATE memories SET last_row=? WHERE report=?', (mark, report))

        sessions.change('report', report, archive=True)
        saved = sessions.history('report', report)[0]
        fresh = conversation.context_and_memory(report, {}, '新问题', event, lambda _: None)
        self.assertEqual(len(fresh), 2)
        self.assertNotIn('需要归档', str(fresh))
        self.assertNotIn('相关旧作业', str(fresh))

        conversation.remember_exchange(report, '另一次对话', '另一次回答', event)
        sessions.change('report', report, restore=saved['id'])
        with core.connection() as db:
            rows = db.execute('SELECT rowid, text FROM chats WHERE report=? ORDER BY rowid', (report,)).fetchall()
            memory = db.execute('SELECT * FROM memories WHERE report=?', (report,)).fetchone()
        self.assertEqual([row['text'] for row in rows], ['需要归档的问题', '需要归档的回答'])
        self.assertEqual(memory['last_row'], rows[0]['rowid'])
        self.assertEqual(sessions.history('report', report)[0]['title'], '另一次对话')

        sessions.change('report', report)
        with core.connection() as db:
            self.assertIsNone(db.execute('SELECT 1 FROM memories WHERE report=?', (report,)).fetchone())
            self.assertIsNotNone(db.execute('SELECT 1 FROM reports WHERE id=?', (report,)).fetchone())
        self.assertEqual(len(sessions.history('report', report)), 1)

    def test_late_summary_cannot_recreate_cleared_report_memory(self):
        with core.connection() as db:
            report = db.execute('INSERT INTO reports(book) VALUES(?)', (uuid.uuid4().hex,)).lastrowid
            db.executemany('INSERT INTO chats VALUES(?,?,?)', ((report, 'user', str(n)) for n in range(13)))
        event = threading.Event()

        def response(_):
            event.set()
            sessions.change('report', report)
            return '迟到的摘要'

        with mock.patch.object(conversation, 'Client') as client:
            client.return_value.chat.side_effect = response
            with self.assertRaises(InterruptedError):
                conversation.context_and_memory(report, {}, '新问题', event, lambda _: None)
        with core.connection() as db:
            self.assertIsNone(db.execute('SELECT 1 FROM chats WHERE report=?', (report,)).fetchone())
            self.assertIsNone(db.execute('SELECT 1 FROM memories WHERE report=?', (report,)).fetchone())
