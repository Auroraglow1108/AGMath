"""Local, attributed reference retrieval. No network, model training or personal data."""
import json,re,math,unicodedata
from pathlib import Path

TERMS={
 '极限':['limit','limits'],'数列':['sequence','sequences'],'连续':['continuous','continuity'],
 '导数':['derivative','differentiable'],'微分':['differentiation','differential'],
 '积分':['integral','integration'],'级数':['series','convergence'],
 '一致收敛':['uniform','convergence'],'洛必达':['hopital','indeterminate'],
 '中值定理':['mean value theorem'],'泰勒':['taylor'],
 '矩阵':['matrix','matrices'],'行列式':['determinant'],'向量':['vector','basis'],
 '方程':['equation','system'],'特征':['eigenvalue','eigenvector'],
 '二次型':['quadratic','symmetric'],'线性':['linear'],
 '证明':['proof','theorem'],'归纳':['induction','inductive'],
 '图论':['graph','graphs'],'离散':['discrete'],'概率':['probability','random'],
 '算法':['algorithm','complexity'],'动态规划':['dynamic programming'],
 '递归':['recursion','recursive'],'数据结构':['data structures'],
 '散列':['hash','hashing'],'哈希':['hash','hashing'],'二叉树':['binary search tree'],
 '排序':['sorting'],'程序':['function','debugging'],'信号':['signal','sampling'],
 '电路':['circuit','voltage'],'反馈':['feedback'],'卷积':['convolution']}
STOP=set('the and for with this that from what which how when then find prove show frac left right begin end mathbf mathrm text sqrt only into your answer question'.split())
_cache={}
def plain(text):return ''.join(c for c in unicodedata.normalize('NFKD',text.lower()) if not unicodedata.combining(c))
def catalog(assets):
 p=Path(assets)/'public-books.json'
 return json.loads(p.read_text('utf8')) if p.exists() else {'books':[],'book_count':0,'chunk_count':0}
def retrieve(assets,query,limit=5,book_id=None):
 p=Path(assets)/'knowledge.json'
 if not p.exists() or limit<=0:return []
 stamp=(str(p),p.stat().st_mtime_ns,p.stat().st_size)
 if stamp not in _cache:
  rows=json.loads(p.read_text('utf8'));_cache.clear();_cache[stamp]=(rows,[plain(r['text']) for r in rows])
 rows,texts=_cache[stamp];query=plain(query)
 terms=list(dict.fromkeys(t for t in re.findall('[a-z]{3,}',query) if t not in STOP))[:20]
 for zh,en in TERMS.items():
  if zh in query:terms.extend(en)
 terms=list(dict.fromkeys(terms))
 if not terms:return []
 scored=[]
 for n,(row,text) in enumerate(zip(rows,texts)):
  if book_id and row.get('book_id')!=book_id:continue
  counts=[min(text.count(term),5) for term in terms];coverage=sum(c>0 for c in counts)
  if not coverage:continue
  score=(sum(math.log1p(c) for c in counts)+coverage)/(1+len(text)/2500)
  if any(zh in query for zh in ['极限','连续','导数','积分','级数','洛必达','中值定理','一致收敛']) and row.get('book_id') in {'lebl-analysis','openstax-calculus'}:score*=1.7
  scored.append((score,n,row))
 scored.sort(key=lambda t:(-t[0],t[1]));result=[];per_book={}
 for score,n,row in scored:
  ident=row.get('book_id',row.get('source'))
  if not book_id and per_book.get(ident,0)>=max(2,(limit+1)//2):continue
  per_book[ident]=per_book.get(ident,0)+1;result.append(dict(row))
  if len(result)>=limit:break
 return result

def prompt_records(records,max_chars=2600):
 """Bound external reference context; keep attribution on every excerpt."""
 out=[];used=0
 for record in records:
  body=record['text'][:650]
  if used+len(body)>max_chars:break
  out.append({k:record.get(k,'') for k in ['book_id','title','author','source','locator','license']})
  out[-1]['excerpt']=body;out[-1]['attribution']='Download for free at '+record['source'];used+=len(body)
 return out
