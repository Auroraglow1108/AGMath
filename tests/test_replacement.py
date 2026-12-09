import json,threading,uuid
from unittest import TestCase,mock
from _isolated_env import temporary
import core,studio_exam as exam,exam_builder as builder
from exam_requirements import draft_key


def book():
    return dict(id='replace-'+uuid.uuid4().hex,title='替题测试',pages=30,
                index_json=json.dumps({'texts':['A sufficiently detailed mathematical discussion of limits and conditions. '*2]*30,'toc':[]}))


def reply(messages,*args):
    spec=json.loads(messages[1]['content'][0]['text'])
    page=int(messages[1]['content'][1]['text'])
    return json.dumps({'items':[dict(kind='blank',question=('求 1+1 的值。' if spec['question_number']==1 else '方程 x^2=9 的正根是____。'),
                                    answer='2',solution='相加得到2。',page=page)]})


def parts(b,p,*args):return [{'type':'text','text':str(p[0])}]


class ReplacementTests(TestCase):
    def test_rejected_questions_are_repaired_then_replaced_and_rechecked(self):
        b=book();client=mock.Mock();client.chat.side_effect=reply;progress=[]
        with mock.patch.object(builder,'page_parts',side_effect=parts),mock.patch.object(builder,'review',side_effect=[['多个正确选项']]*4+[[]]) as review:
            rows,_=builder.build(b,list(range(5,25)),dict(choice=0,blank=1,written=0),7,client,progress.append,exam.validate_paper)
        self.assertEqual(len(rows),1);self.assertEqual(client.chat.call_count,5)
        specs=[json.loads(call.args[0][1]['content'][0]['text']) for call in client.chat.call_args_list]
        self.assertEqual(len({s['generation_nonce'] for s in specs}),5)
        self.assertEqual([s['operation'] for s in specs],['generate','repair','repair','generate','repair'])
        self.assertTrue(all(s['difficulty']==7 and s['kind']=='blank' for s in specs))
        self.assertEqual(specs[1]['draft_to_repair']['question'],'求 1+1 的值。')
        self.assertIn('多个正确选项',specs[1]['revision_feedback'])
        self.assertEqual(specs[0]['range'],specs[1]['range'])
        self.assertEqual(review.call_count,5)
        self.assertTrue(any('自动修正' in p for p in progress))
        self.assertTrue(any('替换不合格试题' in p for p in progress))
        self.assertEqual(rows[0]['generation_attempts'],5)

    def test_quality_failures_continue_past_multiple_old_budgets_without_manual_resume(self):
        b=book();client=mock.Mock();client.chat.side_effect=reply;progress=[]
        with mock.patch.object(builder,'page_parts',side_effect=parts),mock.patch.object(builder,'review',side_effect=[['条件不足']]*30+[[]]):
            rows,_=builder.build(b,[5],dict(choice=0,blank=1,written=0),5,client,progress.append,exam.validate_paper)
        self.assertEqual(client.chat.call_count,31)
        self.assertEqual(rows[0]['generation_attempts'],31)
        self.assertTrue(any('已检查 12 次' in p for p in progress))
        self.assertTrue(any('已检查 24 次' in p for p in progress))
        self.assertFalse(any('继续生成' in p for p in progress))

    def test_stop_preserves_passed_items_and_resume_does_not_regenerate_them(self):
        b=book();client=mock.Mock();client.chat.side_effect=reply;client.cancel=threading.Event()
        def check():
            if client.cancel.is_set():raise InterruptedError('用户停止')
        client.check.side_effect=check
        def progress(text):
            if '已检查 12 次' in text:client.cancel.set()
        counts=dict(choice=0,blank=2,written=0)
        with mock.patch.object(builder,'page_parts',side_effect=parts),mock.patch.object(builder,'review',side_effect=[[]]+[['条件不足']]*12):
            with self.assertRaises(InterruptedError):builder.build(b,list(range(5,25)),counts,5,client,progress,exam.validate_paper)
        cache=core.ROOT/'data/exam-drafts'/(draft_key(b,list(range(5,25)),counts,5)+'.json')
        saved=json.loads(cache.read_text('utf8'))
        self.assertEqual(len(saved['items']),1)
        self.assertEqual(saved['items'][0]['id'],'1')
        client.reset_mock();client.cancel.clear();client.chat.side_effect=reply
        with mock.patch.object(builder,'page_parts',side_effect=parts),mock.patch.object(builder,'review',return_value=[]):
            rows,_=builder.build(b,list(range(5,25)),counts,5,client,lambda _:None,exam.validate_paper)
        self.assertEqual(len(rows),2);self.assertEqual(client.chat.call_count,1)
        self.assertEqual(json.loads(client.chat.call_args.args[0][1]['content'][0]['text'])['question_number'],2)

    def test_retry_wait_is_immediately_cancellable(self):
        client=mock.Mock();client.cancel=threading.Event()
        def check():
            if client.cancel.is_set():raise InterruptedError('stopped')
        client.check.side_effect=check
        with self.assertRaises(InterruptedError):
            builder.retry_wait(client,12,lambda _:client.cancel.set(),1,1)

    def test_real_service_failure_is_not_consumed_as_mathematical_replacement(self):
        client=mock.Mock();client.chat.side_effect=ValueError('HTTP 401：密钥无效')
        with mock.patch.object(builder,'page_parts',return_value=[]):
            with self.assertRaisesRegex(ValueError,'HTTP 401'):
                builder.build(book(),[5],dict(choice=0,blank=1,written=0),4,client,lambda _:None,exam.validate_paper)
        self.assertEqual(client.chat.call_count,1)

    def test_malformed_outputs_are_automatically_replaced_until_valid(self):
        client=mock.Mock();client.chat.side_effect=['not JSON']*14+[json.dumps({'items':[dict(kind='blank',question='求1+1。',answer='2',solution='相加为2。',page=5)]})]
        with mock.patch.object(builder,'page_parts',side_effect=parts),mock.patch.object(builder,'review',return_value=[]):
            rows,_=builder.build(book(),[5],dict(choice=0,blank=1,written=0),4,client,lambda _:None,exam.validate_paper)
        self.assertEqual(client.chat.call_count,15);self.assertEqual(len(rows),1)

    def test_repair_format_invalid_options_then_recheck_complete_candidate(self):
        b=book();client=mock.Mock()
        bad=dict(kind='choice',question='求 1+1。',options=['2','2','3','4'],answer='A',solution='相加得到2。',page=5)
        fixed=dict(bad,options=['2','1','3','4'])
        client.chat.side_effect=[json.dumps({'items':[bad]}),json.dumps({'items':[fixed]})]
        with mock.patch.object(builder,'page_parts',side_effect=parts),mock.patch.object(builder,'review',return_value=[]) as review:
            rows,_=builder.build(b,[5],dict(choice=1,blank=0,written=0),4,client,lambda _:None,exam.validate_paper)
        self.assertEqual(review.call_count,1)
        spec=json.loads(client.chat.call_args.args[0][1]['content'][0]['text'])
        self.assertEqual(spec['operation'],'repair');self.assertEqual(spec['draft_to_repair']['options'],bad['options'])
        self.assertEqual(rows[0]['options'],fixed['options'])

    def test_ui_single_generate_action_completes_after_repeated_rejections(self):
        from PySide6.QtWidgets import QApplication,QWidget,QLabel,QMessageBox
        from studio_ui import ExamPage
        app=QApplication.instance() or QApplication([])
        owner=QWidget();owner.note=mock.Mock();owner.run_task=mock.Mock();owner.status=QLabel()
        page=ExamPage(owner)
        for k,value in page.counts.items():value.setValue(int(k=='blank'))
        client=mock.Mock();client.chat.side_effect=reply
        with mock.patch.object(page,'range',return_value=(book(),[5],['范围'])),mock.patch.object(core,'Client',return_value=client),mock.patch.object(builder,'page_parts',side_effect=parts),mock.patch.object(builder,'review',side_effect=[['条件不足']]*15+[[]]),mock.patch.object(QMessageBox,'question') as popup:
            page.generate();work,done=owner.run_task.call_args.args
            value=work(lambda _:None,threading.Event());done(value)
            popup.assert_not_called();owner.note.assert_not_called()
            self.assertEqual(page.generate_button.text(),'生成试卷')
            self.assertEqual(owner.status.text(),'试卷已生成')
            self.assertEqual(client.chat.call_count,16)
            self.assertEqual(len(exam.view(value)['items']),1)
            self.assertNotIn('answer',exam.view(value)['items'][0])
        page.close();owner.close()
