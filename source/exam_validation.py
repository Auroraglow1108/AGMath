"""Keep invalid exam items distinct from mistakes in a student's answer."""
import json

def invalid(item):
    return bool(item.get('question_invalid') or item.get('uncertainty_type')=='question_invalid')

def label(item):
    if invalid(item):return '试题有误，不计分'
    return {'correct':'正确','incorrect':'错误','partial':'需完善','uncertain':'需复核'}.get(item.get('verdict'),'需复核')

def score_summary(items):
    counts={k:sum(i['verdict']==k for i in items) for k in ('correct','partial','uncertain')}
    score=counts['correct']+counts['partial']*.5
    maximum=len(items)-counts['uncertain']
    invalid_count=sum(invalid(i) for i in items)
    review_count=counts['uncertain']-invalid_count
    summary=f'AI 自检 · {score:g}/{maximum} 分（每题 1 分，需完善 0.5 分）'
    if invalid_count:summary+=f' · 试题有误 {invalid_count} 题，不计分'
    if review_count:summary+=f' · 需复核 {review_count} 题，暂不计分'
    return score,maximum,summary

def invalidate_question(ident,qid,reason,analysis):
    """Explicit correction with original reference retained; never edits a student's work."""
    import studio_exam as exam
    with exam.db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT * FROM studio_attempts WHERE id=?',(ident,)).fetchone()
        if not row:raise ValueError('试卷不存在。')
        if row['status']=='active':raise ValueError('请先交卷后再更正试题。')
        paper=json.loads(row['paper']);question=next((q for q in paper if q['id']==str(qid)),None)
        if not question:raise ValueError('试题不存在。')
        question.setdefault('reference_before_correction',{'answer':question['answer'],'solution':question['solution']})
        question.update(question_invalid=True,validation_reason=reason,answer='试题条件不足，原参考答案撤销；本题不计分。',solution=analysis)
        c.execute('UPDATE studio_attempts SET paper=? WHERE id=?',(exam.dump(paper),ident))
        if row['status']!='graded':return
        outcome=json.loads(row['outcome'])
        item=next(i for i in outcome['items'] if i['id']==str(qid))
        item.update(question_invalid=True,uncertainty_type='question_invalid',verdict='uncertain',
                    warning='试题有误，本题不计分，保留你的原作答。',reason=reason,
                    first_error='命题与参考解析有误，不是作答错误。',
                    reference_answer=question['answer'],solution=analysis,improvements=[])
        score,maximum,summary=score_summary(outcome['items'])
        outcome.update(score=score,max_score=maximum,summary=summary)
        c.execute('UPDATE studio_attempts SET outcome=? WHERE id=?',(exam.dump(outcome),ident))
        if row['report']:
            record=c.execute('SELECT result FROM reports WHERE id=?',(row['report'],)).fetchone()
            if record:
                result=json.loads(record[0]);result.update(items=outcome['items'],score=score,max_score=maximum,summary=summary)
                c.execute('UPDATE reports SET result=? WHERE id=?',(exam.dump(result),row['report']))
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='notebook'").fetchone():
                for note in c.execute('SELECT id,payload FROM notebook WHERE report=?',(row['report'],)).fetchall():
                    payload=json.loads(note['payload'])
                    if payload.get('item',{}).get('id')==str(qid):
                        payload['item'].update(item)
                        c.execute('UPDATE notebook SET payload=? WHERE id=?',(exam.dump(payload),note['id']))
