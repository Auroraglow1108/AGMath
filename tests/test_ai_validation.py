import json,threading,time
from unittest import TestCase,mock
from _isolated_env import temporary
import core,studio_exam as exam,exam_builder as builder
import algebra_guard as algebra
from exam_validation import invalidate_question,label

BAD = r'对分子因式分解得 \(a_n^2+a_n-2a^2=(a_n-a)(a_n+2a)\)，故极限为 \(3a\)。'
GOOD = r'对分子因式分解得 \(a_n^2+a\,a_n-2a^2=(a_n-a)(a_n+2a)\)。'

class AlgebraTests(TestCase):
    def test_actual_reported_factorization_is_rejected_exactly(self):
        result=algebra.compare(r'a_n^2+a_n-2a^2',r'(a_n-a)(a_n+2a)')
        self.assertFalse(result['equal'])
        a=algebra.parse(result['left']);b=algebra.parse(result['right'])
        self.assertEqual(algebra.evaluate(a,{'a':2,'a_{n}':3}),4)
        self.assertEqual(algebra.evaluate(b,{'a':2,'a_{n}':3}),7)
        self.assertTrue(algebra.issues(BAD))
        self.assertFalse(algebra.issues(GOOD))
    def test_fraction_power_and_subscript_normalization(self):
        for left,right in [(r'(x+y)^2',r'x^2+2xy+y^2'),
                           (r'\frac{x^2-1}{x-1}',r'x+1'),
                           (r'a_{n}a_n',r'a_n^2'),
                           (r'\left(x-\frac{1}{2}\right)^2',r'x^2-x+\frac{1}{4}'),
                           ('-x^2','-(x*x)')]:
            self.assertTrue(algebra.compare(left,right)['equal'],(left,right))
        self.assertFalse(algebra.compare('(x+y)^2','x^2+y^2')['equal'])
    def test_never_evaluates_code_or_unbounded_exponents(self):
        for text in ("__import__('os').system('calc')",r'\sin(x)',r'x^{99999999}',
                     r'\frac{1}{0}','('*40+'x'+')'*40):
            self.assertIsNone(algebra.compare(text,'1'),text)
    def test_constraints_and_quoted_errors_are_not_claimed_identities(self):
        self.assertFalse(algebra.issues(r'解方程 \(x^2-1=0\)。'))
        self.assertFalse(algebra.issues(r'错误的因式分解是 \(x^2+1=(x+1)^2\)，不能使用。'))
        self.assertFalse(algebra.issues(r'因式分解得 \(x^2-1=(x-1)(x+1)=0\)。'))
    def test_generated_wrong_step_is_blocked_without_remote_self_approval(self):
        client=mock.Mock()
        q=dict(kind='choice',question='求极限。',options=['3a','2a','a','不存在'],answer='A',solution=BAD)
        self.assertTrue(builder.review(q,client))
        client.chat.assert_not_called()

class ReviewTests(TestCase):
    def question(self):
        return dict(kind='choice',question='求 2+2 的值。',options=['1','2','3','4'],answer='D',solution='相加得到4。')
    def test_blind_solver_never_receives_reference_answer_or_solution(self):
        client=mock.Mock();client.chat.side_effect=[
            json.dumps(dict(valid=True,issues=[],answer='D',solution='2+2=4。',option_truth=[False,False,False,True])),
            json.dumps(dict(valid=True,issues=[]))]
        self.assertFalse(builder.review(self.question(),client,'基础计算'))
        first=json.loads(client.chat.call_args_list[0].args[0][1]['content'])
        self.assertNotIn('answer',first['question']);self.assertNotIn('solution',first['question'])
        second=json.loads(client.chat.call_args_list[1].args[0][1]['content'])
        self.assertEqual(second['question']['answer'],'D')
        self.assertEqual(second['independent_solution']['answer'],'D')
    def test_cross_review_can_reject_bad_logic_even_if_answer_matches(self):
        client=mock.Mock();client.chat.side_effect=[
            json.dumps(dict(valid=True,issues=[],answer='D',solution='独立计算为4。',option_truth=[False,False,False,True])),
            json.dumps(dict(valid=False,issues=['参考证明使用了循环论证']))]
        self.assertIn('循环论证',''.join(builder.review(self.question(),client)))
    def test_blind_solver_detects_insufficient_conditions_before_critique(self):
        client=mock.Mock();client.chat.return_value=json.dumps(dict(valid=False,issues=['参数不同导致不同极限，原题条件不足'],answer='',solution='',option_truth=[False]*4))
        self.assertTrue(builder.review(self.question(),client))
        self.assertEqual(client.chat.call_count,1)

class InvalidQuestionTests(TestCase):
    def test_invalid_question_preserves_submission_removes_score_and_survives_regrade(self):
        ident='bad-factorization-fixture'
        q=dict(id='1',kind='choice',question='错误命题',options=['3a','2a','a','不存在'],answer='A',solution=BAD,accepted=[],page=1)
        other=dict(id='2',kind='blank',question='求 1+1。',options=[],answer='2',solution='1+1=2',accepted=[],page=1)
        with exam.db() as c:
            c.execute('INSERT INTO studio_attempts(id,book,title,config,paper,answers,status,started) VALUES(?,?,?,?,?,?,?,?)',
                      (ident,'fixture','数学分析',json.dumps(dict(pages=[1],labels=['第一章'],difficulty=4,minutes=0)),json.dumps([q,other]),json.dumps({'1':'A','2':'2'}),'sealed',time.time()))
        rid=exam.grade(ident,threading.Event(),lambda _:None)
        before=exam.view(ident);self.assertEqual(before['outcome']['score'],2)
        invalidate_question(ident,'1','参数条件不足。','原参考答案不成立，不能唯一确定极限。')
        after=exam.view(ident)
        self.assertEqual(after['answers'],before['answers'])
        self.assertEqual(after['report'],rid)
        self.assertEqual(after['outcome']['score'],1)
        self.assertEqual(after['outcome']['max_score'],1)
        self.assertEqual(after['items'][0]['reference_before_correction']['solution'],BAD)
        self.assertEqual(label(after['outcome']['items'][0]),'试题有误，不计分')
        with mock.patch.object(core,'Client') as client:
            exam.grade(ident,threading.Event(),lambda _:None,True)
            client.assert_not_called()
        exam.repair_known_results()
        final=exam.view(ident)
        self.assertTrue(final['outcome']['items'][0]['question_invalid'])
        self.assertIn('试题有误',final['outcome']['summary'])
