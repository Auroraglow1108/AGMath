import html,re,math
from functools import lru_cache
from PySide6.QtCore import QTimer,Qt,Signal
from PySide6.QtGui import QPainter,QColor,QTextDocument,QFont
from PySide6.QtWidgets import (QWidget,QPlainTextEdit,QPushButton,QHBoxLayout,QToolButton,
                             QMenu,QMessageBox,QInputDialog)

def chat_actions(new_chat,clear_chat,show_history,manage_memory=None):
 panel=QWidget();panel.setObjectName('ChatActions');row=QHBoxLayout(panel);row.setContentsMargins(0,0,0,0);row.setSpacing(4)
 for caption,action,tip in (
  ('新对话',new_chat,'保存当前对话，开启空白对话'),
  ('清屏',clear_chat,'清除当前对话及 AI 上下文')):
  button=QPushButton(caption);button.setMinimumHeight(32);button.setToolTip(tip)
  button.clicked.connect(action);row.addWidget(button)
 more=QToolButton();more.setText('⋯');more.setMinimumSize(32,32);more.setAccessibleName('更多对话操作')
 menu=QMenu(more);menu.addAction('对话记录',show_history)
 if manage_memory:menu.addAction('管理记忆',manage_memory)
 more.setMenu(menu);more.setPopupMode(QToolButton.InstantPopup);row.addWidget(more)
 return panel

def confirm_clear_chat(parent):
 return QMessageBox.question(parent,'清屏','永久清除当前对话和 AI 上下文？',
                             QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes

def pick_saved_chat(parent,kind,scope):
 from chat_sessions import history
 entries=history(kind,scope)
 if not entries:
  QMessageBox.information(parent,'对话记录','暂无历史对话。');return None
 labels=[f'{index} · {entry["title"]} · {entry["saved_at"]}' for index,entry in enumerate(entries,1)]
 chosen,accepted=QInputDialog.getItem(parent,'对话记录','选择要继续的对话',labels,0,False)
 return entries[labels.index(chosen)]['id'] if accepted else None
class ChatComposer(QPlainTextEdit):
 sendRequested=Signal()
 def keyPressEvent(self,event):
  if event.key() in (Qt.Key_Return,Qt.Key_Enter) and not (event.modifiers()&Qt.ShiftModifier):self.sendRequested.emit();event.accept();return
  super().keyPressEvent(event)
class PulseIndicator(QWidget):
 def __init__(self):
  super().__init__();self.setFixedSize(60,32);self.phase=0;self.timer=QTimer(self);self.timer.setInterval(40);self.timer.timeout.connect(self.tick)
 def tick(self):self.phase+=.14;self.update()
 def showEvent(self,e):
  from studio_style import motion_enabled
  if motion_enabled(self):self.timer.start()
  super().showEvent(e)
 def hideEvent(self,e):self.timer.stop();super().hideEvent(e)
 def paintEvent(self,e):
  painter=QPainter(self);painter.setRenderHint(QPainter.Antialiasing)
  for i in range(3):
   strength=(math.sin(self.phase-i*.8)+1)/2;color=QColor('#536b88' if getattr(self.window(),'light',False) else '#c2d5ed');color.setAlpha(int(60+195*strength));painter.setBrush(color);painter.setPen(Qt.NoPen);radius=3+strength*1.3;painter.drawEllipse(__import__('PySide6.QtCore',fromlist=['QPointF']).QPointF(12+i*17,16),radius,radius)
def readable_math(text):
 # Preserve complex expressions verbatim; improve only transparent scalar notation.
 def simplify(value):
  if '\\begin' in value or '\\frac' in value:return '\n```latex\n'+value.strip()+'\n```\n'
  value=re.sub(r'\\text\{([^{}]*)\}',r'\1',value);value=re.sub(r'\\boxed\{([^{}]*)\}',r'**\1**',value)
  replacements={'\\times':'×','\\cdot':'·','\\neq':'≠','\\leq':'≤','\\geq':'≥','\\in':'∈','\\mathbb R':'ℝ','\\det':'det','\\quad':'　','\\,' :' '}
  for a,b in replacements.items():value=value.replace(a,b)
  return value
 return re.sub(r'\\\[(.*?)\\\]|\\\((.*?)\\\)',lambda m:simplify(m.group(1) if m.group(1) is not None else m.group(2)),text,flags=re.S)
@lru_cache(maxsize=256)
def markdown_template(text):
 from math_render import segments,readable_input
 # Non-math code fences remain code. Old ```latex fences are typeset.
 protected={}
 def fence(match):
  if match.group(1).strip().lower() in ('latex','tex','math'):return '\\['+match.group(2).strip()+'\\]'
  token='AGCODEFENCE'+str(len(protected))+'TOKEN';protected[token]=match.group();return token
 text=re.sub(r'```([^\n]*)\n(.*?)```',fence,str(text),flags=re.S)
 formulas={};parts=[]
 for is_math,part,display in segments(readable_input(text)):
  if is_math:
   token='AGMATHTYPESET'+str(len(formulas))+'TOKEN';formulas[token]=('\\[' if display else '\\(')+part+('\\]' if display else '\\)');parts.append(token)
  else:parts.append(part)
 text=''.join(parts)
 for token,original in protected.items():text=text.replace(token,original)
 from studio_style import interface_font
 document=QTextDocument();document.setDefaultFont(interface_font(16));document.setMarkdown(text,QTextDocument.MarkdownDialectGitHub|QTextDocument.MarkdownNoHTML);body=document.toHtml();body=re.search(r'<body[^>]*>(.*)</body>',body,re.S).group(1)
 return body,formulas

def markdown(text,color='#d7dee8',width=580,*,defer_math=False,cancelled=None):
 from math_render import render_html
 body,formulas=markdown_template(str(text))
 for token,formula in formulas.items():
  rendered=render_html(formula,color,width,fragment=True,defer_math=defer_math,cancelled=cancelled)
  body=body.replace(token,rendered)
 return body
def messages_html(rows,pending=None,light=False,*,defer_math=False,cancelled=None):
 blocks=['<style>p{line-height:1.6;margin-top:8px;margin-bottom:8px}pre{background:#10151c;padding:12px;white-space:pre-wrap}code{font-family:Consolas;color:#c5d9f0}h1,h2,h3{font-size:17px}table{border-collapse:collapse}td{padding:7px}a{color:#adc9ec}</style>']
 if not rows and not pending:blocks.append('<p style="color:#9aa8b8">从一个具体问题开始。</p>')
 from user_profile import load
 nickname=html.escape(load()['name'] or '你')
 for row in rows+([{'role':'user','text':pending},{'role':'assistant','text':'正在结合教材思考…'}] if pending else []):
  if cancelled and cancelled():raise InterruptedError()
  user=row['role']=='user';name=nickname if user else 'AGMath';color=('#e7eef7' if user else '#ffffff') if light else ('#27374a' if user else '#1a2029');content=html.escape(row['text']).replace('\n','<br>') if user else markdown(row['text'],'#17202b' if light else '#d7dee8',defer_math=defer_math,cancelled=cancelled)
  blocks.append(f'<table width="100%" cellspacing="0" cellpadding="13" style="background:{color};margin:12px 0"><tr><td><p style="color:#b9cce3;font-size:12px"><b>{name}</b></p>{content}</td></tr></table><p style="font-size:3px"> </p>')
 output=''.join(blocks)
 if light:output=output.replace('#b9cce3','#425e80').replace('#adc9ec','#345d87').replace('#c5d9f0','#294c70').replace('#10151c','#eef2f7')
 return output
