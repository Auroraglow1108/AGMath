import json
import threading
import uuid
from unittest import TestCase, mock

from _isolated_env import temporary
import core
import reading_context as ctx
import reading_store as store


class ReadingContextTests(TestCase):
    def setUp(self):
        path = core.ROOT / 'reading-reference.pdf'
        if not path.exists():
            with core.fitz.open() as doc:
                for n in range(18):
                    p = doc.new_page()
                    p.insert_text((40, 60), 'Page '+str(n+1)+'. Vector space, linear dependence, rank and independence. ' * 3)
                doc.save(path)
        self.book = {'id': 'reading-'+uuid.uuid4().hex, 'title': '阅读测试教材', 'path': str(path), 'pages': 18,
                     'index_json': json.dumps({'toc': [{'title': '目录', 'page': 1, 'level': 1},
                         {'title': '第1章 向量', 'page': 2, 'level': 1},
                         {'title': '1.1 向量组', 'page': 3, 'level': 2},
                         {'title': '1.2 线性相关', 'page': 5, 'level': 2},
                         {'title': '第2章 矩阵', 'page': 10, 'level': 1},
                         {'title': '附录', 'page': 17, 'level': 1}], 'texts': []})}
        self.client = mock.Mock()
        self.client.cfg = {'vision': True, 'model': 'fixture'}
        self.client.chat.return_value = json.dumps({'answer': '先看向量间的关系，再说明秩与极大无关组的联系。', 'pages': [2, 9, 10, 999, True, 2]})

    def answer(self, mode='page', page=5, history=None):
        with mock.patch.object(core, 'Client', return_value=self.client), mock.patch.object(core, 'png_page', return_value=b'png'), \
                mock.patch.object(ctx, 'audit_reading', side_effect=lambda c,parts,text,pages,allowed,progress:(text,pages,[])):
            return ctx.answer_reading(self.book, page, '本章介绍什么？', history or [], threading.Event(), lambda _: None, mode)

    def payload(self):
        messages = self.client.chat.call_args.args[0]
        return messages, json.loads(messages[1]['content'][0]['text'])

    def test_chapter_uses_parent_not_deepest_subsection_and_excludes_next_chapter(self):
        self.assertEqual(ctx.chapter_at(self.book, 5), dict(title='第1章 向量', start=2, end=9))
        self.assertEqual(ctx.chapter_at(self.book, 16), dict(title='第2章 矩阵', start=10, end=16))
        self.assertIsNone(ctx.chapter_at(self.book, 1))
        self.assertIsNone(ctx.chapter_at(self.book, 17))

    def test_page_mode_only_current_neighbors_and_filters_citations(self):
        self.client.chat.return_value = json.dumps({'answer': '解释这一页。', 'pages': [2, 4, 5, 6, 7]})
        result = self.answer()
        messages, payload = self.payload()
        self.assertEqual(result['context_pages'], [4, 5, 6])
        self.assertEqual(result['pages'], [4, 5, 6])
        self.assertEqual([x['page'] for x in payload['page_evidence']], [4, 5, 6])
        self.assertEqual(len([p for p in messages[1]['content'] if p['type'] == 'image_url']), 3)

    def test_chapter_contains_every_page_and_scoped_history(self):
        result = self.answer('chapter', history=[dict(question='什么是极大无关组？', answer='上一次回答', page=4, scope='page')])
        messages, payload = self.payload()
        self.assertEqual(result['context_pages'], list(range(2, 10)))
        self.assertEqual(result['pages'], [2, 9])
        self.assertEqual(payload['reference_title'], '第1章 向量')
        self.assertEqual([x['page'] for x in payload['page_evidence']], list(range(2, 10)))
        self.assertIn('上一次回答', str(payload['recent']))
        self.assertIn('关键变形解释为什么成立', messages[0]['content'])

    def test_text_only_model_uses_text_without_images(self):
        self.client.cfg['vision'] = False
        result = self.answer('chapter')
        self.assertEqual(result['original_pages'], [])
        self.assertFalse(any(p['type'] == 'image_url' for p in self.client.chat.call_args.args[0][1]['content']))

    def test_unknown_chapter_fails_before_api(self):
        with self.assertRaisesRegex(ValueError, '章节'):
            self.answer('chapter', page=1)
        self.client.chat.assert_not_called()

    def test_cancelled_call_does_not_return_or_cache_answer(self):
        self.client.check.side_effect = InterruptedError('cancelled')
        with self.assertRaises(InterruptedError):
            self.answer('chapter')
        self.client.chat.assert_not_called()

    def test_scanned_chapter_batches_all_pages_and_reuses_notes_for_followup(self):
        rows = [dict(page=p, text='', source='OCR文字') for p in range(2, 10)]
        def reply(messages, *_):
            if '逐页整理' in messages[0]['content']:
                content = messages[1]['content']
                given = [json.loads(x['text']) for x in content if x['type']=='text' and x['text'].startswith('{')]
                return json.dumps({'notes': [dict(page=r['page'], text='定义、条件与推导，来自第'+str(r['page'])+'页。') for r in given]})
            return json.dumps({'answer': '根据全章内容解释。', 'pages': [2, 9]})
        self.client.chat.side_effect = reply
        with mock.patch.object(ctx, '_page_texts', return_value=rows):
            result = self.answer('chapter')
            first = self.client.chat.call_count
            self.answer('chapter')
        self.assertEqual(result['context_pages'], list(range(2, 10)))
        self.assertEqual(first, 3)  # Two chunks and one synthesis, including the chapter tail.
        self.assertEqual(self.client.chat.call_count, first+1)

    def test_partial_chunk_is_not_cached_as_complete(self):
        rows = [dict(page=2, text=''), dict(page=3, text='')]
        self.client.chat.return_value = json.dumps({'notes': [dict(page=2, text='只整理了一页')]})
        with mock.patch.object(core, 'png_page', return_value=b'png'):
            with self.assertRaisesRegex(ValueError, '完整'):
                ctx._digest(self.book, rows, self.client, lambda _: None)

    def test_empty_model_response_reports_clear_problem(self):
        self.client.chat.return_value = json.dumps({'answer': '', 'pages': []})
        with self.assertRaisesRegex(ValueError, '讲解正文'):
            self.answer()

    def test_review_replaces_invalid_row_column_example(self):
        self.client.chat.return_value = json.dumps(dict(valid=False,issues=['行列矩阵维度不相容'],
            corrected_answer='将两个向量都写成列向量，再按分量相加。',pages=[5,6,1000]))
        answer,pages,issues=ctx.audit_reading(self.client,[], '错误示例', [5], {5,6},lambda _:None)
        self.assertIn('列向量',answer)
        self.assertEqual(pages,[5,6])
        self.assertEqual(len(issues),1)

    def test_failed_review_does_not_publish_unchecked_answer(self):
        self.client.chat.return_value = '{}'
        with self.assertRaisesRegex(ValueError,'复核'):
            ctx.audit_reading(self.client,[], '草稿',[5],{5},lambda _:None)

    def test_long_conversation_keeps_recent_context_without_unbounded_requests(self):
        rows=[dict(question=str(n)+'问题'*1000,answer='旧回答'*13000+'最后例子',page=5) for n in range(12)]
        recent=ctx.recent_history(rows)
        self.assertEqual(len(recent),8)
        self.assertTrue(recent[-1]['answer'].endswith('最后例子'))
        self.assertLess(sum(len(r['answer'])+len(r['question']) for r in recent),31000)


