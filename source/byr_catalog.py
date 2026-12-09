"""BYR Docs metadata search; no AI credentials sent to this service."""
import json,urllib.request,urllib.error,zipfile,io,re
from core import ROOT

def search(query,event,progress):
 if event.is_set():raise InterruptedError('已停止检索。')
 progress('检索 BYR Docs 公开资料目录…')
 try:
  req=urllib.request.Request('https://search.byrdocs.org/api/search',json.dumps({'keyword':query,'limit':25,'type':'all'}).encode(),{'Content-Type':'application/json','User-Agent':'AGHomework/0.3'})
  with urllib.request.urlopen(req,timeout=20) as r:data=json.load(r)
  return {'rows':data.get('results',[]),'source':'BYR Docs 在线搜索'}
 except (urllib.error.URLError,ValueError):pass
 cache=ROOT/'data/byr-metadata.json'
 if cache.exists():rows=json.loads(cache.read_text('utf8'))
 else:
  progress('在线目录暂不可用，读取 BYR Docs 官方 GitHub 公开元信息…')
  import yaml
  with urllib.request.urlopen('https://codeload.github.com/byrdocs/byrdocs-archive/zip/refs/heads/master',timeout=40) as r:raw=r.read(25000000)
  rows=[]
  with zipfile.ZipFile(io.BytesIO(raw)) as z:
   for name in z.namelist():
    if event.is_set():raise InterruptedError('已停止检索。')
    if '/metadata/' in name and name.endswith(('.yml','.yaml')):
     item=yaml.safe_load(z.read(name))
     if isinstance(item,dict) and item.get('id'):rows.append(item)
  cache.write_text(json.dumps(rows,ensure_ascii=False),encoding='utf8')
 terms=[q for q in re.split(r'\s+',query.strip()) if q]
 ranked=sorted(((sum(term in json.dumps(row.get('data',{}),ensure_ascii=False) for term in terms),row) for row in rows),key=lambda r:r[0],reverse=True)
 return {'rows':[r for score,r in ranked[:25] if score>0],'source':'BYR Docs 资料目录'}
def title(row):
 data=row.get('data',{});course=data.get('course',{})
 if isinstance(course,list):course=course[0] if course else {}
 return data.get('title') or (' '.join(str(v) for v in [course.get('name',''),data.get('time',{}).get('start',''),data.get('time',{}).get('end',''),data.get('time',{}).get('stage','')] if v)) or row.get('id','资料')
