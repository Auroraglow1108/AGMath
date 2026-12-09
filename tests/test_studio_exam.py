import sys,json,threading,time,uuid
from pathlib import Path
from unittest import TestCase,mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'source'))
from _isolated_env import temporary
import core, studio_exam as exam, studio_context as ctx

def question(kind,question='求半数。',answer='1/2',page=1):
    return dict(kind=kind,question=question,answer=answer,solution='核对推导。',page=page,
                options=['一','二','三','四'] if kind=='choice' else [],accepted=[])

class StudioExamTests(TestCase):
    def setUp(self):
        self.cancel=threading.Event();self.progress=lambda _:None
        path=core.ROOT/'test-reference.pdf'
        if not path.exists():
            with core.fitz.open() as d:
                for i in range(6):
                    p=d.new_page();p.insert_text((45,75),f'Chapter {i+1}. Continuous functions and proof conditions for a theorem.')
                d.save(path)
        self.b={'id':'studio-fixture-'+uuid.uuid4().hex,'title':'隔离教材','pages':6,'path':str(path),
          'index_json':json.dumps({'toc':[{'title':'Chapter 1','page':1,'level':1},{'title':'1.1','page':2,'level':2},{'title':'Chapter 2','page':4,'level':1}], 'texts':['This page contains enough prose to be used as the selected textbook evidence.']*6})}
    def prepare(self,rows,minutes=0,pages=None):
        counts={k:sum(q['kind']==k for q in rows) for k in exam.KINDS}
        with mock.patch.object(core,'Client') as ctor,mock.patch('exam_builder.review',return_value=[]):
            c=ctor.return_value;c.cfg={'vision':True};c.chat.side_effect=[json.dumps({'items':[q]}) for q in rows]
            ident=exam.generate(self.b,pages or [1],['范围'],counts,4,minutes,self.cancel,self.progress)
            return ident,c.chat.call_args.args[0]
    def assert_hidden(self,ident):
        v=exam.view(ident)
        self.assertNotIn('outcome',v)
        for q in v['items']:self.assertEqual(set(q),{'id','kind','question','options'})
    def test_chapter_and_noncontiguous_pages(self):
        self.assertEqual(ctx.chapters(self.b),[('Chapter 1',1,3),('1.1',2,3),('Chapter 2',4,6)])
        self.assertEqual(ctx.selected_pages(self.b,[(1,2),(5,6)]),[1,2,5,6])
        ident,request=self.prepare([question('blank',page=5)],pages=[2,5])
        text=' '.join(x['text'] for x in request[1]['content'])
        self.assertIn('第 2 页',text);self.assertIn('第 5 页',text);self.assertNotIn('第 3 页',text)
        self.assert_hidden(ident)
    def test_keys_hidden_draft_sealed_and_visible_only_after_grade(self):
        ident,_=self.prepare([question('choice','选取第三个选项。','C'),question('blank')])
        self.assert_hidden(ident);exam.begin(ident);self.assert_hidden(ident)
        self.assertTrue(exam.save(ident,'1','C'));self.assertTrue(exam.save(ident,'2','０．５'))
        with self.assertRaises(ValueError):exam.grade(ident,self.cancel,self.progress)
        exam.seal(ident);self.assert_hidden(ident);self.assertFalse(exam.save(ident,'1','A'))
        rid=exam.grade(ident,self.cancel,self.progress);v=exam.view(ident)
        self.assertEqual(v['items'][0]['answer'],'C');self.assertEqual(v['outcome']['score'],2)
        self.assertEqual(exam.grade(ident,self.cancel,self.progress),rid)
    def test_timeout_persists_and_never_accepts_late_edits(self):
        ident,_=self.prepare([question('blank')],minutes=1)
        started=time.time();exam.begin(ident,now=started)
        self.assertTrue(exam.save(ident,'1','1/2',now=started+59))
        self.assertFalse(exam.save(ident,'1','0',now=started+60))
        v=exam.view(ident);self.assertEqual(v['status'],'sealed');self.assertEqual(v['answers']['1'],'1/2');self.assert_hidden(ident)
    def test_invalid_citations_and_explicit_answer_leaks_rejected(self):
        counts=dict(choice=0,blank=1,written=0)
        with self.assertRaises(ValueError):exam.validate_paper({'items':[question('blank',page=4)]},counts,[1])
        with self.assertRaises(ValueError):exam.validate_paper({'items':[question('blank','正确答案：半数。')]},counts,[1])
        self.assertFalse(exam.exact('x²','x2'));self.assertFalse(exam.exact('1 2','12'));self.assertTrue(exam.exact(' 1 / 2 ','０．５'))
    def test_failed_ai_keeps_paper_sealed_and_photo_used_after_submit(self):
        from PIL import Image
        ident,_=self.prepare([question('written')]);exam.begin(ident)
        photo=core.ROOT/'submissions'/'test-photo.png';Image.new('RGB',(60,60),'white').save(photo)
        self.assertTrue(exam.save(ident,'1',str(photo)));exam.seal(ident)
        with mock.patch.object(core,'Client') as ctor:
            c=ctor.return_value;c.cfg={'vision':True};c.chat.side_effect=RuntimeError('mock provider unavailable')
            with self.assertRaises(RuntimeError):exam.grade(ident,self.cancel,self.progress)
            self.assertEqual(exam.view(ident)['status'],'sealed');self.assert_hidden(ident)
            c.chat.side_effect=None;c.chat.return_value=json.dumps(dict(verdict='partial',reason='缺少条件。'))
            rid=exam.grade(ident,self.cancel,self.progress)
            payload=c.chat.call_args.args[0][1]['content']
            self.assertTrue(any(p['type']=='image_url' for p in payload))
            self.assertNotIn(str(photo),str(payload))
        with core.connection() as db:r=json.loads(db.execute('SELECT result FROM reports WHERE id=?',(rid,)).fetchone()[0])
        self.assertEqual(r['score'],.5);self.assertEqual(r['items'][0]['book_page'],1)
        self.assertTrue(Path(r['items'][0]['original_crop']).is_file())
    def test_reading_context_filters_unseen_pages(self):
        with mock.patch.object(core,'Client') as ctor, mock.patch('reading_context.audit_reading',side_effect=lambda c,parts,text,pages,allowed,p:(text,pages,[])):
            c=ctor.return_value;c.cfg={'vision':True};c.chat.return_value=json.dumps(dict(answer='条件须检查。',pages=[5,3,2,3]))
            r=ctx.answer_reading(self.b,3,'Explain',[],self.cancel,self.progress)
            self.assertEqual(r['pages'],[3,2]);self.assertEqual(r['context_pages'],[2,3,4])
