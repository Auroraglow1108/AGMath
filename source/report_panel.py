import html
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import QByteArray, QRectF
from core import ROOT
from exam_validation import label as assessment_label,invalid as invalid_question
from layout_jobs import LayoutQueue
from studio_style import GlassSurface,interface_font,label_role,palette

class ReportLayout:
 def __init__(self,item,show,light,width,rid,localized):
  self.item,self.show,self.light,self.width,self.rid,self.localized=item,show,light,width,rid,localized

 def original(self):
  from original_markup import preview_files,preview_html,normalized_box
  i=self.item
  preview=preview_html(preview_files(self.rid,i,localized=self.localized),self.width)
  if preview and (normalized_box(i.get('bbox')) or any(normalized_box(r.get('bbox')) for r in i.get('regions') or () if isinstance(r,dict))):
   caption='返回完整原稿页' if self.localized else '查看参考定位区域'
   preview=f'<p><a href="original:toggle">{caption}</a></p>'+preview
  return preview

 def render(self,defer_math=False,cancelled=None):
  from math_render import render_html,readable_input
  i=self.item;color='#17202b' if self.light else '#e1e4e8';red='#a62330' if self.light else '#edacb1';e=html.escape
  def body(text):return render_html(readable_input(str(text)),color,self.width,defer_math=defer_math,cancelled=cancelled)
  number=str(i.get('number') or i['id']);caption=('第 '+number+' 题') if number==i['id'] else ('题号 '+number);parts=['<h1>'+e(caption)+' · '+assessment_label(i)+'</h1>']
  if i.get('warning'):parts.append('<p style="color:'+red+'">'+e(i['warning'])+'</p>')
  if i.get('appeal_count'):parts.append('<p>已完成质疑复核 '+str(int(i['appeal_count']))+' 次</p>')
  if i.get('book_page'):
   what='知识点参考' if i.get('question','').startswith('【AI 生成') else '原题'
   link=f'<p><a href="page:{i["book_page"]}">{what} PDF 第 {i["book_page"]} 页</a>'
   if i.get('homework_page'):link+=f' · 原稿第 {i["homework_page"]} 页'
   parts.append(link+'</p>')
  parts += ['<h2>题目</h2>',body(i.get('question') or i.get('book_quote','')),'<h2>你的原稿</h2>']
  before=''.join(parts)
  original_text=body(i['recognized']) if i.get('recognized') else ''
  parts=[]
  if i['verdict']=='correct' and not self.show:
   parts += ['<h2>本题通过核查</h2>',f'<p><a href="expand:{i["id"]}">展开标准答案与解析 ↓</a></p>']
  else:
   if i['verdict']!='correct':parts += ['<h2 style="color:'+red+'">批改意见</h2>',body(i.get('first_error','')),body(i.get('reason','')) if i.get('reason')!=i.get('first_error') else '']
   parts += ['<h2>参考答案</h2>',body(i.get('reference_answer','')), '<h2>规范解析</h2>',body(i.get('solution',''))]
   if i.get('proof_requirements'):parts+=['<h2>证明的关键逻辑</h2>',body(i['proof_requirements'])]
   if i.get('improvements'):parts+=['<h2>可以怎样优化</h2>',body('\n'.join(map(str,i['improvements'])))]
   if i['verdict']=='correct':parts.append(f'<p><a href="expand:{i["id"]}">收起解析 ↑</a></p>')
  return before,original_text,''.join(parts)

