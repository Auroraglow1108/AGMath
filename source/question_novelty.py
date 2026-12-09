"""Question-level history and conservative duplicate/variant checks."""
import difflib
import hashlib
import json
import re
import unicodedata
from algebra_guard import MATH
import core

def digest(text):
    return hashlib.sha256(text.encode('utf8')).hexdigest()

def normalize_math(text):
    for old,new in (('²','^2'),('³','^3'),('⁴','^4'),('−','-'),('×',r'\times')):
        text=text.replace(old,new)
    text=unicodedata.normalize('NFKC',text)
    text=re.sub(r'\\(?:left|right|displaystyle|textstyle|limits|nolimits|quad|qquad|big|Big|bigl|bigr)\b','',text)
    text=re.sub(r'\\[,!;: ]','',text)
    text=re.sub(r'\\(?:dfrac|tfrac)\b',r'\\frac',text)
    text=re.sub(r'\\rightarrow\b',r'\\to',text)
    text=re.sub(r'([_^])\{([A-Za-z0-9]+)\}',r'\1\2',text)
    return re.sub(r'\s+','',text)

def normalize_text(text):
    text=unicodedata.normalize('NFKC',text).casefold()
    text=re.sub(r'【ai\s*生成[^】]*】|^第\s*\d+\s*题','',text)
    text=re.sub(r'^(?:已知|设|若|给定)','',text.strip())
    for old,new in (('计算出','求'),('计算','求'),('求出','求'),('其值为',''),('的值为',''),('的值是','')):
        text=text.replace(old,new)
    text=re.sub(r'_{2,}|[□＿]+','□',text)
    text=re.sub(r'[\s，。；：、,.!?！？;:]','',text)
    text=re.sub(r'\(\)|\[\]','□',text)
    return re.sub(r'(?:的值|之值)$','',text)

def describe(question):
    stem=str(question.get('question',''))
    generic=bool(re.search(r'下列|以下|下述',stem)) and bool(re.search(r'正确|错误|成立|选项|命题',stem))
    task=('proof' if re.search(r'证明|求证|证实|验证',stem) else
          'counterexample' if '反例' in stem else
          'pick_false' if re.search(r'错误|不成立|不正确',stem) and generic else
          'truth' if generic or '判断' in stem else 'calculate')
    texts=[stem]
    if generic:
        texts+=sorted(str(x) for x in question.get('options',[]) if isinstance(x,str))
    parts=[];maths=[];natural=[]
    for text in texts:
        last=0
        for m in MATH.finditer(text):
            t=normalize_text(text[last:m.start()])
            if t:parts.append('T:'+t);natural.append(t)
            formula=normalize_math(next(x for x in m.groups() if x is not None))
            maths.append(formula);parts.append('M:'+formula);last=m.end()
        t=normalize_text(text[last:])
        if t:parts.append('T:'+t);natural.append(t)
    names={}
    def rename(match):
        token=match[0]
        if token.startswith('\\') or len(token)!=1 or token in ('e','i','R','C','N','Z','Q'):return token
        if token not in names:names[token]='v'+str(len(names))
        return names[token]
    shaped=[]
    for formula in maths:
        value=re.sub(r'\d+(?:\.\d+)?','#',formula)
        shaped.append(re.sub(r'\\[A-Za-z]+|[A-Za-z]+',rename,value))
    shape_parts=[];number=0
    for part in parts:
        if part.startswith('M:'):
            shape_parts.append('M:'+shaped[number]);number+=1
        else:shape_parts.append(re.sub(r'\d+(?:\.\d+)?','#',part))
    canonical='|'.join(parts);shape='|'.join(shape_parts)
    math_key='|'.join(sorted(shaped))
    return dict(stem=stem,options=question.get('options',[]) if generic else [],canonical=canonical,shape=shape,math=math_key,
                task=task,text='|'.join(natural),
                canonical_hash=digest(canonical),shape_hash=digest(shape),
                math_hash=digest(task+'|'+math_key) if math_key else '',
                page=question.get('page',0))

def comparison(a,b):
    if a['canonical']==b['canonical']:return True,1.0,'题干与已有题目相同'
    if a['task']!=b['task']:return False,0.0,''
    if a['shape']==b['shape']:return True,.99,'仅更换数字、字母或表面格式'
    text_ratio=difflib.SequenceMatcher(None,a['text'],b['text'],autojunk=False).ratio()
    if a['math'] and a['math']==b['math'] and text_ratio>=.64:
        return True,.97,'数学结构相同，只改写了题干'
    score=difflib.SequenceMatcher(None,a['shape'],b['shape'],autojunk=False).ratio()
    return False,score,''

