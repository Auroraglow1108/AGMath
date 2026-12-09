"""Original-page crops and red vector annotations. Originals are never modified."""
import json,hashlib,html,io,math,os,sqlite3,tempfile,threading
from pathlib import Path
import pymupdf as fitz
from PIL import Image,ImageOps
from core import ROOT,ASSETS,connection

_PREVIEW_LOCK = threading.Lock()

def archive_sources(paths):
 import shutil
 saved=[]
 for file in paths:
  path=Path(file);digest=hashlib.sha256(path.read_bytes()).hexdigest();dest=ROOT/'submissions'/(digest+path.suffix.lower())
  if not dest.exists():shutil.copy2(path,dest)
  saved.append({'path':str(dest),'name':path.name,'sha256':digest})
 return saved

def sources(paths):
 rows=[]
 for file in paths:
  path=Path(file)
  if not path.exists():raise ValueError('原稿文件不存在：'+path.name)
  if path.suffix.lower()=='.pdf':
   with fitz.open(path) as d:
    for p in range(len(d)):rows.append((path,p))
  else:rows.append((path,None))
 return rows

def original_doc(path,page):
 if page is not None:
  source=fitz.open(path);out=fitz.open();out.insert_pdf(source,from_page=page,to_page=page);source.close();return out
 with Image.open(path) as source:
  im=ImageOps.exif_transpose(source).convert('RGB');buf=io.BytesIO();im.save(buf,format='PNG');w,h=im.size
 out=fitz.open();p=out.new_page(width=w*.5,height=h*.5);p.insert_image(p.rect,stream=buf.getvalue());return out

def normalized_box(value):
 if not isinstance(value,(list,tuple)) or len(value)!=4:return None
 if not all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=1 for v in value):return None
 x0,y0,x1,y1=value
 return list(value) if x1-x0>=.08 and y1-y0>=.035 else None

def answer_regions(item,total):
 """Keep the primary page and only explicitly located adjacent continuations."""
 primary=item.get('homework_page')
 if type(primary) is not int or not 1<=primary<=total:return []
 boxes={primary:normalized_box(item.get('bbox'))}
 for region in item.get('regions') or ():
  if not isinstance(region,dict):continue
  page=region.get('homework_page')
  if type(page) is not int or not 1<=page<=total:continue
  box=normalized_box(region.get('bbox'))
  old=boxes.get(page)
  if box and old:
   box=[min(old[0],box[0]),min(old[1],box[1]),max(old[2],box[2]),max(old[3],box[3])]
  boxes[page]=box or old
 first=last=primary
 while first-1 in boxes:first-=1
 while last+1 in boxes:last+=1
 return [(page,boxes[page]) for page in range(first,last+1)]

def rendered_source(file,page):
 # Render in the same visual orientation as the image supplied to recognition.
 if page is None:
  with Image.open(file) as source:
   image=ImageOps.exif_transpose(source).convert('RGB')
   image.thumbnail((1600,1600))
   return image
 with fitz.open(file) as doc:
  src=doc[page];scale=min(2.5,1600/max(src.rect.width,src.rect.height))
  pix=src.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False)
  return Image.frombytes('RGB',(pix.width,pix.height),pix.samples)

