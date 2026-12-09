import json
import threading
from unittest import TestCase, mock
from _isolated_env import temporary
import core
import studio_exam as exam
import exam_builder as builder
import exam_requirements as directions

def book():
    return {'id':'requirements-fixture','title':'数学分析','pages':12,
            'index_json':json.dumps({'texts':['Continuous functions and the conditions of a theorem. '*3]*12,
                'toc':[{'title':'极限与连续','page':1,'level':1},
                       {'title':'导数与微分','page':5,'level':1},
                       {'title':'积分与应用','page':9,'level':1}]})}

def item(n=1, page=5):
    return dict(kind='blank',question=(r'求函数 \(f(x)=x\) 的导数。' if n==1 else r'求定积分 \(\int_0^2 x\,dx\)。'),answer=str(n),
                solution='由导数定义得到。',page=page)

class RequirementsTests(TestCase):
    def test_scanned_book_can_use_provided_section_start_pages(self):
        b=book();b['index_json']=json.dumps({'texts':['']*12,'toc':json.loads(b['index_json'])['toc']})
        c=mock.Mock();c.chat.return_value=json.dumps(dict(focus=True,section_ids=['1'],page_numbers=[5]))
        self.assertEqual(directions.focus_pages(b,list(range(1,13)),'侧重导数',c,lambda _:None),[5,6,7,8])

    def test_topic_selection_respects_noncontiguous_scope(self):
        c=mock.Mock()
        c.chat.return_value=json.dumps(dict(focus=True,section_ids=['1'],page_numbers=[]))
        pages=[2,3,5,6,9]
        self.assertEqual(directions.focus_pages(book(),pages,'侧重导数',c,lambda _:None),[5,6])
        spec=json.loads(c.chat.call_args.args[0][1]['content'])
        self.assertEqual(spec['requirements'],'侧重导数')
        self.assertEqual(spec['selected_page_count'],5)

    def test_style_keeps_scope_and_short_scope_reads_actual_pages(self):
        c=mock.Mock();c.chat.return_value=json.dumps(dict(focus=False,section_ids=[],page_numbers=[]))
        pages=list(range(1,13))
        self.assertEqual(directions.focus_pages(book(),pages,'题干简短，多联系实际',c,lambda _:None),pages)
        c.reset_mock()
        self.assertEqual(directions.focus_pages(book(),[5,6],'侧重导数',c,lambda _:None),[5,6])
        c.chat.assert_not_called()

    def test_no_match_and_unprovided_page_do_not_silently_change_scope(self):
        c=mock.Mock()
        c.chat.return_value=json.dumps(dict(focus=True,section_ids=[],page_numbers=[]))
        with self.assertRaisesRegex(ValueError,'未找到'):
            directions.focus_pages(book(),list(range(1,13)),'侧重概率分布',c,lambda _:None)
        c.chat.return_value=json.dumps(dict(focus=True,section_ids=[],page_numbers=[99]))
        with self.assertRaisesRegex(ValueError,'无效的教材位置'):
            directions.focus_pages(book(),list(range(1,13)),'侧重导数',c,lambda _:None)

    def test_requirement_is_saved_with_paper_and_keys_stay_hidden(self):
        q=exam.validate_paper({'items':[item()]},dict(choice=0,blank=1,written=0),[5])
        with mock.patch.object(core,'Client'),mock.patch.object(builder,'build',return_value=(q,[5])) as build,mock.patch.object(builder,'complete') as complete:
            ident=exam.generate(book(),[5],['导数'],dict(choice=0,blank=1,written=0),4,0,threading.Event(),lambda _:None,'  侧重导数定义  ')
        self.assertEqual(build.call_args.args[-1],'侧重导数定义')
        self.assertEqual(complete.call_args.args[-1],'侧重导数定义')
        state=exam.view(ident)
        self.assertEqual(state['config']['requirements'],'侧重导数定义')
        self.assertNotIn('answer',state['items'][0])
        exam.generation_requirements('侧重导数定义')
        self.assertEqual(exam.generation_requirements(),'侧重导数定义')
        exam.generation_requirements('')
        self.assertEqual(exam.generation_requirements(),'')
        with mock.patch.object(core,'Client') as ctor:
            with self.assertRaisesRegex(ValueError,'最多'):
                exam.generate(book(),[5],[],dict(choice=0,blank=1,written=0),4,0,None,lambda _:None,'a'*2001)
            ctor.assert_not_called()

    def test_changed_directions_never_reuse_previous_draft(self):
        b=book();b['id']='requirements-cache'
        counts=dict(choice=0,blank=2,written=0)
        c=mock.Mock();numbers=[]
        def response(messages,*args):
            spec=json.loads(messages[1]['content'][0]['text'])
            n=spec['question_number'];numbers.append((spec['user_requirements'],n))
            if n==2 and len(numbers)<4:
                raise TimeoutError('interrupted')
            if spec['user_requirements']=='侧重积分':
                raise TimeoutError('interrupted different request')
            return json.dumps({'items':[item(n,int(messages[1]['content'][1]['text']))]})
        c.chat.side_effect=response
        parts=lambda b,p,*args:[{'type':'text','text':str(p[0])}]
        pages=list(range(5,9))
        with mock.patch.object(builder,'page_parts',side_effect=parts),mock.patch.object(builder,'review',return_value=[]) as review:
            with self.assertRaises(TimeoutError):
                builder.build(b,pages,counts,4,c,lambda _:None,exam.validate_paper,'侧重导数')
            with self.assertRaises(TimeoutError):
                builder.build(b,pages,counts,4,c,lambda _:None,exam.validate_paper,'侧重积分')
            rows,_=builder.build(b,pages,counts,4,c,lambda _:None,exam.validate_paper,'侧重导数')
            self.assertEqual(len(rows),2)
            self.assertEqual(numbers,[('侧重导数',1),('侧重导数',2),('侧重积分',1),('侧重导数',2)])
            self.assertTrue(all(call.args[-1]=='侧重导数' for call in review.call_args_list))
            from exam_prompts import BASE_PROMPT
            for call in c.chat.call_args_list:
                self.assertIn(BASE_PROMPT,call.args[0][0]['content'])
        builder.complete(b,pages,counts,4,'侧重导数')
        folder=core.ROOT/'data/exam-drafts'
        a=json.loads((folder/(directions.draft_key(b,pages,counts,4,'侧重导数')+'.json')).read_text('utf8'))
        other=json.loads((folder/(directions.draft_key(b,pages,counts,4,'侧重积分')+'.json')).read_text('utf8'))
        self.assertTrue(a['complete']);self.assertFalse(other['complete'])

    def test_reviewer_checks_instructions_and_question_together(self):
        c=mock.Mock();c.chat.return_value=json.dumps(dict(valid=False,issues=['题目偏离导数知识点'],option_truth=[]))
        self.assertTrue(builder.review(item(),c,'侧重导数'))
        payload=json.loads(c.chat.call_args.args[0][1]['content'])
        self.assertEqual(payload['user_requirements'],'侧重导数')
        self.assertNotIn('answer',payload['question'])
        self.assertNotIn('solution',payload['question'])
        from exam_prompts import BASE_PROMPT
        self.assertIn(BASE_PROMPT,c.chat.call_args.args[0][0]['content'])

    def test_ui_passes_entered_directions_into_generation(self):
        from PySide6.QtWidgets import QApplication,QWidget,QMessageBox
        from studio_ui import ExamPage
        app=QApplication.instance() or QApplication([])
        owner=QWidget();owner.note=mock.Mock();owner.run_task=mock.Mock()
        page=ExamPage(owner)
        page.requirements.setPlainText('侧重导数，少出机械计算题')
        for kind,spin in page.counts.items():spin.setValue(int(kind=='blank'))
        with mock.patch.object(page,'range',return_value=(book(),[5],['导数'])),mock.patch.object(QMessageBox,'question',return_value=QMessageBox.Yes),mock.patch.object(exam,'generate',return_value='fake') as generate:
            page.generate()
            task=owner.run_task.call_args.args[0];task(lambda _:None,threading.Event())
            self.assertEqual(generate.call_args.args[-1],'侧重导数，少出机械计算题')
        page.close();owner.close()
