import json,re
from core import connection,retrieve_reference

def setup():
 with connection() as c:c.execute('CREATE TABLE IF NOT EXISTS notebook(id INTEGER PRIMARY KEY,report INTEGER,item_id TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,payload TEXT,knowledge TEXT,techniques TEXT,note TEXT DEFAULT "",UNIQUE(report,item_id))')
 with connection() as c:
  if 'title' not in [r[1] for r in c.execute('PRAGMA table_info(notebook)')]:c.execute("ALTER TABLE notebook ADD COLUMN title TEXT DEFAULT ''")

def topic_title(row):
 if row.get('title','').strip():return row['title'].strip()
 item=json.loads(row['payload'])['item']
 text=' '.join(str(item.get(k,'') or '') for k in ('question','book_quote','reason','first_error','proof_requirements','solution'))
 question_text=str(item.get('question') or item.get('book_quote') or '')
 if '极限' in question_text:
  if '定义' in question_text or 'epsilon' in text:return '极限定义与误差估计'
  if '判断' in question_text:return '极限命题与反例'
 if '多项式' in question_text and ('唯一' in question_text or '插值' in text):return '插值多项式的唯一性'
 if '方程组' in question_text:return '行列式法解方程组'
 if '反对称' in question_text:return '奇数阶反对称行列式' if '奇数' in question_text else '反对称行列式'
 rules=[('反对称','反对称行列式'),('范德蒙','范德蒙行列式'),('克拉默','克拉默法则'),('代数余子式','代数余子式与展开'),('逆序','排列与逆序数'),('归纳','数学归纳证明'),('行列式','行列式计算与性质'),('线性相关','向量的线性相关性'),('特征值','特征值与特征向量'),('线性方程','线性方程组求解'),('矩阵','矩阵运算与变换'),('极限','函数极限'),('连续','函数连续性'),('导数','导数与微分'),('积分','积分计算'),('收敛','收敛性判断'),('不等式','不等式证明'),('数列','数列性质')]
 for word,title in rules:
  if word in text:return title
 question=re.sub(r'\\[a-zA-Z]+|[\d\W_]+',' ',str(item.get('question') or item.get('book_quote') or ''),flags=re.U).strip()
 return question[:16] if len(question)>=4 else ('证明思路与逻辑' if '证明' in text else '解题方法与订正')

def rename(nid,title):
 title=title.strip()[:60]
 if not title:return
 with connection() as c:c.execute('UPDATE notebook SET title=? WHERE id=?',(title,nid))
def collect(rid,result,item):
 setup(); refs=retrieve_reference(item.get('number','')+' '+item.get('reason','')+' '+item.get('first_error',''),3)
 knowledge='\n\n'.join(r['locator']+'\n'+r['text'][:900]+'\n来源：'+r['source'] for r in refs)
 if item.get('assessment_version')==2:knowledge=(item.get('proof_requirements') or '本题订正要点：'+'；'.join(map(str,item.get('improvements',[]))))+'\n原题定位：教材PDF第'+str(item.get('book_page'))+'页。\n辅助参考：\n'+'\n'.join(dict.fromkeys(r['source'] for r in refs))
 payload={'book':result.get('book',''),'chapters':result.get('chapters',[]),'item':item,'test_fixture':result.get('test_fixture',False)}
 with connection() as c:
  c.execute('INSERT OR IGNORE INTO notebook(report,item_id,payload,knowledge,techniques) VALUES(?,?,?,?,?)',(rid,item['id'],json.dumps(payload,ensure_ascii=False),knowledge,'\n'.join(map(str,item.get('improvements',[])))))
  return c.execute('SELECT id FROM notebook WHERE report=? AND item_id=?',(rid,item['id'])).fetchone()[0]
def entries(include_archived=False):
 setup()
 with connection() as c:return [dict(r) for r in c.execute('SELECT n.*,r.book AS book_id FROM notebook n LEFT JOIN reports r ON r.id=n.report ORDER BY n.id DESC') if include_archived or not json.loads(r['payload']).get('superseded')]
def save(nid,knowledge,techniques,note):
 setup()
 with connection() as c:c.execute('UPDATE notebook SET knowledge=?,techniques=?,note=? WHERE id=?',(knowledge,techniques,note,nid))