def cached_preview(folder,file,page,number,box=None):
 bounds='full' if box is None else hashlib.sha256(repr(box).encode()).hexdigest()[:12]
 stat=file.stat()
 identity=hashlib.sha256(f'{file.resolve()}:{page}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()[:12]
 target=folder/f'page-{number}-{bounds}-{identity}.png'
 with _PREVIEW_LOCK:
  if target.is_file():return target
  with rendered_source(file,page) as image:
   if box:
    w,h=image.size;x0,y0,x1,y1=box
    image=image.crop((math.floor(max(0,x0-.035)*w),math.floor(max(0,y0-.065)*h),
                      math.ceil(min(1,x1+.035)*w),math.ceil(min(1,y1+.065)*h)))
   folder.mkdir(parents=True,exist_ok=True)
   with tempfile.NamedTemporaryFile(suffix='.png',dir=folder,delete=False) as tmp:
    temporary=Path(tmp.name)
   try:
    image.save(temporary,format='PNG');os.replace(temporary,target)
   finally:
    temporary.unlink(missing_ok=True)
 return target

def preview_files(rid,item,paths=None,*,localized=False):
 folder=ROOT/'data/original-crops'/str(rid)
 try:
  locations=sources(report_files(rid) if paths is None else paths)
 except (ValueError,RuntimeError,OSError,sqlite3.Error):locations=[]
 previews=[]
 for number,box in answer_regions(item,len(locations)):
  file,page=locations[number-1]
  try:
   image=cached_preview(folder,file,page,number,box if localized else None)
  except (OSError,ValueError,RuntimeError):
   continue
  label=f'原稿第 {number} 页'
  if localized and box:label+=' · 参考定位'
  previews.append((label,image))
 if previews:return previews
 # Older reports may only retain their original cached image.
 for name in item.get('original_crops') or [item.get('original_crop')]:
  if not name:continue
  path=Path(name)
  if not path.is_file():path=folder/path.name
  if path.is_file():previews.append(('已保存的原稿截图',path))
 return previews

def preview_html(previews,width):
 parts=[]
 for label,path in previews:
  try:
   with Image.open(path) as image:w,h=image.size
   scale=min(1,max(1,width)/w)
   parts.append(f'<p>{html.escape(label)}<br><img src="{html.escape(path.resolve().as_uri(),quote=True)}" '
                f'width="{max(1,round(w*scale))}" height="{max(1,round(h*scale))}"></p>')
  except (OSError,ValueError):
   continue
 return ''.join(parts)

def prepare_crops(rid,result,paths):
 for item in result['items']:
  previews=preview_files(rid,item,paths,localized=True)
  if not previews:continue
  item['original_crops']=[str(path) for _,path in previews]
  item['original_crop']=item['original_crops'][0]
  item['crop_scope']='answer_region' if normalized_box(item.get('bbox')) else 'full_page'
 return result

def mark_symbol(page,x,y,kind,size=12):
 red=(.76,.12,.17)
 if kind=='correct':page.draw_polyline([(x,y+size*.5),(x+size*.35,y+size),(x+size,y)],color=red,width=1.8)
 elif kind=='incorrect':
  page.draw_line((x,y),(x+size,y+size),color=red,width=1.8);page.draw_line((x+size,y),(x,y+size),color=red,width=1.8)
 else:page.draw_circle((x+size*.5,y+size*.5),size*.55,color=red,width=1.3);page.insert_text((x+size*.37,y+size*.8),'!',fontsize=size*.8,color=red)

def export_annotated(target,rid,result,paths,progress=lambda s:None,cancel=None):
 locations=sources(paths)
 if any(Path(target).resolve()==file.resolve() for file,_ in locations):raise ValueError('请另存为新文件，不能覆盖原稿。')
 out=fitz.open();red=(.76,.12,.17);fontfile=ASSETS/'LXGWWenKai-Regular.ttf';archive=fitz.Archive(str(ASSETS));css='@font-face{font-family:kai;src:url(LXGWWenKai-Regular.ttf)}body{font-family:kai;font-size:12pt;color:#b8202b;line-height:1.45}b{font-family:kai;font-weight:bold}p{margin:0 0 8px}'
 names={'correct':'正确','incorrect':'错误','partial':'需完善','uncertain':'待确认笔迹'}
 for n,(file,sourcepage) in enumerate(locations,1):
  if cancel and cancel.is_set():raise InterruptedError('已停止导出，原稿未修改。')
  progress(f'原稿红笔排版 {n}/{len(locations)}');doc=original_doc(file,sourcepage);src=doc[0];w,h=src.rect.width,src.rect.height;sidebar=max(260,min(360,w*.58));p=out.new_page(width=w+sidebar,height=max(h,760));p.show_pdf_page(fitz.Rect(0,0,w,h),doc,0);p.draw_line((w+12,24),(w+12,p.rect.height-24),color=red,width=.7)
  items=[i for i in result['items'] if i['homework_page']==n or any(r['homework_page']==n for r in i.get('regions',[]))];body=['<b>AGMath · 原稿红笔</b><p>'+html.escape(next((s['name'] for s in result.get('source_files',[]) if Path(s['path'])==file),file.name))+f'<br>原稿总页序 {n}</p>']
  for item in items:
   box=next((r.get('bbox') for r in item.get('regions',[]) if r['homework_page']==n),item.get('bbox') if item['homework_page']==n else None);name=item['id']+' · '+str(item.get('number') or '?');y=25+(int(item['id'])%8)*24
   if box:
    rect=fitz.Rect(box[0]*w,box[1]*h,box[2]*w,box[3]*h)&fitz.Rect(0,0,w,h);y=max(10,rect.y0);p.draw_rect(rect,color=red,width=.7,stroke_opacity=.55);x=max(3,rect.x0-19)
   else:x=8
   mark_symbol(p,x,y,item['verdict']);p.insert_text((x+16,y+12),'#'+item['id'],fontsize=10,color=red)
   comment=item.get('first_error','') if item['verdict'] in ('incorrect','partial') else ('答案与关键推理通过核查' if item['verdict']=='correct' else item.get('uncertainty_reason') or item.get('warning','需确认关键笔迹'))
   if item['verdict']=='correct':comment='答案与关键推理通过核查；详解默认收起。'
   comment=str(comment)
   from math_render import pieces,readable_input
   clean=''.join('（公式见同编号详解）' if is_math else text for is_math,text in pieces(readable_input(comment)));short=clean[:100]+('…（详解见软件同编号）' if len(clean)>100 else '')
   body.append('<p><b>#'+html.escape(name)+'　'+names[item['verdict']]+'</b><br>'+html.escape(short)+'</p>')
   note=p.add_text_annot((min(w-12,x+8),min(h-12,y+18)),name+'\n'+names[item['verdict']]+'\n'+comment);note.set_colors(stroke=red);note.update()
  p.insert_htmlbox(fitz.Rect(w+25,25,w+sidebar-18,p.rect.height-28),''.join(body),css=css,archive=archive,scale_low=.65);doc.close()
 errors=[i for i in result['items'] if i['verdict'] in ('incorrect','partial','uncertain')]
 if errors:
  progress('排版错误题与证明题的公式详解…')
  if cancel and cancel.is_set():raise InterruptedError('已停止导出。')
  from pdf_export import export_pdf
  detail_rows=[]
  for item in errors:
   entry=dict(item);entry['number']='#'+entry['id']+' · '+str(entry.get('number') or '?');payload={'book':result.get('book',''),'item':entry}
   values={'question':entry.get('question',''),'solution':entry.get('solution',''),'note':entry.get('reason','')+'\n第一处问题：'+entry.get('first_error','')+'\n'+'\n'.join(map(str,entry.get('improvements',[])))}
   detail_rows.append({'report':rid,'payload':json.dumps(payload,ensure_ascii=False),'knowledge':'','techniques':'','note':values['note'],'fields_json':json.dumps({'values':values,'included':['question','original','solution','note']},ensure_ascii=False)})
  appendix=ROOT/'reports'/f'详解排版缓存-{rid}.pdf';export_pdf(appendix,detail_rows,True)
  with fitz.open(appendix) as detail:out.insert_pdf(detail)
 target=Path(target);target.parent.mkdir(parents=True,exist_ok=True);fd,temp=tempfile.mkstemp(suffix='.pdf',dir=target.parent);os.close(fd)
 try:out.save(temp,garbage=4,deflate=True);out.close();os.replace(temp,target)
 finally:
  if os.path.exists(temp):os.unlink(temp)
 return str(target)

def report_files(rid):
 if rid is None:return []
 with connection() as c:row=c.execute('SELECT files,result FROM reports WHERE id=?',(rid,)).fetchone()
 if not row:return []
 result=json.loads(row['result'])
 originals=json.loads(row['files'])
 archived=result.get('source_files') or []
 if not archived:return [] if result.get('selection_kind')=='ai_self_check' else originals
 paths=[]
 for index,record in enumerate(archived):
  saved=Path(record['path'])
  local=ROOT/'submissions'/saved.name
  chosen=next((p for p in (local,saved) if p.is_file()),None)
  if chosen is None and index<len(originals):
   candidate=Path(originals[index])
   if candidate.is_file() and record.get('sha256'):
    with candidate.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    if digest==record['sha256']:chosen=candidate
  paths.append(str(chosen or saved))
 return paths