class History:
    def __init__(self,book):
        self.book=book
        with core.connection() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS exam_seen_papers(id TEXT PRIMARY KEY,fingerprint TEXT);
                CREATE TABLE IF NOT EXISTS exam_question_history(
                paper TEXT,qid TEXT,book TEXT,created REAL,stem TEXT,page INTEGER,data TEXT,
                canonical_hash TEXT,shape_hash TEXT,math_hash TEXT,PRIMARY KEY(paper,qid));
                CREATE INDEX IF NOT EXISTS exam_history_exact ON exam_question_history(book,canonical_hash);
                CREATE INDEX IF NOT EXISTS exam_history_shape ON exam_question_history(book,shape_hash);
                CREATE INDEX IF NOT EXISTS exam_history_math ON exam_question_history(book,math_hash);
                CREATE INDEX IF NOT EXISTS exam_history_recent ON exam_question_history(book,created);''')
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='studio_attempts'").fetchone():
                for row in c.execute('SELECT id,paper,started FROM studio_attempts WHERE book=?',(book,)).fetchall():
                    try:
                        paper=json.loads(row['paper'])
                        relevant=[{k:q.get(k) for k in ('id','question','options','page')} for q in paper]
                        signature=digest(json.dumps([1,relevant],sort_keys=True,ensure_ascii=False))
                        old=c.execute('SELECT fingerprint FROM exam_seen_papers WHERE id=?',(row['id'],)).fetchone()
                        if old and old[0]==signature:continue
                        c.execute('DELETE FROM exam_question_history WHERE paper=?',(row['id'],))
                        for q in paper:
                            if not q.get('question'):continue
                            d=describe(q)
                            c.execute('INSERT INTO exam_question_history VALUES(?,?,?,?,?,?,?,?,?,?)',
                                      (row['id'],str(q['id']),book,row['started'],d['stem'],int(d['page'] or 0),
                                       json.dumps(d,ensure_ascii=False),d['canonical_hash'],d['shape_hash'],d['math_hash']))
                        c.execute('INSERT OR REPLACE INTO exam_seen_papers VALUES(?,?)',(row['id'],signature))
                    except (ValueError,KeyError,TypeError):continue
            self.recent=[dict(r) for r in c.execute('SELECT * FROM exam_question_history WHERE book=? ORDER BY created DESC LIMIT 500',(book,))]

    def analyse(self,question,current=()):
        d=describe(question)
        with core.connection() as c:
            exact=[dict(r) for r in c.execute('''SELECT * FROM exam_question_history WHERE book=? AND
                (canonical_hash=? OR shape_hash=? OR (math_hash!='' AND math_hash=?))
                ORDER BY created DESC LIMIT 150''',(self.book,d['canonical_hash'],d['shape_hash'],d['math_hash']))]
        pool=[('current:'+str(q.get('id',n)),describe(q)) for n,q in enumerate(current)]
        seen=set()
        for row in exact+self.recent:
            key=row['paper']+':'+row['qid']
            if key in seen:continue
            seen.add(key);pool.append(('history:'+key,json.loads(row['data'])))
        candidates=[]
        for key,previous in pool:
            duplicate,score,reason=comparison(d,previous)
            if duplicate:return {'duplicate':True,'reason':reason,'question':previous['stem'],'id':key,'candidates':[]}
            if score>=.80:
                candidates.append((score,dict(id=key,question=previous['stem'][:1200],options=previous.get('options',[]))))
        candidates.sort(key=lambda row:row[0],reverse=True)
        return {'duplicate':False,'candidates':[x[1] for x in candidates[:4]]}

    def prompt_avoid(self,pages,limit=8):
        def distance(row):
            page=int(row['page'] or 0)
            return min((abs(page-p) for p in pages),default=99999)
        relevant=sorted(self.recent[:100],key=distance)
        out=[];seen=set()
        for row in relevant[:limit//2]+self.recent:
            if row['shape_hash'] in seen:continue
            data=json.loads(row['data']);text=row['stem']
            if data.get('options'):text+=' 选项：'+'；'.join(data['options'])
            out.append(text[:600]);seen.add(row['shape_hash'])
            if len(out)>=limit:break
        return out
