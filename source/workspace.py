"""A focused canvas with optional split views and a reversible full-screen host."""
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QPushButton,QSplitter,QLabel,QButtonGroup,QSizePolicy
from fullscreen import FullscreenDialog
from studio_style import StudioComboBox, GlassSurface,fade_in

class FocusWorkspace(QWidget):
 def __init__(self,owner,panes,modes,default,ratios=None,compact_width=0,reader_tools=None,book_tools=None):
  super().__init__();self.owner=owner;self.panes=dict(panes);self.modes=dict(modes);self.dialog=None;self.ratios=ratios or {};self.split_sizes={};self.active_mode=None
  self.compact_width=compact_width;self.compact_panes={};self.effective=();self.compact_active=False;self.reader_tools=reader_tools;self.book_tools=book_tools
  v=QVBoxLayout(self);v.setContentsMargins(0,0,0,0);v.setSpacing(8)
  chrome=GlassSurface();toolbar=QVBoxLayout(chrome);toolbar.setContentsMargins(8,4,8,4);toolbar.setSpacing(6);v.addWidget(chrome)
  if book_tools:toolbar.addWidget(book_tools)
  bar=QHBoxLayout();bar.setSpacing(5);self.mode=StudioComboBox();self.mode.addItems(self.modes);self.mode.setMinimumHeight(38);self.mode.setAccessibleName('工作区视图');bar.addWidget(self.mode)
  self.switch=QWidget();switch_bar=QHBoxLayout(self.switch);switch_bar.setContentsMargins(0,0,0,0);switch_bar.setSpacing(3);self.switch_group=QButtonGroup(self)
  self.switch_buttons={}
  for key in self.panes:
   btn=QPushButton(key);btn.setCheckable(True);btn.setMinimumHeight(36);btn.clicked.connect(lambda checked,k=key:self.show_compact_pane(k));self.switch_group.addButton(btn);switch_bar.addWidget(btn);self.switch_buttons[key]=btn
  bar.addWidget(self.switch);self.switch.hide()
  self.shortcuts={}
  if book_tools:
   self.mode.hide()
   for name, target in [('目录','目录与教材'),('AI 问答','教材与 AI')]:
    btn=QPushButton(name);btn.setCheckable(True);btn.setMinimumHeight(36);btn.clicked.connect(lambda checked,t=target,k=name:self.toggle_pane(t,k));bar.addWidget(btn);self.shortcuts[name]=btn
  if reader_tools:bar.addWidget(reader_tools)
  bar.addStretch()
  from chat_style import PulseIndicator
  self.task_status=QWidget();task_row=QHBoxLayout(self.task_status);task_row.setContentsMargins(0,0,0,0)
  self.wait=PulseIndicator();task_row.addWidget(self.wait)
  self.stage=QLabel();self.stage.setTextFormat(Qt.PlainText);self.stage.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);task_row.addWidget(self.stage,1)
  self.stop=QPushButton('停止');self.stop.clicked.connect(owner.abort);task_row.addWidget(self.stop)
  self.watch=QTimer(self);self.watch.setInterval(250);self.watch.timeout.connect(self.sync);self.watch.start()
  self.expand=QPushButton('全屏');self.expand.setToolTip('全屏专注 · Esc 返回');self.expand.setMinimumHeight(38);self.expand.clicked.connect(self.toggle_full);bar.addWidget(self.expand);toolbar.addLayout(bar)
  toolbar.addWidget(self.task_status);self.task_status.hide()
  self.bar=bar;self.toolbar=toolbar;self.tools_in_bar=False;self.reader_in_bar=bool(reader_tools)
  self.splitter=QSplitter();self.splitter.setHandleWidth(8);self.splitter.setChildrenCollapsible(False)
  for widget in self.panes.values():self.splitter.addWidget(widget)
  v.addWidget(self.splitter,1);self.mode.currentTextChanged.connect(self.set_mode);self.choose(default)
 def choose(self,name):
  self.mode.setCurrentText(name);self.set_mode(name)
 def set_mode(self,name):
  if self.active_mode==name:return
  self.remember_split();self.active_mode=name;self.effective=();self.update_panes()
 def toggle_pane(self,target,name):
  if self.active_mode==target or self.active_mode==name:self.choose('教材');return
  key='AI' if name=='AI 问答' else name
  self.compact_panes[target]=key
  self.choose(target)
 def remember_split(self):
  if self.active_mode and len(self.effective)>1:self.split_sizes[self.active_mode]=self.splitter.sizes()
 def show_compact_pane(self,key):
  if key in self.modes.get(self.active_mode,()):
   self.compact_panes[self.active_mode]=key
   if self.compact_active:self.update_panes(animate=True)
 def update_panes(self,animate=False):
  name=self.active_mode;group=self.modes.get(name,())
  compact=bool(self.compact_width and self.width()<self.compact_width and len(group)>1)
  if compact:
   self.compact_panes.setdefault(name,'教材' if '教材' in group else group[0]);selected=(self.compact_panes[name],)
  else:selected=group
  if self.compact_active!=compact and compact:self.remember_split()
  self.compact_active=compact;self.switch.setVisible(compact)
  for key,btn in self.switch_buttons.items():btn.setVisible(key in group);btn.setChecked(key in selected)
  if self.reader_tools:self.reader_tools.setVisible('教材' in selected)
  if self.book_tools:
   for key,btn in self.shortcuts.items():btn.setChecked(('AI' if key=='AI 问答' else key) in group)
   self.reflow_tools()
  if selected==self.effective:return
  self.effective=selected
  for key,widget in self.panes.items():widget.setVisible(key in selected)
  weights=self.ratios.get(name,{})
  sizes=[int(weights.get(k,1)*1000) if k in selected else 0 for k in self.panes]
  if len(selected)>1:sizes=self.split_sizes.get(name) or sizes
  # QSplitter multiplies stretch by initial size; equal factors preserve 60:40.
  for key in self.panes:self.splitter.setStretchFactor(list(self.panes).index(key),1)
  self.splitter.setSizes(sizes)
  if animate:
   for key in selected:
    if key!='教材':fade_in(self.panes[key])
 def resizeEvent(self,event):
  super().resizeEvent(event)
  if getattr(self,'active_mode',None):self.update_panes()
 def reflow_tools(self):
  controls=[self.bar.itemAt(i).widget() for i in range(self.bar.count())]
  controls=[w for w in controls if w and w not in (self.book_tools,self.reader_tools) and not w.isHidden()]
  margins=self.toolbar.contentsMargins()
  available=self.width()-margins.left()-margins.right()
  spacing=self.bar.spacing()
  # Include the stretch separating navigation and the full-screen button.
  required=sum(w.minimumSizeHint().width() for w in controls)+len(controls)*spacing
  reader_width=0 if self.reader_tools.isHidden() else self.reader_tools.minimumSizeHint().width()+spacing
  reader_inline=required+reader_width<=available
  book_inline=self.width()>=1060 and required+reader_width+self.book_tools.minimumSizeHint().width()+spacing<=available
  if book_inline!=self.tools_in_bar:
   if book_inline:self.toolbar.removeWidget(self.book_tools);self.bar.insertWidget(0,self.book_tools,1)
   else:self.bar.removeWidget(self.book_tools);self.toolbar.insertWidget(0,self.book_tools)
   self.tools_in_bar=book_inline
  if reader_inline!=self.reader_in_bar:
   if reader_inline:
    self.toolbar.removeWidget(self.reader_tools);self.bar.insertWidget(self.bar.indexOf(self.expand)-1,self.reader_tools)
   else:
    self.bar.removeWidget(self.reader_tools);self.toolbar.insertWidget(self.toolbar.indexOf(self.task_status),self.reader_tools)
   self.reader_in_bar=reader_inline
 def toggle_full(self):
  if self.dialog:self.dialog.close();return
  self.original_parent=self.parentWidget();self.original_layout=self.original_parent.layout()
  self.placeholder=QWidget();self.original_layout.replaceWidget(self,self.placeholder)
  dialog=FullscreenDialog(self.owner,Qt.Window|Qt.FramelessWindowHint);dialog.setWindowTitle('AGMath · 专注');dialog.setModal(True);dialog.setScreen(self.owner.screen())
  self.dialog=dialog;v=QVBoxLayout(dialog);v.setContentsMargins(12,8,12,8);v.addWidget(self)
  dialog.finished.connect(self.restore);self.expand.setText('退出全屏');dialog.showFullScreen()
 def sync(self):
  active=bool(self.dialog and getattr(self.owner,'busy',False))
  self.task_status.setVisible(active)
  if active:
   message=self.owner.status.text();self.stage.setText(message);self.stage.setToolTip(message)
 def restore(self,*_):
  if not self.dialog:return
  dialog=self.dialog;self.dialog=None;dialog.layout().removeWidget(self)
  self.setParent(self.original_parent);self.original_layout.replaceWidget(self.placeholder,self)
  self.placeholder.deleteLater();self.expand.setText('全屏');self.sync();self.show();dialog.deleteLater()
