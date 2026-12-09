import json,time,uuid
from unittest import TestCase,mock
from _isolated_env import temporary
import core,studio_exam as exam,exam_builder as builder
from question_novelty import History,describe,comparison

def item(stem):
    return dict(id='1',kind='blank',question=stem,options=[],answer='1',accepted=[],solution='独立计算。',page=5)
SUM=r'计算 \(1+1\) 的值。'
ROOT=r'方程 \(x^2=9\) 的正根为____。'
INTEGRAL=r'求定积分 \(\int_0^1 x^2\,dx\)。'
LIMIT=r'设数列 \(a_n=\dfrac{2n+1}{n+3}\)，求 \(\lim_{n\to\infty}a_n\)。'
VARIANT=r'已知数列 \(b_n=\frac{5n+8}{n+9}\)，计算 \(\lim_{n\to\infty} b_n\) 的值。'

def old_paper(book,questions):
    with exam.db() as c:
        c.execute('INSERT INTO studio_attempts(id,book,title,config,paper,status,started) VALUES(?,?,?,?,?,?,?)',
                  (uuid.uuid4().hex,book,'历史试卷','{}',json.dumps(questions,ensure_ascii=False),'ready',time.time()))

class NoveltyTests(TestCase):
    def setUp(self):
        self.book=dict(id='novelty-'+uuid.uuid4().hex,title='数学',pages=10,index_json=json.dumps(dict(texts=['']*10,toc=[])))
    def test_latex_number_and_variable_variants_match(self):
        self.assertTrue(comparison(describe(item(LIMIT)),describe(item(VARIANT)))[0])
        self.assertTrue(comparison(describe(item(r'求 \(a_{n}^2\)。')),describe(item(r'计算 \(b_n^{2}\) 的值。')))[0])
    def test_different_functions_and_goals_are_not_hard_rejected(self):
        a=item(r'求 \(\lim_{x\to0}\frac{\sin x}{x}\)。')
        b=item(r'求 \(\lim_{x\to0}\frac{1-\cos x}{x^2}\)。')
        self.assertFalse(comparison(describe(a),describe(b))[0])
        self.assertFalse(comparison(describe(item(r'证明 \(x^2\ge0\)。')),describe(item(r'求 \(x^2\) 的值。')))[0])
    def test_real_and_complex_domains_are_not_treated_as_variable_renaming(self):
        a=item(r'求方程 \(x^2+1=0,\ x\in\mathbb{R}\) 的解。')
        b=item(r'求方程 \(x^2+1=0,\ x\in\mathbb{C}\) 的解。')
        self.assertFalse(comparison(describe(a),describe(b))[0])
    def test_generic_choice_options_are_part_of_the_question(self):
        a=dict(question='下列命题中正确的是？',options=[r'\(x^2\ge0\)',r'\(\sin x=0\)',r'\(x=0\)',r'\(x<0\)'])
        b=dict(a,options=list(reversed(a['options'])))
        self.assertTrue(comparison(describe(a),describe(b))[0])
        other=dict(a,options=[r'\(\ln x>0\)',r'\(e^x=0\)',r'\(\cos x>2\)',r'\(\sqrt{x}=-1\)'])
        self.assertFalse(comparison(describe(a),describe(other))[0])
    def test_existing_papers_are_backfilled_and_history_survives_a_new_instance(self):
        old_paper(self.book['id'],[item(LIMIT)])
        first=History(self.book['id']);self.assertTrue(first.analyse(item(VARIANT))['duplicate'])
        second=History(self.book['id']);self.assertTrue(second.analyse(item(LIMIT))['duplicate'])
        self.assertIn(LIMIT,second.prompt_avoid([5]))
        self.assertFalse(History('other-'+uuid.uuid4().hex).analyse(item(LIMIT))['duplicate'])
    def test_historical_duplicate_is_replaced_before_spending_review_calls(self):
        old_paper(self.book['id'],[item(SUM)])
        c=mock.Mock();c.chat.side_effect=[json.dumps({'items':[item(SUM)]}),json.dumps({'items':[item(INTEGRAL)]})]
        with mock.patch.object(builder,'page_parts',return_value=[]),mock.patch.object(builder,'review',return_value=[]) as review:
            rows,_=builder.build(self.book,[5],dict(choice=0,blank=1,written=0),4,c,lambda _:None,exam.validate_paper)
        self.assertEqual(rows[0]['question'],INTEGRAL);self.assertEqual(review.call_count,1)
    def test_same_paper_number_variant_is_replaced(self):
        c=mock.Mock();c.chat.side_effect=[json.dumps({'items':[item(LIMIT)]}),json.dumps({'items':[item(VARIANT)]}),json.dumps({'items':[item(ROOT)]})]
        with mock.patch.object(builder,'page_parts',return_value=[]),mock.patch.object(builder,'review',return_value=[]) as review:
            rows,_=builder.build(self.book,[5],dict(choice=0,blank=2,written=0),4,c,lambda _:None,exam.validate_paper)
        self.assertEqual([q['question'] for q in rows],[LIMIT,ROOT]);self.assertEqual(review.call_count,2)
    def test_resuming_draft_replaces_items_that_appeared_in_another_paper(self):
        counts=dict(choice=0,blank=2,written=0);c=mock.Mock()
        c.chat.side_effect=[json.dumps({'items':[item(SUM)]}),TimeoutError('service interrupted')]
        with mock.patch.object(builder,'page_parts',return_value=[]),mock.patch.object(builder,'review',return_value=[]):
            with self.assertRaises(TimeoutError):builder.build(self.book,[5],counts,4,c,lambda _:None,exam.validate_paper)
        old_paper(self.book['id'],[item(SUM)])
        c.chat.side_effect=[json.dumps({'items':[item(INTEGRAL)]}),json.dumps({'items':[item(ROOT)]})]
        with mock.patch.object(builder,'page_parts',return_value=[]),mock.patch.object(builder,'review',return_value=[]):
            rows,_=builder.build(self.book,[5],counts,4,c,lambda _:None,exam.validate_paper)
        self.assertEqual([q['question'] for q in rows],[INTEGRAL,ROOT])
    def test_cross_review_handles_semantic_duplicates(self):
        q=dict(kind='blank',question=ROOT,answer='3',solution='正根为3。',
               _novelty_candidates=[dict(id='old',question=r'求解 \(x^2=9,\ x>0\)。')])
        c=mock.Mock();c.chat.side_effect=[json.dumps(dict(valid=True,issues=[],answer='3',solution='正根为3。',option_truth=[])),
                                        json.dumps(dict(valid=True,issues=[],duplicate=True))]
        self.assertTrue(builder.review(q,c))
        sent=json.loads(c.chat.call_args_list[1].args[0][1]['content'])
        self.assertTrue(sent['similar_questions'])