class ReadingStoreTests(TestCase):
    def setUp(self):
        store.initialize()
        self.book = 'history-'+uuid.uuid4().hex

    def test_legacy_exchange_preserved_and_new_scope_remembered(self):
        with core.connection() as c:
            c.execute('INSERT INTO studio_read_chat(book,page,question,answer,pages) VALUES(?,?,?,?,?)',
                      (self.book, 5, '原问题', '原回答', '[5]'))
        result = dict(answer='全章回答', pages=[2, 9], scope='chapter', scope_title='第1章', start_page=2, end_page=9)
        store.remember(self.book, 5, '本章问题', result)
        rows = store.exchanges(self.book)
        self.assertEqual([r['question'] for r in rows], ['原问题', '本章问题'])
        self.assertEqual(rows[0]['scope'], 'page')
        self.assertEqual(rows[1]['scope'], 'chapter')
        self.assertEqual(rows[1]['pages'], [2, 9])

    def test_history_isolated_by_book_and_older_rows_can_be_retrieved(self):
        for n in range(25):
            store.remember(self.book, 5, str(n), dict(answer=str(n), pages=[5]))
        recent = store.exchanges(self.book)
        older = store.exchanges(self.book, before=recent[0]['id'])
        self.assertEqual(len(recent), 20)
        self.assertEqual(len(older), 5)
        self.assertEqual(store.exchanges('another-'+self.book), [])

    def test_preference_per_book(self):
        store.preference(self.book, 'chapter')
        self.assertEqual(store.preference(self.book), 'chapter')
        self.assertEqual(store.preference('another-'+self.book), 'page')
