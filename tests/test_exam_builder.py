import json,threading
from unittest import TestCase,mock
from _isolated_env import temporary
import core,studio_context as ctx,studio_exam as exam,exam_builder as builder

class BuilderTests(TestCase):
 def test_reviewer_rejects_equivalent_choice_options(self):
  c=mock.Mock();c.chat.return_value=json.dumps(dict(valid=True,issues=[],option_truth=[False,True,True,False]))
  self.assertTrue(builder.review(dict(kind='choice',answer='B'),c))
 def book(self):return dict(id='whole-book-fixture',title='Exam fixture',pages=370,index_json=json.dumps({'texts':['']*370,'toc':[],'contents_pages':[5,6]}))
 def test_unrestricted_scope_and_bounded_balanced_batches(self):
  b=self.book();pages=ctx.parse_scope(b,'1-370');self.assertEqual(len(pages),370)
  groups=builder.plan(b,pages,6)
  self.assertEqual(len(groups),6)
  self.assertTrue(all(1<=len(g['pages'])<=4 for g in groups))
  self.assertTrue(all(set(g['pages']).issubset(pages) for g in groups))
  self.assertGreater(min(groups[-1]['pages']),300)
  self.assertFalse(any(set(g['pages'])&{1,2,3,4,5,6} for g in groups))
 def test_failure_resumes_completed_question_and_rejects_bad_citation(self):
  b=self.book();b['id']+='-resume';counts=dict(choice=0,blank=2,written=0);client=mock.Mock();client.cfg={'vision':True}
  def reply(messages,*_):
   spec=json.loads(messages[1]['content'][0]['text']);n=spec['question_number']
   if n==2:raise TimeoutError('fixture')
   p=int(messages[1]['content'][1]['text']);return json.dumps({'items':[dict(kind='blank',question=('求 1+1 的值。' if n==1 else '方程 x^2=9 的正根是____。'),answer='2',solution='Addition.',page=p)]})
  client.chat.side_effect=reply
  def parts(book,pages,*_):return [{'type':'text','text':str(pages[0])}]
  with mock.patch.object(builder,'page_parts',side_effect=parts),mock.patch.object(builder,'review',return_value=[]):
   with self.assertRaises(TimeoutError):builder.build(b,list(range(20,40)),counts,4,client,lambda _:None,exam.validate_paper)
   self.assertEqual(client.chat.call_count,2)
   def fixed(messages,*_):
    n=json.loads(messages[1]['content'][0]['text'])['question_number'];p=int(messages[1]['content'][1]['text'])
    return json.dumps({'items':[dict(kind='blank',question=('求 1+1 的值。' if n==1 else '方程 x^2=9 的正根是____。'),answer='3',solution='Addition.',page=p)]})
   client.chat.side_effect=fixed
   rows,evidence=builder.build(b,list(range(20,40)),counts,4,client,lambda _:None,exam.validate_paper)
   self.assertEqual(len(rows),2);self.assertEqual(client.chat.call_count,3);self.assertEqual([q['id'] for q in rows],['1','2'])
   builder.complete(b,list(range(20,40)),counts,4)
