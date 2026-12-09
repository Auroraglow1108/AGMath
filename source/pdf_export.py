"""On-demand, embedded-font PDF exports. No network calls."""
import html,json,re,os,tempfile
from pathlib import Path
from core import ASSETS
from exam_validation import label as assessment_label,invalid as invalid_question

def export_pdf(path,rows,notebook=False):
 from reportlab.pdfbase import pdfmetrics
 from reportlab.pdfbase.ttfonts import TTFont
 from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,KeepTogether
 from reportlab.lib.styles import ParagraphStyle
 from reportlab.lib import colors
 from reportlab.lib.pagesizes import A4
 for name,file in [('CN','msyh.ttc'),('CNB','msyhbd.ttc')]:
  if name not in pdfmetrics.getRegisteredFontNames():
   font_path=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/file
   if not font_path.exists():font_path=ASSETS/'LXGWWenKai-Regular.ttf'
   pdfmetrics.registerFont(TTFont(name,str(font_path),subfontIndex=0))
 if 'EN' not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont('EN',str(ASSETS/'SourceSerif4-Regular.ttf')))
 styles={k:ParagraphStyle(k,fontName='CNB' if k in ('title','heading') else 'CN',fontSize=s,leading=l,spaceAfter=sp,textColor=colors.HexColor('#17202b'),keepWithNext=k in ('title','heading'),wordWrap='CJK') for k,s,l,sp in [('title',23,29,9),('heading',12,18,6),('body',11,17,5),('small',9,13,4)]}
 def mixed(text):
  parts=re.split(r'([A-Za-z][A-Za-z0-9 ,.:;!?/()+=_-]*)',str(text))
  return ''.join(('<font name="EN">'+html.escape(part,quote=False)+'</font>') if n%2 else html.escape(part,quote=False) for n,part in enumerate(parts))
 def p(text,kind='body',color=None):
  text=(mixed(text) if kind=='body' else html.escape(str(text),quote=False)).replace('\n','<br/>')
  return Paragraph(text,ParagraphStyle('colored-'+kind,parent=styles[kind],textColor=colors.HexColor(color)) if color else styles[kind])
 story=[p('AGMath','title'),p('错题本 · 学习笔记' if notebook else '作业成绩单','heading')]
 from user_profile import load as load_profile
 if load_profile()['name']:story.append(p('学习者：'+load_profile()['name'],'small'))
 names={'correct':'正确','incorrect':'错误','partial':'需完善','uncertain':'待核对'}
 if notebook:
  story.append(p('保留原始批改依据；知识摘录来自公开教材，讨论笔记可自行修订。','small'))
  import ag_notebook
  rows=sorted(rows,key=lambda row:(str(row.get('book_id') or json.loads(row['payload']).get('book','')),row['id']))
  previous_book=None
  for index,row in enumerate(rows,1):
   data=json.loads(row['payload']);item=data['item'];book_key=row.get('book_id') or data.get('book','')
   if book_key!=previous_book:story.extend([Spacer(1,15),p(data.get('book','未分类教材'),'heading')]);previous_book=book_key
   story += [Spacer(1,10),p(f'{index:02d}  ·  '+ag_notebook.topic_title(row),'heading'),p('题号 '+str(item.get('number') or '待确认')+'  |  '+assessment_label(item)+'  |  来源报告 #'+str(row['report']),'small')]
   from study_records import fields,FIELDS
   values,included=fields(row)
   palette={'question':'#28547c','original':'#4f5c6b','solution':'#286345','knowledge':'#674478','extension':'#835e25','note':'#4c5c6b'}
   for key,title,_ in FIELDS:
    if key not in included:continue
    value=str(values[key]).strip()
    if key=='note' and not value:continue
    if key=='extension' and value.startswith('尚未生成'):continue
    heading=p(title,'heading',palette[key]);heading.style=ParagraphStyle('section-'+key,parent=styles['heading'],textColor=colors.HexColor(palette[key]),borderColor=colors.HexColor(palette[key]),borderWidth=0,borderPadding=5,backColor=colors.HexColor('#f1f4f8'));story.append(heading)
    from math_render import pieces,image,readable_input
    from reportlab.platypus import Image as PdfImage
    from PIL import Image as PilImage
    color='#17202b'
    if key=='original':
     from original_markup import preview_files
     previews=preview_files(row['report'],item)
     displayed=False
     for caption,screenshot in previews:
      try:
       with PilImage.open(screenshot) as im:w,h=im.size
      except (OSError,ValueError):continue
      scale=min(1,510/w,440/h)
      story.append(p(caption,'small'))
      story.append(PdfImage(str(screenshot),width=w*scale,height=h*scale,hAlign='LEFT'));story.append(Spacer(1,9))
      displayed=True
     if displayed:continue
    inline=[]
    section_style=ParagraphStyle('body-'+key,parent=styles['body'],textColor=colors.HexColor(color),autoLeading='max',wordWrap=None,splitLongWords=1)
    def flush_inline():
     if inline:
      story.append(Paragraph(''.join(inline),section_style));inline.clear()
    for is_math,part in pieces(readable_input(str(values[key]))):
     if is_math:
      try:
       math_path=image(part,color)
       with PilImage.open(math_path) as im:w,h=im.size
       scale=min(styles['body'].fontSize/17,510/(w/3),500/(h/3));mw,mh=w/3*scale,h/3*scale
       if mh<=22 and mw<=420:
        inline.append('<img src="'+html.escape(str(math_path),quote=True)+'" width="'+str(round(mw,2))+'" height="'+str(round(mh,2))+'" valign="-2"/>')
       else:
        flush_inline();story.append(PdfImage(str(math_path),width=mw,height=mh,hAlign='LEFT'));story.append(Spacer(1,7))
       continue
      except Exception:
       flush_inline();story.append(p('〔此公式未能排版，原始表达式已保存在软件中〕',color='#8c6428'));continue
     for n,line in enumerate(part.split('\n')):
      if n:flush_inline()
      line=re.sub(r'^#{1,6}\s+','',line)
      if not line.strip() or re.fullmatch(r'-{3,}',line.strip()):continue
      if not inline and re.fullmatch(r'[\s,，。;；.]+',line):continue
     inline.append(mixed(line))
    flush_inline()
   if data.get('test_fixture'):story.append(p('测试样例，非真实用户成绩。','small'))
 else:
  names=dict(names,invalid='试题有误');totals={k:0 for k in names}
  for row in rows:
   data=json.loads(row['result']);counts={k:sum(i.get('verdict')==k and not invalid_question(i) for i in data['items']) for k in names};counts['invalid']=sum(invalid_question(i) for i in data['items'])
   for k in totals:totals[k]+=counts[k]
   story += [Spacer(1,8),p('报告 #'+str(row['id'])+' · '+__import__('datetime').datetime.fromisoformat(row['created']).replace(tzinfo=__import__('datetime').timezone.utc).astimezone().strftime('%Y-%m-%d %H:%M'),'heading'),p(data.get('book',''),'body'),p('作业：'+'、'.join(Path(f).name for f in json.loads(row.get('files','[]'))),'small'),p('  /  '.join(names[k]+' '+str(counts[k]) for k in names))]
   if data.get('test_fixture'):story.append(p('测试样例，非真实用户成绩。','small'))
  story.insert(2,p('共 '+str(len(rows))+' 份记录  ·  '+'  /  '.join(names[k]+' '+str(totals[k]) for k in names)))
  story.append(p('待核对题不计入对错判断；没有评分细则时不生成虚构分数。','small'))
 def footer(canvas,doc):
  canvas.setStrokeColor(colors.HexColor('#d9dfe6'));canvas.line(34,36,A4[0]-34,36);canvas.setFont('EN',8);canvas.drawString(34,22,'AGMath  /  Study record');canvas.setFont('CN',8);canvas.drawRightString(A4[0]-34,22,(load_profile()['name'] or '学习者')+'  ·  '+str(doc.page))
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);fd,tmp=tempfile.mkstemp(suffix='.pdf',dir=path.parent);os.close(fd)
 try:
  SimpleDocTemplate(tmp,pagesize=A4,rightMargin=34,leftMargin=34,topMargin=30,bottomMargin=46,title='AGMath '+('Notebook' if notebook else 'Scorecard'),author=load_profile()['name'] or 'AGMath').build(story,onFirstPage=footer,onLaterPages=footer)
  os.replace(tmp,path)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
 return str(path)

