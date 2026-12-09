"""Embedded-font, answer-safe exam PDFs. Loaded only on export."""
from pathlib import Path
import html,re,os,tempfile,datetime

def export_exam(ident,target,include_answers=False,progress=lambda _:None,cancel=None):
 import core,studio_exam as exam
 from reportlab.pdfbase import pdfmetrics
 from reportlab.pdfbase.ttfonts import TTFont
 from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Image,HRFlowable,KeepTogether
 from reportlab.lib.styles import ParagraphStyle
 from reportlab.lib import colors
 from reportlab.lib.pagesizes import A4
 from math_render import segments,readable_input,image
 from user_profile import load
 data=exam.view(ident)
 if include_answers and data['status']!='graded':raise ValueError('整卷交卷并完成批改后，才能导出答案与解析。')
 windows=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
 for name,path in [('EXCN',windows/'msyh.ttc'),('EXB',windows/'msyhbd.ttc'),('EXEN',core.ASSETS/'SourceSerif4-Regular.ttf')]:
  if name not in pdfmetrics.getRegisteredFontNames():
   if not path.exists():path=core.ASSETS/'LXGWWenKai-Regular.ttf'
   pdfmetrics.registerFont(TTFont(name,str(path),subfontIndex=0))
 ink=colors.HexColor('#1c2d40');muted=colors.HexColor('#627386')
 body=ParagraphStyle('exam-body',fontName='EXCN',fontSize=11,leading=17,spaceAfter=4,textColor=ink,wordWrap='LTR',splitLongWords=1,autoLeading='max')
 heading=ParagraphStyle('exam-heading',parent=body,fontName='EXB',fontSize=13,leading=19,spaceBefore=9,spaceAfter=5,keepWithNext=True)
 small=ParagraphStyle('exam-meta',parent=body,fontSize=9,leading=14,textColor=muted)
 hero=ParagraphStyle('exam-title',parent=heading,fontSize=22,leading=28,spaceBefore=0,spaceAfter=8)
 def mixed(value):
  out=[]
  for n,part in enumerate(re.split(r'([A-Za-z][A-Za-z0-9 ,.:;!?/()+=_-]*)',str(value))):
   escaped=html.escape(part,quote=False);out.append('<font name="EXEN">'+escaped+'</font>' if n%2 else escaped)
  return ''.join(out)
 def paragraph(value,style=body):return Paragraph(mixed(value),style)
 def rich(value,style=body):
  result=[];inline=[]
  def flush():
   if inline:result.append(Paragraph(''.join(inline),style));inline.clear()
  for math,part,display in segments(readable_input(str(value))):
   if cancel and cancel.is_set():raise InterruptedError('已停止导出。')
   if math:
    file=image(part,'#1c2d40')
    from PIL import Image as Raster
    with Raster.open(file) as im:w,h=im.size
    scale=min(style.fontSize/17,500/(w/3),490/(h/3));width=w/3*scale;height=h/3*scale
    if display or height>28:
     flush();result.append(Image(str(file),width=width,height=height,hAlign='LEFT'));result.append(Spacer(1,7))
    else:inline.append(f'<img src="{html.escape(str(file),quote=True)}" width="{width:.2f}" height="{height:.2f}" valign="-2"/>')
   else:
    for n,line in enumerate(part.split('\n')):
     if n:flush()
     line=re.sub(r'^#{1,6}\s+','',line)
     if line.strip():inline.append(mixed(line))
  flush();return result
 name=load()['name'];cfg=data['config']
 story=[paragraph('AGMath / '+('自检试卷与解析' if include_answers else '自检试卷'),hero),paragraph(data['title'],body)]
 meta=(name+'  ·  ' if name else '')+f'难度 {cfg["difficulty"]}/10  ·  {len(data["items"])} 题'
 if cfg.get('minutes'):meta+=f'  ·  {cfg["minutes"]} 分钟'
 story+=[paragraph(meta,small),paragraph('范围：'+'；'.join(cfg.get('labels',[])),small),HRFlowable(width='100%',thickness=.6,color=colors.HexColor('#d6dfe8')),Spacer(1,8)]
 if include_answers:
  outcome=data['outcome'];story+=[paragraph(f'得分 {outcome["score"]:g} / {outcome["max_score"]}',heading)]
 results={x['id']:x for x in data.get('outcome',{}).get('items',[])}
 names={'correct':'正确','incorrect':'错误','partial':'需完善','uncertain':'需复核'}
 for n,q in enumerate(data['items'],1):
  progress(f'排版试卷 PDF {n}/{len(data["items"])}')
  start=len(story)
  story.append(paragraph(f'{n:02d}  ·  '+exam.LABELS[q['kind']],heading));story.extend(rich(q['question']))
  for letter,option in zip('ABCD',q['options']):story.extend(rich(letter+'. '+option))
  if len(q['question'])+sum(map(len,q['options']))<1800:
   group=story[start:];del story[start:];story.append(KeepTogether(group))
  if include_answers:
   from exam_validation import label as assessment_label
   item=results[q['id']];story.append(paragraph('判定：'+assessment_label(item),small))
   answer=data['answers'].get(q['id'],'')
   story.append(paragraph('你的作答：'+('解答照片见软件原稿' if q['kind']=='written' and answer else answer or '未作答'),small))
   story.append(paragraph('参考答案',heading));story.extend(rich(q['answer']))
   story.append(paragraph('解析',heading));story.extend(rich(q['solution']))
   if item.get('reason'):story.extend(rich('点评：'+item['reason']))
  elif q['kind']=='written':
   story.extend([paragraph('解答：',small),Spacer(1,50)])
  elif q['kind']=='blank' and not re.search(r'_{3,}',q['question']):story.append(paragraph('作答：________________________________________________',small))
  story.append(Spacer(1,3))
 target=Path(target);target.parent.mkdir(parents=True,exist_ok=True)
 fd,tmp=tempfile.mkstemp(dir=target.parent,suffix='.pdf');os.close(fd)
 def footer(canvas,doc):
  canvas.setStrokeColor(colors.HexColor('#d6dfe8'));canvas.line(42,35,A4[0]-42,35)
  canvas.setFont('EXEN',8);canvas.setFillColor(muted);canvas.drawString(42,23,'AGMath / '+datetime.date.today().isoformat())
  canvas.setFont('EXCN',8);canvas.drawRightString(A4[0]-42,23,(name+'  ·  ' if name else '')+str(doc.page))
 try:
  SimpleDocTemplate(tmp,pagesize=A4,leftMargin=42,rightMargin=42,topMargin=34,bottomMargin=48,title='AGMath 自检试卷',author=name or 'AGMath').build(story,onFirstPage=footer,onLaterPages=footer)
  if cancel and cancel.is_set():raise InterruptedError('已停止导出。')
  os.replace(tmp,target)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
 return str(target)