class ReportPanel(QWidget):
 def __init__(self,owner):
  super().__init__();self.owner=owner;self.result=None;self.rid=None;self.expanded=set();self.localized=set()
  layout=QVBoxLayout(self);layout.setContentsMargins(0,4,0,0);layout.setSpacing(10)
  self.text_layout=LayoutQueue(self)
  self.original_layout=LayoutQueue(self)
  self.layout_key=None
  self.current_layout=None
  self.layout_text=None
  self.layout_original=None
  self.layout_complete=False
  self.appeal_button=QPushButton('质疑本题');self.appeal_button.setEnabled(False);self.appeal_button.clicked.connect(self.challenge_current)
  overview=GlassSurface(feature=True);self.overview=QBoxLayout(QBoxLayout.LeftToRight,overview);self.overview.setContentsMargins(15,10,15,10);self.overview.setSpacing(9)
  summary_layout=QVBoxLayout();summary_layout.setSpacing(5)
  self.summary=label_role(QLabel('暂无批改报告'),'section');self.summary.setTextFormat(Qt.PlainText);self.summary.setWordWrap(True);summary_layout.addWidget(self.summary)
  self.stats=label_role(QLabel(),'quiet');self.stats.setWordWrap(True);summary_layout.addWidget(self.stats);self.overview.addLayout(summary_layout,1)
  commands=QHBoxLayout();commands.setSpacing(6)
  self.source_button=QPushButton('教材原页');self.source_button.clicked.connect(lambda:self.current_action('page'));commands.addWidget(self.source_button)
  self.collect_button=QPushButton('收藏本题');self.collect_button.clicked.connect(lambda:self.current_action('collect'));commands.addWidget(self.collect_button)
  commands.addWidget(self.appeal_button)
  for control in (self.source_button,self.collect_button,self.appeal_button):control.setMinimumHeight(35)
  self.overview.addLayout(commands);layout.addWidget(overview)
  split=QSplitter();split.setHandleWidth(9);layout.addWidget(split,1)
  self.list=QListWidget();self.list.setMinimumWidth(126);self.list.setAccessibleName('批改题目');self.list.currentRowChanged.connect(self.select);split.addWidget(self.list)
  self.detail=QTextBrowser();self.detail.setOpenExternalLinks(False);self.detail.anchorClicked.connect(self.link);split.addWidget(self.detail);split.setSizes([162,690])
  split.setStretchFactor(0,0);split.setStretchFactor(1,1)
  self.source_button.setEnabled(False);self.collect_button.setEnabled(False)
  self.resize_timer=QTimer(self);self.resize_timer.setSingleShot(True);self.resize_timer.timeout.connect(lambda:self.select(self.list.currentRow()))
  split.splitterMoved.connect(lambda *_:self.resize_timer.start(180))
  self.apply_theme()
 def apply_theme(self):
  p=palette(getattr(self.owner,'light',False));self.summary.setProperty('role','section')
  self.list.setObjectName('QuestionMap');self.list.setSpacing(3);self.detail.document().setDefaultFont(interface_font(16));self.detail.document().setDocumentMargin(20)
  self.detail.document().setDefaultStyleSheet('body{font-size:16px}h1{font-size:23px}h2{font-size:17px;margin-top:14px;margin-bottom:8px}p{line-height:150%}a{color:'+p['accent']+'}')
  if self.result:
   for position,item in enumerate(self.items):self.list.item(position).setIcon(self.status_icon(item))
   self.select(self.list.currentRow())
 def status_icon(self,item):
  from core import ASSETS
  names={'correct':('check','good'),'incorrect':('x','bad'),'partial':('triangle-alert','warn'),'uncertain':('circle-help','warn')}
  name,role=('triangle-alert','warn') if invalid_question(item) else names[item['verdict']]
  color=palette(getattr(self.owner,'light',False))[role]
  svg=(ASSETS/'marks'/f'{name}.svg').read_text('utf8').replace('#c43342',color)
  from re import sub
  svg=sub(r'\bstroke="#[0-9a-fA-F]{6}"',f'stroke="{color}"',svg)
  renderer=QSvgRenderer(QByteArray(svg.encode('utf8')));pixmap=QPixmap(36,36);pixmap.setDevicePixelRatio(2);pixmap.fill(Qt.transparent)
  painter=QPainter(pixmap);renderer.render(painter,QRectF(0,0,18,18));painter.end()
  return QIcon(pixmap)
 def challenge_current(self):
  row=self.list.currentRow()
  if row>=0 and self.result:self.owner.appeal_item(self.items[row]['id'])
 def current_action(self,kind):
  row=self.list.currentRow()
  if row<0 or not self.result or row>=len(self.items):return
  item=self.items[row]
  if kind=='page' and item.get('book_page'):
   from PySide6.QtCore import QUrl
   self.owner.report_link(QUrl(f'page:{item["book_page"]}'))
  elif kind=='collect':self.owner.collect_item(item['id'])
 def resizeEvent(self,event):
  super().resizeEvent(event)
  if hasattr(self,'overview'):
   self.overview.setDirection(QBoxLayout.LeftToRight if self.width()>=680 else QBoxLayout.TopToBottom)
  if hasattr(self,'resize_timer') and self.result:self.resize_timer.start(180)
 def set_report(self,rid,result):
  self.text_layout.cancel();self.original_layout.cancel();self.layout_key=None
  self.detail.clear();self.visible_layout=None;self.owner.report_html='';self.current_layout=None
  self.rid=rid;self.result=result;self.expanded.clear();self.localized.clear();self.list.blockSignals(True);self.list.clear();names={'correct':'✓','incorrect':'×','partial':'△','uncertain':'?'};self.items=sorted(result['items'],key=lambda i:({'incorrect':0,'partial':1,'uncertain':2,'correct':3}[i['verdict']],int(i['id'])));self.summary.setText(result['summary'])
  for item in self.items:
   number=str(item.get('number') or item['id']);row=QListWidgetItem(('第 '+number+' 题')+'  '+assessment_label(item));row.setIcon(self.status_icon(item));self.list.addItem(row)
  categories=(('correct','正确'),('incorrect','错误'),('partial','需完善'),('uncertain','待复核'))
  counts=[f'{label} {sum(i["verdict"]==kind and not invalid_question(i) for i in self.items)}' for kind,label in categories]
  invalid=sum(invalid_question(i) for i in self.items)
  if invalid:counts.append(f'试题有误 {invalid}')
  self.stats.setText('　 ·　 '.join(counts));self.appeal_button.setEnabled(bool(self.items))
  self.collect_button.setEnabled(bool(self.items));self.source_button.setEnabled(False)
  if result.get('selection_kind')=='ai_self_check':self.expanded={i['id'] for i in self.items if i['verdict']!='correct'}
  self.list.setCurrentRow(0);self.list.blockSignals(False);self.select(0)
 def select(self,n):
  if n<0 or not self.result or n>=len(self.items):return
  item=self.items[n]
  self.source_button.setEnabled(bool(item.get('book_page')))
  width=max(220,(self.detail.viewport().width()-32)//32*32)
  light=getattr(self.owner,'light',False)
  key=(item['id'],item['id'] in self.expanded,item['id'] in self.localized,light,width)
  if key==self.layout_key:return
  previous=self.layout_key
  self.layout_key=key
  layout=self.current_layout=ReportLayout(item,key[1],light,width,self.rid,key[2])
  self.layout_complete=False
  self.owner.report_html=''
  if previous is None or previous[:3]!=key[:3]:
   self.layout_original=None
   self.layout_text=layout.render(defer_math=True)
   self.show_layout(reset=previous is None or previous[0]!=key[0])
  def original(_cancelled,publish):
   try:publish(layout.original())
   except (OSError,ValueError):publish('')
  self.text_layout.submit(lambda cancelled,publish:publish(layout.render(cancelled=cancelled)),self.text_ready)
  self.original_layout.submit(original,self.original_ready)

 def text_ready(self,content):
  self.layout_text=content
  self.layout_complete=True
  self.show_layout()

 def original_ready(self,content):
  self.layout_original=content
  self.show_layout()

 def show_layout(self,reset=False):
  before,original,after=self.layout_text
  preview=self.layout_original or original
  if not preview:
   preview='<p>'+('正在加载原稿…' if self.layout_original is None else '该题没有可显示的原稿文件。')+'</p>'
  body=before+preview+after
  self.owner.report_html=body if self.layout_complete and self.layout_original is not None else ''
  bar=self.detail.verticalScrollBar();position=0 if reset else bar.value()
  if body!=getattr(self,'visible_layout',None):
   self.visible_layout=body
   self.detail.setHtml(body);bar.setValue(position)
 def link(self,url):
  if url.scheme()=='expand':
   iid=url.path();self.expanded.remove(iid) if iid in self.expanded else self.expanded.add(iid);self.select(self.list.currentRow())
  elif url.scheme()=='original':
   row=self.list.currentRow()
   if row<0:return
   key=self.items[row]['id']
   if key in self.localized:self.localized.remove(key)
   else:self.localized.add(key)
   self.select(row)
  else:self.owner.report_link(url)
