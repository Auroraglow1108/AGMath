import studio_paths
import html,json,sys,threading,traceback
if __name__=='__main__' and '--studio-render-worker' in sys.argv:
 from studio_render_worker import main as render_worker
 render_worker();sys.exit(0)
from pathlib import Path
from PySide6.QtCore import Qt,Signal,QObject,QThreadPool,QRunnable,QTimer,QUrl,QSignalBlocker
from PySide6.QtGui import QFont,QFontDatabase,QPixmap,QIcon
from PySide6.QtWidgets import *
from core import *
from chat_style import PulseIndicator,messages_html,ChatComposer,chat_actions,confirm_clear_chat,pick_saved_chat
import chat_sessions
from conversation import context_and_memory,remember_exchange
from studio_style import StudioComboBox, StudioCanvas, StudioTabs, apply_widget_palette, install_fonts, interface_font, label_role, section_panel, shrink_combo, style_sheet
class QPdfDocument(QObject):
 def __init__(self,parent=None):super().__init__(parent);self.path=None
 def load(self,path):self.path=path
 def close(self):self.path=None
class QPdfView(QScrollArea):
 class ZoomMode:FitToWidth=1
 class PageMode:MultiPage=1
 def __init__(self):
  super().__init__();self.document=None;self.current=1;self.image=QLabel();self.image.setAlignment(Qt.AlignTop|Qt.AlignHCenter);self.setWidget(self.image);self.setWidgetResizable(True);self.setAlignment(Qt.AlignCenter)
 def setDocument(self,doc):self.document=doc
 def setPageMode(self,mode):pass
 def setZoomMode(self,mode):self.refresh()
 def pageNavigator(self):return self
 def jump(self,page,*args):self.current=page+1;self.refresh()
 def refresh(self):
  if not self.document or not self.document.path:return
  try:
   pix=QPixmap();pix.loadFromData(png_page(self.document.path,self.current,2));self.image.setPixmap(pix.scaledToWidth(max(250,self.viewport().width()-26),Qt.SmoothTransformation));self.verticalScrollBar().setValue(0)
  except Exception:pass
 def resizeEvent(self,event):super().resizeEvent(event);self.refresh()
class Signals(QObject):
 done=Signal(object);error=Signal(str);progress=Signal(str)
 preview=Signal(object)
class Task(QRunnable):
 def __init__(self,fn):super().__init__();self.fn=fn;self.signals=Signals()
 def run(self):
  self.stage=''
  def progress(message):
   self.stage=message
   try:self.signals.progress.emit(message)
   except RuntimeError:pass
  try:
   value=self.fn(progress)
   try:self.signals.done.emit(value)
   except RuntimeError:pass
  except Exception as e:
   from studio_errors import explain,record
   record(e,self.stage)
   try:self.signals.error.emit(explain(e))
   except RuntimeError:pass
def button(text,fn,primary=False):
 b=QPushButton(text);b.setMinimumHeight(44);b.setCursor(Qt.PointingHandCursor);b.setProperty('primary',primary);b.clicked.connect(fn);return b
def label(text,size=14):
 l=QLabel(text);l.setWordWrap(True);return label_role(l,'title' if size>=21 else 'section' if size>=16 else 'quiet' if size<=11 else 'body')
class Window(QMainWindow):
 def __init__(self):
  super().__init__();install_fonts();QApplication.instance().setFont(interface_font());QFontDatabase.addApplicationFont(str(ASSETS/'LXGWWenKai-Regular.ttf'));self.setWindowTitle('AGMath · 数学分析学习工作台');available=QApplication.primaryScreen().availableGeometry();self.resize(min(1350,available.width()-24),min(900,available.height()-48));self.setMinimumSize(min(600,available.width()-24),min(520,available.height()-48))
  self.light=(ROOT/'data/appearance.json').exists() and json.loads((ROOT/'data/appearance.json').read_text('utf8')).get('light',False)
  self.bid=None;self.paths=[];self.rid=None;self.result=None;self.busy=False;self.cancel=threading.Event();self.token=0;self.tasks=[]
  self.directory_queue=None;self.directory_task=None;self.directory_book=None;self.directory_errors={}
  self.directory_cancel=threading.Event();self.directory_preview_rows=[]
  self.chat_report=None;self.discussion_drafts={}
  self.setWindowIcon(QIcon(str(ASSETS/'icon.ico')));self.build();self.reload_books();self.theme();self.queue_welcome()
  from profile_sync import ProfileSync
  self.profile_sync=ProfileSync(self)
  self.profile_sync.deferred.connect(self.profile_deferred)
 def build(self):
  outer=StudioCanvas();outer.setObjectName('StudioShell');self.setCentralWidget(outer)
  self.shell_layout=QVBoxLayout(outer);layout=self.shell_layout;layout.setContentsMargins(20,12,20,10);layout.setSpacing(9)
  top=QHBoxLayout();top.setSpacing(8);brand_icon=QLabel();brand_icon.setPixmap(self.windowIcon().pixmap(30,30));top.addWidget(brand_icon)
  brand=QLabel('AGMath');brand.setObjectName('StudioBrand');top.addWidget(brand);top.addStretch()
  self.compact_nav=StudioComboBox();self.compact_nav.setAccessibleName('切换页面');self.compact_nav.setMinimumHeight(38);self.compact_nav.hide();top.addWidget(self.compact_nav)
  from user_profile import load as load_profile
  self.profile_button=button(load_profile()['name'] or '个人资料',lambda:self.profile_settings());self.profile_button.setMaximumWidth(170);self.profile_button.setMinimumHeight(38);top.addWidget(self.profile_button)
  self.ai_entry=button('AI 接入',self.settings);self.ai_entry.setMinimumHeight(38);top.addWidget(self.ai_entry);layout.addLayout(top)
  self.tabs=StudioTabs();self.tabs.setObjectName('StudioTabs');self.tabs.setDocumentMode(True);self.tabs.tabBar().setDrawBase(False)
  self.page_scroll=QScrollArea();self.page_scroll.setObjectName('PageScroll');self.page_scroll.setWidgetResizable(True);self.page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);self.page_scroll.setFrameShape(QFrame.NoFrame);self.page_scroll.setWidget(self.tabs);self.page_scroll.viewport().setAutoFillBackground(False);self.workspace_row=QHBoxLayout();self.workspace_row.setSpacing(15);self.workspace_row.addWidget(self.page_scroll,1);layout.addLayout(self.workspace_row,1);self.pending_question=None
  library=QWidget();self.library_tab=library;self.tabs.addTab(library,'教材');ll=QVBoxLayout(library);ll.setContentsMargins(0,6,0,0);ll.setSpacing(8);book_tools=QWidget();bar=QHBoxLayout(book_tools);bar.setContentsMargins(0,0,0,0);bar.setSpacing(6)
  self.books_box=StudioComboBox();shrink_combo(self.books_box);self.books_box.setAccessibleName('当前教材');self.books_box.setMinimumHeight(38);self.books_box.setMinimumWidth(128);self.books_box.setMaximumWidth(310);self.books_box.currentIndexChanged.connect(self.select_book);bar.addWidget(self.books_box,1)
  tools=button('教材工具',lambda:None);tools.setMinimumHeight(38);menu=QMenu(tools);menu.addAction('导入教材 PDF',self.import_book);menu.addSeparator();menu.addAction('识别扫描页',self.recognize_pages);menu.addAction('重建目录',self.rebuild_directory);menu.addAction('校正习题',self.edit_exercise_index);menu.addSeparator();menu.addAction('删除当前教材',self.delete_textbook);menu.addAction('恢复已删除教材',self.restore_textbook);tools.setMenu(menu);bar.addWidget(tools);self.reader_chapter=label_role(QLabel(),'quiet');self.reader_chapter.setMinimumWidth(0);self.reader_chapter.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);bar.addWidget(self.reader_chapter,1)
  self.book_status=label('导入一本教材，建立章节、习题和原页索引。',11);self.book_status.hide()
  split=QSplitter();left=QWidget();lv=QVBoxLayout(left);lv.setContentsMargins(0,0,12,0);lv.addWidget(label('章节目录',16));self.toc_empty=label('未识别到目录，可按 PDF 页码阅读。',11);self.toc_empty.hide();lv.addWidget(self.toc_empty);self.toc=QListWidget();self.toc.itemClicked.connect(self.goto_item);lv.addWidget(self.toc,2);lv.addWidget(label('课后习题索引',15));self.exercises=QListWidget();self.exercises.itemClicked.connect(self.goto_item);lv.addWidget(self.exercises,1);split.addWidget(left)
  reader=QWidget();rv=QVBoxLayout(reader);rv.setContentsMargins(0,0,0,0);rv.setSpacing(5)
  reader_tools=QWidget();controls=QHBoxLayout(reader_tools);controls.setContentsMargins(0,0,0,0);controls.setSpacing(4)
  previous=QPushButton('‹');previous.setToolTip('上一页');previous.setAccessibleName('上一页');previous.clicked.connect(lambda:self.jump(-1));previous.setFixedSize(34,36);controls.addWidget(previous)
  self.page_number=QSpinBox();self.page_number.setPrefix('PDF ');self.page_number.setAccessibleName('PDF 页码');self.page_number.setFixedSize(108,36);self.page_number.setMinimum(1);self.page_number.setKeyboardTracking(False);self.page_number.valueChanged.connect(self.jump_to);controls.addWidget(self.page_number)
  following=QPushButton('›');following.setToolTip('下一页');following.setAccessibleName('下一页');following.clicked.connect(lambda:self.jump(1));following.setFixedSize(34,36);controls.addWidget(following);self.reader_zoom=StudioComboBox();self.reader_zoom.setAccessibleName('阅读缩放');self.reader_zoom.setFixedHeight(36)
  for caption,key in [('阅读宽度','reading'),('适合窗口宽度','width'),('整页','page')]:self.reader_zoom.addItem(caption,key)
  controls.addWidget(self.reader_zoom)
  self.pdf=QPdfDocument(self);self.reader=QPdfView();self.reader.setDocument(self.pdf)
  from studio_reader import ContinuousReader
  from studio_ui import ReadingChat
  self.continuous=ContinuousReader();self.continuous.pageChanged.connect(self.on_read_page);self.reader_zoom.currentIndexChanged.connect(lambda:self.continuous.set_zoom_mode(self.reader_zoom.currentData()));rv.addWidget(self.continuous,1)
  progress_dock=QFrame();progress_dock.setObjectName('ReadingProgressDock');dock=QHBoxLayout(progress_dock);dock.setContentsMargins(12,4,12,4);dock.setSpacing(13)
  self.printed_page=label('PDF 页码',11);self.printed_page.setWordWrap(False);dock.addWidget(self.printed_page)
  self.read_slider=QSlider(Qt.Horizontal);self.read_slider.setRange(1,1);self.read_slider.setTracking(False);self.read_slider.setToolTip('拖动查看页码，松开跳转');self.read_slider.setAccessibleName('教材阅读进度')
  self.read_slider.valueChanged.connect(self.page_number.setValue);self.read_slider.sliderMoved.connect(self.show_reading_page);self.read_slider.sliderReleased.connect(lambda:self.show_reading_page(self.read_slider.sliderPosition()))
  dock.addWidget(self.read_slider,1);rv.addWidget(progress_dock)
  menu.addSeparator();menu.addAction('本页出题',self.from_reading);menu.addAction('本章出题',lambda:self.from_reading(True))
  split.addWidget(reader);self.read_chat=ReadingChat(self);split.addWidget(self.read_chat);from workspace import FocusWorkspace
  self.read_workspace=FocusWorkspace(self,[('目录',left),('教材',reader),('AI',self.read_chat)],[('教材',('教材',)),('目录',('目录',)),('AI 问答',('AI',)),('目录与教材',('目录','教材')),('教材与 AI',('教材','AI'))],'教材',ratios={'教材与 AI':{'教材':6,'AI':4}},compact_width=860,reader_tools=reader_tools,book_tools=book_tools);ll.addWidget(self.read_workspace,1);split.deleteLater()
  self.read_save=QTimer(self);self.read_save.setSingleShot(True);self.read_save.setInterval(350);self.read_save.timeout.connect(self.save_reading);self.read_pending=None
  self.build_homework()
  report=QWidget();self.report_tab=report;self.tabs.addTab(report,'批改与讨论');r=QVBoxLayout(report);rb=QHBoxLayout();self.history=StudioComboBox();shrink_combo(self.history);self.history.setMinimumHeight(40);self.history.activated.connect(self.load_history);rb.addWidget(self.history,1);rb.addWidget(button('勾选收集错题',lambda:self.notebook.pick_current()));rb.addWidget(button('成绩单 PDF',self.export_scorecard));r.addLayout(rb)
  rs=QSplitter();from report_panel import ReportPanel
  self.report_panel=ReportPanel(self);self.report_view=self.report_panel.detail;rs.addWidget(self.report_panel)
  chat=QWidget();cv=QVBoxLayout(chat);memorybar=QHBoxLayout();memorybar.addWidget(label('讨论',19),1)
  self.discussion_actions=chat_actions(lambda:self.change_discussion(archive=True),self.clear_discussion,self.saved_discussions,self.memory_settings)
  self.discussion_actions.setEnabled(False);memorybar.addWidget(self.discussion_actions);cv.addLayout(memorybar)
  self.chat_view=QTextBrowser();self.chat_view.setMinimumWidth(255);self.chat_view.document().setDefaultStyleSheet('body{font-family:"Microsoft YaHei UI","Inter Variable Text","Segoe UI";font-size:16px} p{line-height:160%;margin-bottom:12px} pre{font-family:Consolas}');cv.addWidget(self.chat_view,1)
  self.question=ChatComposer();self.question.sendRequested.connect(self.ask);self.question.setPlaceholderText('继续提问…');self.question.setMaximumHeight(125);self.question.setMinimumHeight(90);cv.addWidget(self.question)
  self.send_button=button('发送  ↑',self.ask,True);cv.addWidget(self.send_button);rs.addWidget(chat);from workspace import FocusWorkspace;self.review_workspace=FocusWorkspace(self,[('批改',self.report_panel),('讨论',chat)],[('批改',('批改',)),('AI 讨论',('讨论',)),('批改与讨论',('批改','讨论'))],'批改',compact_width=840);r.addWidget(self.review_workspace,1);rs.deleteLater();self.reload_history();self.records_page();from help_page import HelpPage;self.help_page=HelpPage(self);self.tabs.addTab(self.help_page,'使用指南');from studio_ui import Shelf,ExamPage;self.shelf=Shelf(self);self.tabs.insertTab(0,self.shelf,'书架');self.exam_page=ExamPage(self);self.tabs.addTab(self.exam_page,'自检与考试');self.tabs.setCurrentWidget(self.shelf);self.tabs.currentChanged.connect(self.tab_changed)
  self.tabs.fitted_pages=(self.shelf,self.library_tab,self.work_tab,self.report_tab,self.notebook,self.help_page)
  self.compact_nav.addItems([self.tabs.tabText(i) for i in range(self.tabs.count())]);self.compact_nav.currentIndexChanged.connect(self.tabs.setCurrentIndex);self.tabs.currentChanged.connect(self.compact_nav.setCurrentIndex)
  from studio_rail import StudioRail
  self.rail=StudioRail(self,self.tabs);self.workspace_row.insertWidget(0,self.rail);self.tabs.tabBar().hide();self.adapt_navigation()
  bottom=QHBoxLayout();self.status=label_role(QLabel('准备就绪'),'quiet');self.status.setWordWrap(True);self.status.setMinimumWidth(0);bottom.addWidget(self.status,1);self.progress=PulseIndicator();self.progress.hide();bottom.addWidget(self.progress);self.stop=button('停止当前任务',self.abort);self.stop.hide();bottom.addWidget(self.stop);layout.addLayout(bottom)
 def build_homework(self):
  from homework_ui import HomeworkDrop,HomeworkPage
  self.work_tab=work=HomeworkPage();self.tabs.addTab(work,'提交作业')
  scope=work.range_layout
  fields=QHBoxLayout();fields.setSpacing(8);scope.addLayout(fields)
  self.work_books=StudioComboBox();shrink_combo(self.work_books);self.work_books.setAccessibleName('作业教材')
  self.work_books.setPlaceholderText('选择作业教材');self.work_books.setMinimumHeight(42)
  self.work_books.currentIndexChanged.connect(self.select_work_book);fields.addWidget(self.work_books,1)
  self.selection_mode=StudioComboBox();self.selection_mode.addItems(['按习题章节','按 PDF 页码']);self.selection_mode.setMinimumHeight(42)
  self.selection_mode.setAccessibleName('检索原题方式')
  self.selection_mode.currentIndexChanged.connect(self.selection_mode_changed);fields.addWidget(self.selection_mode)
  self.chapter_search=QLineEdit();self.chapter_search.setClearButtonEnabled(True)
  self.chapter_search.setPlaceholderText('搜索习题章节');self.chapter_search.setAccessibleName('搜索习题章节')
  self.chapter_search.textChanged.connect(self.filter_assignment_chapters);scope.addWidget(self.chapter_search)
  self.chapter_list=QListWidget();self.chapter_list.setObjectName('HomeworkChapters');self.chapter_list.setAccessibleName('习题章节')
  self.chapter_list.setSelectionMode(QAbstractItemView.MultiSelection);self.chapter_list.setMinimumHeight(156);self.chapter_list.setMaximumHeight(275)
  self.chapter_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
  self.chapter_list.itemSelectionChanged.connect(self.update_page_selection);self.chapter_list.itemDoubleClicked.connect(self.preview_exercise)
  scope.addWidget(self.chapter_list,1)
  self.work_selection_hint=label('',11);scope.addWidget(self.work_selection_hint)
  self.page_range_panel=QWidget();pv=QVBoxLayout(self.page_range_panel);pv.setContentsMargins(0,0,0,0)
  pv.addWidget(label('使用阅读器显示的 PDF 页码，封面也计入。',11))
  self.page_ranges=QLineEdit();self.page_ranges.setMinimumHeight(43);self.page_ranges.setPlaceholderText('例如 37-40，45，52-54')
  self.page_ranges.setAccessibleName('原题 PDF 页码');self.page_ranges.textChanged.connect(self.update_page_selection);pv.addWidget(self.page_ranges)
  self.page_selection_status=label('',11);pv.addWidget(self.page_selection_status)
  self.preview_scope=button('查看教材原页',self.preview_page_selection);pv.addWidget(self.preview_scope,0,Qt.AlignLeft)
  scope.addWidget(self.page_range_panel);self.page_range_panel.hide()
  scope.addStretch()
  drop=HomeworkDrop(button('选择 PDF / 图片',self.add_files));drop.filesDropped.connect(self.append_assignment_files)
  intake=work.files_layout;intake.addWidget(drop)
  self.work_file_count=label('尚未添加文件',11);intake.addWidget(self.work_file_count)
  self.file_list=QListWidget();self.file_list.setObjectName('HomeworkFiles');self.file_list.setAccessibleName('待批改文件')
  self.file_list.setMaximumHeight(175);self.file_list.setMinimumHeight(95);self.file_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);intake.addWidget(self.file_list)
  controls=QHBoxLayout();self.remove_assignment=button('移除所选',self.remove_assignment_file)
  self.clear_assignment=button('清空文件',self.clear_files)
  self.remove_assignment.setEnabled(False);self.clear_assignment.setEnabled(False)
  controls.addWidget(self.remove_assignment);controls.addWidget(self.clear_assignment);controls.addStretch()
  intake.addLayout(controls);intake.addStretch()
  self.file_list.currentRowChanged.connect(lambda row:self.remove_assignment.setEnabled(row>=0))
  self.file_list.hide();self.remove_assignment.hide();self.clear_assignment.hide()
  self.submit_hint=label('',11);work.actions.addWidget(self.submit_hint,1)
  self.submit_button=button('开始识题与批改',self.submit,True);self.submit_button.setEnabled(False);work.actions.addWidget(self.submit_button)

 def filter_assignment_chapters(self,*_):
  query=self.chapter_search.text().strip().casefold()
  for index in range(self.chapter_list.count()):
   item=self.chapter_list.item(index);item.setHidden(query not in item.text().casefold())
  self.update_page_selection()

 def selected_assignment_chapters(self):
  return [self.chapter_list.item(index) for index in range(self.chapter_list.count())
          if self.chapter_list.item(index).isSelected()]

 def records_page(self):
  from study_records import NotebookPage, StudyHub
  self.records=StudyHub(self);self.tabs.addTab(self.records,'学习记录')
  self.notebook=NotebookPage(self);self.tabs.addTab(self.notebook,'错题本')
 def refresh_notebook(self):
  self.notebook.reload()
 def knowledge_page(self):
  page=QWidget();self.tabs.addTab(page,'04  参考知识库');v=QVBoxLayout(page);v.addWidget(label('可追溯的参考，优先你自己的教材。',22));v.addWidget(label('来自作者与大学团队的公开教材；分块检索后提供给AI，不代表重新训练模型。',11));search=QLineEdit();search.setPlaceholderText('搜索矩阵、行列式、向量、信号、算法…');v.addWidget(search);text=QTextBrowser();text.setOpenExternalLinks(True);v.addWidget(text,1)
  def update():
   rows=retrieve_reference(search.text() or '矩阵 信号 程序',10);text.setHtml('<h2>来源与规范</h2>'+''.join('<h3>'+html.escape(r['locator'])+'</h3><p><a href="'+html.escape(r['source'],quote=True)+'">'+html.escape(r['source'])+'</a></p><p>'+html.escape(r['text'][:1100]).replace('\n','<br>')+'</p>' for r in rows))
  search.returnPressed.connect(update);v.addWidget(button('检索知识库',update));update()
 def resizeEvent(self,event):
  super().resizeEvent(event)
  if hasattr(self,'compact_nav'):self.adapt_navigation()
 def adapt_navigation(self):
  rail_height=self.rail.minimumSizeHint().height()+94 if hasattr(self,'rail') else 540
  compact=self.width()<1000 or self.height()<max(540,rail_height)
  self.compact_nav.setVisible(compact)
  if hasattr(self,'rail'):self.rail.setVisible(not compact);self.ai_entry.setVisible(compact)
  inset=12 if compact else 20
  self.shell_layout.setContentsMargins(inset,12,inset,10)
  self.tabs.updateGeometry()
 def theme(self):
  preferences=ROOT/'data/appearance.json';prefs=json.loads(preferences.read_text('utf8')) if preferences.exists() else {}
  self.light=bool(prefs.get('light',False));self.setProperty('reduceMotion',bool(prefs.get('reduce_motion',False)))
  apply_widget_palette(self.light)
  self.setStyleSheet(style_sheet(self.light))
  if hasattr(self,'rail'):self.rail.apply_theme(self.light)
  if hasattr(self,'profile_button'):
   from profile_ui import update_button
   from user_profile import load
   update_button(self,load())
  if hasattr(self,'shelf'):self.shelf.update();self.shelf.content.update()
  if hasattr(self,'notebook'):self.notebook.apply_palette(self.light)
  if hasattr(self,'exam_page'):self.exam_page.apply_theme(self.light)
  if hasattr(self,'read_chat'):self.read_chat.apply_theme(self.light)
  if hasattr(self,'report_panel'):self.report_panel.apply_theme()
  if hasattr(self,'continuous'):self.continuous.viewport().update()
 def note(self,text):QMessageBox.information(self,'AGMath',text)
 def export_on_e(self,path):
  if not path:return False
  return True
 def run_task(self,fn,done):
  if self.busy:self.note('请先等待任务完成或停止当前任务。');return
  self.busy=True;self.cancel=threading.Event();self.token+=1;token=self.token;self.progress.show();self.stop.show();event=self.cancel;task=Task(lambda progress:fn(progress,event));self.tasks.append(task)
  def finish(value,error=False):
   self.tasks.remove(task)
   if token!=self.token:return
   self.busy=False;self.progress.hide();self.stop.hide();self.send_button.setEnabled(True);self.send_button.setText('发送  ↑');self.pending_question=None;self.load_chat() if self.rid else None;self.status.setText('已完成' if not error else '任务未完成，原文件保留')
   if error:self.note(value)
   else:
    try:done(value)
    except Exception as e:self.note(str(e))
   self.next_directory_repair()
  task.signals.progress.connect(lambda t:self.status.setText(t) if token==self.token else None);task.signals.done.connect(lambda v:finish(v));task.signals.error.connect(lambda e:finish(e,True));QThreadPool.globalInstance().start(task)
 def abort(self):
  self.cancel.set();self.token+=1;self.busy=False;self.progress.hide();self.stop.hide();self.pending_question=None;self.send_button.setEnabled(True);self.send_button.setText('发送  ↑');self.load_chat() if self.rid else None;self.status.setText('已请求停止；晚到结果不显示。网络连接最迟在超时后释放。')
  self.next_directory_repair()
 def import_book(self):
  path,_=QFileDialog.getOpenFileName(self,'导入教材','','教材 PDF (*.pdf)')
  if not path:return
  from book_index import directory_missing
  def review(prepared):
   if directory_missing(prepared[3]) and not self.continue_without_directory(prepared[2],'继续导入'):
    self.status.setText('已取消导入');return
   self.run_task(lambda _progress,event:save_book(prepared,event),lambda bid:self.open_studio_page(bid,None))
  self.run_task(lambda progress,event:prepare_book(path,progress,event),review)
 def continue_without_directory(self,title,action):
  box=QMessageBox(QMessageBox.Information,'未识别到目录',f'《{title}》未识别到可靠的章节目录。可以按 PDF 页码阅读和提交作业。',parent=self)
  box.setTextFormat(Qt.PlainText)
  proceed=box.addButton(action,QMessageBox.AcceptRole)
  reject=box.addButton('取消' if action=='继续导入' else '返回书架',QMessageBox.RejectRole)
  box.setDefaultButton(proceed);box.setEscapeButton(reject);box.exec()
  return box.clickedButton()==proceed
 def delete_textbook(self):
  if self.busy:self.note('请先等待或停止当前任务，再删除教材。');return
  selected_bid=self.books_box.currentData()
  if not selected_bid:self.note('请先选择一本教材。');return
  current=book(selected_bid)
  if current.get('archived'):self.note('这本教材已删除，当前仅用于查看历史引用。');return
  answer=QMessageBox.question(self,'删除教材','要从教材列表删除《'+current['title']+'》吗？\n\n这本教材将不再出现在新作业选择中。\n已批改记录、错题本和历史原题引用仍会保留。\n不会删除桌面原文件，可从“删除教材”菜单中恢复。',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)
  if answer!=QMessageBox.Yes:return
  archive_book(current['id']);self.pdf.close();self.bid=None;self.reload_books();self.records.reload();self.note('教材已删除；历史记录和错题本已保留。')
 def restore_textbook(self):
  if self.busy:self.note('请先等待或停止当前任务。');return
  rows=[row for row in books(include_archived=True) if row.get('archived')]
  if not rows:self.note('目前没有已删除的教材。');return
  labels=[str(n+1)+'. '+row['title'] for n,row in enumerate(rows)];choice,ok=QInputDialog.getItem(self,'恢复教材','选择要恢复的教材',labels,0,False)
  if ok:
   selected=rows[labels.index(choice)];archive_book(selected['id'],False);self.reload_books(selected['id']);self.records.reload()
 def reload_books(self,bid=None):
  current=bid or self.bid;available=books()
  if current is None and available:
   active={b['id'] for b in available}
   with connection() as db:
    db.execute('CREATE TABLE IF NOT EXISTS studio_positions(book TEXT PRIMARY KEY,page INTEGER)')
    current=next((r[0] for r in db.execute('SELECT book FROM studio_positions ORDER BY rowid DESC') if r[0] in active),None)
  self.books_box.blockSignals(True);self.books_box.clear()
  for b in available:self.books_box.addItem(b['title'],b['id'])
  if bid and self.books_box.findData(bid)<0:
   historical=book(bid);self.books_box.addItem(historical['title']+'（已删除 · 历史引用）',bid)
  self.books_box.blockSignals(False);n=self.books_box.findData(current)
  if n>=0:self.books_box.setCurrentIndex(n)
  with QSignalBlocker(self.work_books):
   self.work_books.clear()
   for b in available:self.work_books.addItem(b['title'],b['id'])
   self.work_books.setCurrentIndex(self.work_books.findData(self.books_box.currentData()))
  self.select_book()
  self.shelf.refresh();self.exam_page.refresh()
 def select_work_book(self,*_):
  selected=self.work_books.currentData()
  if selected is not None and selected!=self.books_box.currentData():
   self.books_box.setCurrentIndex(self.books_box.findData(selected))
 def select_book(self,*args):
  self.save_reading();bid=self.books_box.currentData()
  same_book=(self.bid==bid)
  previous={item.data(Qt.UserRole+1) for item in self.selected_assignment_chapters()} if same_book else set()
  with QSignalBlocker(self.work_books):self.work_books.setCurrentIndex(self.work_books.findData(bid))
  if not bid:
   self.continuous.load(None);self.read_chat.set_context(None,1);self.bid=None;self.pdf.close();self.reader.image.clear();self.toc.clear();self.toc_empty.hide();self.exercises.clear();self.chapter_list.clear();self.submit_button.setEnabled(False);self.page_ranges.clear();self.book_status.setText('暂无教材，请导入教材，或从“删除教材”菜单恢复。');self.selection_mode_changed();return
  self.bid=bid
  if not same_book:
   self.page_ranges.clear()
   with QSignalBlocker(self.chapter_search):self.chapter_search.clear()
  b=book(bid);index=index_of(b);self.pdf.close();self.pdf.load(b['path']);self.read_book=b;self.read_index=index
  with QSignalBlocker(self.page_number),QSignalBlocker(self.read_slider):self.page_number.setRange(1,b['pages']);self.read_slider.setRange(1,b['pages'])
  saved=self.reading_position(bid);self.continuous.load(b['path'],saved);self.on_read_page(saved)
  if (self.directory_queue is not None and bid!=self.directory_book and bid not in self.directory_errors
      and directory_needs_repair(bid,index)):self.directory_queue[bid]=None
  self.show_directory(b,index,previous)
  self.next_directory_repair()
 def show_directory(self,b,index,previous):
  from book_index import directory_missing,directory_rows
  self.toc.clear();self.exercises.clear();self.chapter_list.clear()
  bid=b['id'];rows=directory_rows(index)
  message=self.directory_errors.get(bid,'')
  if not message and (self.directory_book==bid or self.directory_queue is not None and bid in self.directory_queue):
   message='正在识别章节目录…' if self.directory_book==bid else '等待识别章节目录…'
  if not message and directory_missing(index):message='未识别到章节目录，可按 PDF 页码阅读。'
  self.toc_empty.setText(message);self.toc_empty.setVisible(bool(message))
  for row in rows:
   self.toc.addItem(self.item(row))
  if self.directory_book==bid and self.directory_preview_rows:self.display_directory_preview()
  entries=exercise_entries(b)
  for row in entries:
   self.exercises.addItem(self.item(row));prefix='第'+str(row.get('chapter'))+'章 · ' if row.get('chapter') and not row['title'].startswith('第') else '';item=QListWidgetItem(prefix+row['title']+f'  · PDF {row["page"]}–{row["end_page"]}');item.setData(Qt.UserRole,row['page']);item.setData(Qt.UserRole+1,row['id']);item.setToolTip('仅使用这个习题页段匹配原题；双击查看。');self.chapter_list.addItem(item);item.setSelected(row['id'] in previous)
  self.selection_mode_changed();self.filter_assignment_chapters()
  self.book_status.setText(f'{b["pages"]} 页 · {len(rows)} 个目录项 · {len(entries)} 处习题入口 · {index["scanned"]} 页可能为扫描页（尚未建立可检索文字）')
 def start_directory_updates(self):
  self.directory_queue=dict.fromkeys(pending_directory_repairs())
  self.next_directory_repair()
 def next_directory_repair(self):
  if self.directory_task is not None or not self.directory_queue or self.busy:return
  bid=self.bid if self.bid in self.directory_queue else next(iter(self.directory_queue))
  del self.directory_queue[bid];self.directory_book=bid
  task=Task(lambda progress:rebuild_book_index(bid,progress,self.directory_cancel,preview=task.signals.preview.emit,automatic=True))
  self.directory_task=task;self.directory_progress('正在识别章节目录…')
  task.signals.progress.connect(self.directory_progress,Qt.QueuedConnection)
  task.signals.preview.connect(self.directory_preview,Qt.QueuedConnection)
  task.signals.done.connect(self.directory_finished,Qt.QueuedConnection)
  task.signals.error.connect(self.directory_failed,Qt.QueuedConnection)
  QThreadPool.globalInstance().start(task)
 def directory_progress(self,message):
  if self.directory_book==self.bid and not self.directory_cancel.is_set():
   self.toc_empty.setText(message);self.toc_empty.show()
 def directory_preview(self,rows):
  if self.directory_cancel.is_set():return
  self.directory_preview_rows=rows
  if self.directory_book==self.bid:self.display_directory_preview()
 def display_directory_preview(self):
  scroll=self.toc.verticalScrollBar().value()
  selected=self.toc.currentItem()
  selection=(selected.text(),selected.data(Qt.UserRole)) if selected else None
  self.toc.clear()
  for row in self.directory_preview_rows:
   item=self.item(row);self.toc.addItem(item)
   if selection==(item.text(),row['page']):self.toc.setCurrentItem(item)
  self.toc.verticalScrollBar().setValue(scroll)
  count=sum('printed_page' in r for r in self.directory_preview_rows)
  self.directory_progress(f'正在核对后续目录，已显示 {count} 项。')
 def directory_failed(self,message):
  if self.directory_cancel.is_set():return
  bid=self.directory_book
  self.directory_errors[bid]='目录识别失败。'+message+' 可在“教材工具”中重建目录。'
  self.directory_task=None;self.directory_book=None;self.directory_preview_rows=[]
  if self.bid==bid:
   previous={item.data(Qt.UserRole+1) for item in self.selected_assignment_chapters()}
   self.show_directory(self.read_book,self.read_index,previous)
  self.next_directory_repair()
 def directory_finished(self,bid):
  if self.directory_cancel.is_set():return
  self.directory_task=None;self.directory_book=None;self.directory_preview_rows=[]
  if self.bid==bid:
   b=book(bid);index=index_of(b)
   if directory_needs_repair(bid,index) and bid not in self.directory_errors:self.directory_queue[bid]=None
   previous={item.data(Qt.UserRole+1) for item in self.selected_assignment_chapters()}
   self.read_book=b;self.read_index=index;self.show_directory(b,index,previous);self.on_read_page(self.page_number.value())
  if self.exam_page.book.currentData()==bid:self.exam_page.load_chapters()
  self.next_directory_repair()
 def selection_mode_changed(self,*args):
  manual=self.selection_mode.currentIndex()==1
  has_book=self.work_books.currentData() is not None
  show_chapters=not manual and has_book and self.chapter_list.count()>0
  self.chapter_list.setVisible(show_chapters);self.chapter_search.setVisible(show_chapters)
  self.page_range_panel.setVisible(manual and has_book)
  self.work_selection_hint.setVisible(not manual or not has_book)
  self.update_page_selection()
 def update_page_selection(self,*args):
  bid=self.work_books.currentData()
  if not bid:
   self.work_selection_hint.setText('从书架导入教材后可选择原题范围。')
   self.submit_hint.setText('还需要作业教材。');self.submit_button.setEnabled(False);return
  if self.selection_mode.currentIndex()==0:
   count=self.chapter_list.count();items=self.selected_assignment_chapters();selected=len(items)
   hidden=sum(item.isHidden() for item in items)
   summary=f'已选 {selected} 个习题章节'+(f' · 其中 {hidden} 个被筛选隐藏' if hidden else '')
   if count and not any(not self.chapter_list.item(i).isHidden() for i in range(count)):summary='无匹配章节 · '+summary
   self.work_selection_hint.setText(summary if count else '未识别到习题章节，可切换「按 PDF 页码」。')
   ready=bool(selected)
  else:
   text=self.page_ranges.text().strip()
   try:
    b=book(bid);pages=ranges(b,page_selections(b,text))
    self.page_selection_status.setText(f'已选 {len(pages)} 页 · 教材共 {b["pages"]} 页')
    ready=True
   except ValueError as error:
    self.page_selection_status.setText(str(error) if text else '')
    ready=False
   self.preview_scope.setEnabled(ready)
  self.submit_button.setEnabled(ready and bool(self.paths))
  self.submit_hint.setText(f'已添加 {len(self.paths)} 个文件，原题范围已选定。' if self.paths and ready else
                           '请选择原题范围。' if self.paths else '请添加作业文件。' if ready else '请选择原题范围并添加作业。')
 def preview_page_selection(self):
  bid=self.books_box.currentData()
  if not bid:self.note('请先导入教材。');return
  try:pages=ranges(book(bid),page_selections(book(bid),self.page_ranges.text()))
  except ValueError as error:self.note(str(error));return
  self.tabs.setCurrentWidget(self.library_tab);self.page_number.setValue(pages[0]);self.jump_to(pages[0]);self.status.setText('预览教材 PDF 页 '+str(pages[0])+'；返回“提交作业”继续，所填页段已保留。')
 def item(self,row):
  x=QListWidgetItem('  '*(max(1,row.get('level',1))-1)+row['title']+f'  · p.{row["page"]}');x.setData(Qt.UserRole,row['page']);return x
 def goto_item(self,item):self.page_number.setValue(item.data(Qt.UserRole));self.read_workspace.choose('教材')
 def jump(self,delta):self.page_number.setValue(self.page_number.value()+delta)
 def jump_to(self,n):self.continuous.jump(n);self.on_read_page(n)
 def reading_position(self,bid):
  with connection() as c:
   c.execute('CREATE TABLE IF NOT EXISTS studio_positions(book TEXT PRIMARY KEY,page INTEGER)')
   row=c.execute('SELECT page FROM studio_positions WHERE book=?',(bid,)).fetchone()
  return row[0] if row else 1
 def save_reading(self):
  if self.read_pending is None:return
  bid,page=self.read_pending;self.read_pending=None
  with connection() as c:c.execute('INSERT OR REPLACE INTO studio_positions(book,page) VALUES(?,?)',(bid,page))
 def on_read_page(self,n):
  b=getattr(self,'read_book',None)
  if not b or not self.continuous.path:return
  n=max(1,min(n,b['pages']))
  with QSignalBlocker(self.page_number),QSignalBlocker(self.read_slider):self.page_number.setValue(n);self.read_slider.setValue(n)
  self.show_reading_page(n)
  self.read_chat.set_context(b['id'],n,b)
  from reading_context import chapter_at
  chapter=chapter_at(b,n)
  self.reader_chapter.setText(chapter['title'] if chapter else '');self.reader_chapter.setToolTip(self.reader_chapter.text())
  if self.tabs.currentWidget() is self.library_tab:self.read_pending=(b['id'],n);self.read_save.start()
 def show_reading_page(self,n):
  book=getattr(self,'read_book',None)
  if not book or not self.continuous.path:return
  offset=self.read_index.get('printed_offset')
  printed=f'  ·  书页 {n-offset}' if type(offset) is int and self.read_index.get('offset_support',0)>=2 and n>offset else ''
  self.printed_page.setText(f'PDF {n} / {book["pages"]}'+printed)
 def open_studio_page(self,bid,page=None):
  if self.books_box.currentData()!=bid or not self.continuous.path:self.reload_books(bid)
  self.tabs.setCurrentWidget(self.library_tab);self.read_workspace.choose('教材')
  if page is not None:self.jump_to(page)
  else:self.on_read_page(self.continuous.page)
 def toggle_read_chat(self):
  self.read_workspace.choose('AI 问答')
 def from_reading(self,chapter=False):
  bid=self.books_box.currentData()
  if bid:self.exam_page.from_reader(bid,self.page_number.value(),chapter);self.tabs.setCurrentWidget(self.exam_page)
 def bupt(self):
  box=QMessageBox(self);box.setWindowTitle('指定示例教材');box.setText('《线性代数与几何》第2版\n刘吉佑、莫骄 · 北京邮电大学出版社 · 2018\nISBN 9787563555871\n\n示例教材来自已导入的 PDF，239页，已核对黄色封面。\n扫描文字索引用于定位，公式仍须以原页为准。');openbutton=box.addButton('打开 BYR Docs 教材',QMessageBox.ActionRole);box.addButton('关闭',QMessageBox.RejectRole);box.exec()
  if box.clickedButton()==openbutton:QDesktopServices.openUrl(QUrl('https://byrdocs.org/?q=950abd598f29ecf5fbae8fc3b0092588'))
 def preview_exercise(self,item):self.tabs.setCurrentWidget(self.library_tab);self.page_number.setValue(item.data(Qt.UserRole))
 def rebuild_directory(self):
  if not self.bid:return
  if self.directory_book==self.bid:return
  from book_index import directory_missing
  def opened(bid):
   self.directory_errors.pop(bid,None)
   if self.directory_queue is not None:self.directory_queue.pop(bid,None)
   self.reload_books(bid)
   entry=book(bid)
   if directory_missing(index_of(entry)) and not self.continue_without_directory(entry['title'],'继续阅读'):
    self.tabs.setCurrentWidget(self.shelf)
  bid=self.bid;self.run_task(lambda progress,event:rebuild_book_index(bid,progress,event),opened)
 def edit_exercise_index(self):
  if not self.bid:return
  b=book(self.bid);dialog=QDialog(self);dialog.setWindowTitle('校正习题章节');dialog.resize(800,570);layout=self.dialog_layout(dialog);layout.addWidget(label('按实际 PDF 页码设置习题范围，保留教材原文件。',17));table=QTableWidget();table.setColumnCount(3);table.setHorizontalHeaderLabels(['习题章节名称','起始 PDF 页','结束 PDF 页']);table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch);layout.addWidget(table)
  def append(row=None):
   row=row or {};n=table.rowCount();table.insertRow(n)
   for column,value in enumerate((row.get('title','新习题章节'),row.get('page',self.page_number.value()),row.get('end_page',self.page_number.value()))):table.setItem(n,column,QTableWidgetItem(str(value)))
  for row in exercise_entries(b):append(row)
  bar=QHBoxLayout();bar.addWidget(button('添加习题章节',lambda:append()));bar.addWidget(button('移除所选行',lambda:table.removeRow(table.currentRow()) if table.currentRow()>=0 else None));layout.addLayout(bar);feedback=QLabel();feedback.setWordWrap(True);layout.addWidget(feedback)
  def save():
   from book_index import finish,exercise_key
   try:
    rows=[]
    for n in range(table.rowCount()):
     title=table.item(n,0).text().strip();start=int(table.item(n,1).text());end=int(table.item(n,2).text())
     if not title or not 1<=start<=end<=b['pages']:raise ValueError('第'+str(n+1)+'行的名称或页段不正确。')
     rows.append({'title':title,'page':start,'end_page':end,'key':exercise_key(title) or 'manual:'+str(start)+':'+str(n),'source':'用户校正'})
    with connection() as c:
     c.execute('BEGIN IMMEDIATE')
     latest=c.execute('SELECT index_json FROM books WHERE id=?',(b['id'],)).fetchone()
     index=json.loads(latest['index_json']);index['exercises']=rows;index=finish(index,b['pages']);index['manual_exercises']=index['exercises']
     c.execute('UPDATE books SET index_json=? WHERE id=?',(json.dumps(index,ensure_ascii=False),b['id']))
    dialog.accept();self.reload_books(b['id'])
   except (ValueError,AttributeError) as error:feedback.setText(str(error))
  layout.addWidget(button('保存习题索引',save,True));dialog.exec()
 def recognize_pages(self):
  if not self.bid:self.note('请先导入教材。');return
  b=book(self.bid);start,ok=QInputDialog.getInt(self,'扫描教材','起始 PDF 页序',self.page_number.value(),1,b['pages'])
  if not ok:return
  end,ok=QInputDialog.getInt(self,'扫描教材','结束 PDF 页序（每批最多20页）',min(start+4,b['pages']),start,min(start+19,b['pages']))
  if not ok:return
  choice,ok=QInputDialog.getItem(self,'选择识别方式','本地不联网；AI方式会将选定页发送给视觉服务。',['本地识字（公式仅作定位）','AI 视觉识别（需自己的API）'],0,False)
  if not ok:return
  fn=local_index_book if choice.startswith('本地') else recognize_book
  bid=self.bid;self.run_task(lambda p,event:fn(bid,start,end,event,p),lambda bid:self.reload_books(bid))
 def add_files(self):
  files,_=QFileDialog.getOpenFileNames(self,'添加作业','','作业文件 (*.pdf *.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)')
  if files:self.append_assignment_files(files)
 def append_assignment_files(self,files):
  from homework_ui import FILE_EXTENSIONS
  known={os.path.normcase(str(Path(p).resolve())) for p in self.paths};invalid=0
  for value in files:
   p=Path(value)
   if p.suffix.lower() not in FILE_EXTENSIONS or not p.is_file():invalid+=1;continue
   path=str(p.resolve());canonical=os.path.normcase(path)
   if canonical not in known:self.paths.append(path);known.add(canonical)
  self.refresh_assignment_files()
  if invalid:self.work_file_count.setText(f'{self.work_file_count.text()} · {invalid} 个文件无法添加，仅支持 PDF 和图片。')
 def refresh_assignment_files(self):
  self.file_list.clear()
  for index,path in enumerate(self.paths,1):
   item=QListWidgetItem(f'{index:02d}   {Path(path).name}');item.setToolTip(path);self.file_list.addItem(item)
  for widget in (self.file_list,self.remove_assignment,self.clear_assignment):widget.setVisible(bool(self.paths))
  self.clear_assignment.setEnabled(bool(self.paths))
  self.work_file_count.setText(f'已添加 {len(self.paths)} 个文件' if self.paths else '尚未添加文件')
  self.update_page_selection()
 def remove_assignment_file(self):
  row=self.file_list.currentRow()
  if 0<=row<len(self.paths):
   self.paths.pop(row);self.refresh_assignment_files();self.file_list.setCurrentRow(min(row,len(self.paths)-1))
 def clear_files(self):
  self.paths.clear();self.refresh_assignment_files()
 def submit(self):
  selected_bid=self.work_books.currentData()
  if not selected_bid or not self.paths:self.note('请先导入并选定教材，然后添加作业。');return
  if book(selected_bid).get('archived'):self.note('这本教材已删除，请先恢复后再提交新作业。');return
  try:
   selected=page_selections(book(selected_bid),self.page_ranges.text()) if self.selection_mode.currentIndex()==1 else [item.data(Qt.UserRole+1) for item in self.selected_assignment_chapters()]
  except ValueError as error:self.note(str(error));return
  if not selected:self.note('请选择习题章节，或切换“按 PDF 页码”指定教材页段。');return
  if QMessageBox.question(self,'确认提交','教材范围：'+ '；'.join(selection_labels(book(selected_bid),selected))+'\n将向你配置的 AI 服务发送作业图片/文字与上述教材页，用于识题、批改。继续？')!=QMessageBox.Yes:return
  bid=selected_bid;paths=list(self.paths);self.run_task(lambda p,event:grade(bid,selected,paths,event,p),self.show_new_report)
 def show_new_report(self,value):self.rid,self.result=value;self.reload_history();self.draw_report();self.tabs.setCurrentWidget(self.report_tab)
 def reload_history(self):
  self.history.clear()
  with connection() as c:
   for r in c.execute('SELECT reports.id,reports.created,reports.result,books.title FROM reports LEFT JOIN books ON books.id=reports.book ORDER BY reports.id DESC'):
    result=json.loads(r['result'])
    if result.get('superseded') or result.get('test_fixture'):continue
    subject=r['title'] or result.get('book') or '未分类'
    self.history.addItem(f'{subject}  ·  {r["created"][:16]}  ·  #{r["id"]}',r['id'])
 def load_history(self,*args):
  rid=self.history.currentData()
  if rid is None:return
  with connection() as c:r=c.execute('SELECT * FROM reports WHERE id=?',(rid,)).fetchone()
  self.rid=rid;self.result=json.loads(r['result']);self.bid=r['book'];self.draw_report()
 def draw_report(self):
  self.report_panel.set_report(self.rid,self.result);self.load_chat()
 def appeal_item(self,qid):
  if self.busy:self.note('请等待当前任务完成，或先停止。');return
  item=next((i for i in self.result['items'] if i['id']==str(qid)),None) if self.result else None
  if not item:return
  from exam_validation import label as assessment_label
  from appeals import history,challenge
  rid=self.rid;before=assessment_label(item)
  dialog=QDialog(self);dialog.setWindowTitle('质疑本题');dialog.resize(620,460);dialog.setStyleSheet('QLabel,QPlainTextEdit,QPushButton{font-family:"Microsoft YaHei UI";font-size:16px;}');layout=self.dialog_layout(dialog)
  layout.addWidget(label('第 '+str(item.get('number') or qid)+' 题 · 质疑复核',21))
  layout.addWidget(label('当前判定：'+before,13))
  reason=QPlainTextEdit();reason.setMinimumHeight(130);reason.setMaximumHeight(220);reason.setPlaceholderText('例如：我的第 3 步是等价变形，请核对原稿及其成立条件。也可留空，直接独立复核。');layout.addWidget(reason)
  previous=history(rid,qid)
  if previous:
   last=previous[0];a=json.loads(last['before_json']);b=json.loads(last['after_json'])
   layout.addWidget(label('上次复核：'+assessment_label(a)+' → '+assessment_label(b),12))
  layout.addWidget(label('复核会使用原题和原作答，补充说明不替换原答案。',11))
  def submit():
   text=reason.toPlainText().strip()
   if len(text)>3000:self.note('质疑说明最多 3000 个字。');return
   dialog.accept()
   def done(value):
    self.show_new_report(value);self.records.reload();self.exam_page.refresh()
    for n,i in enumerate(self.report_panel.items):
     if i['id']==str(qid):self.report_panel.list.setCurrentRow(n);break
    now=next(i for i in value[1]['items'] if i['id']==str(qid))
    self.status.setText('复核完成：'+before+' → '+assessment_label(now))
   self.run_task(lambda progress,event:challenge(rid,qid,text,event,progress),done)
  layout.addWidget(button('提交质疑并独立复核',submit,True));dialog.exec()
 def report_link(self,url):
  if url.scheme()=='collect':
   self.collect_item(url.path());return
  if url.scheme()=='page':self.reload_books(self.bid);self.tabs.setCurrentWidget(self.library_tab);self.page_number.setValue(int(url.path()))
 def load_chat(self):
  from layout_jobs import LayoutQueue
  if not hasattr(self,'chat_layout'):self.chat_layout=LayoutQueue(self)
  self.chat_layout.cancel()
  rid=self.rid
  if self.chat_report!=rid:
   if self.chat_report is not None:self.discussion_drafts[self.chat_report]=self.question.toPlainText()
   self.chat_report=rid;self.question.setPlainText(self.discussion_drafts.get(rid,''));self.chat_view.clear()
  self.discussion_actions.setEnabled(rid is not None)
  with connection() as c:history=[dict(r) for r in c.execute('SELECT role,text FROM chats WHERE report=? ORDER BY rowid',(rid,))]
  pending=self.pending_question[1] if self.pending_question and self.pending_question[0]==rid else None
  light=self.light
  def present(content):
   self.chat_view.setHtml(content)
   bar=self.chat_view.verticalScrollBar();bar.setValue(bar.maximum())
  preview=messages_html(history,pending,light,defer_math=True)
  present(preview)
  if not history:return
  def work(cancelled,publish):
   content=messages_html(history,pending,light,cancelled=cancelled)
   if content!=preview:publish(content)
  def ready(content):
   bar=self.chat_view.verticalScrollBar();position=bar.value();at_bottom=bar.maximum()-position<=12
   self.chat_view.setHtml(content)
   bar.setValue(bar.maximum() if at_bottom else position)
  self.chat_layout.submit(work,ready)
 def ask(self):
  question=self.question.toPlainText().strip()
  if not self.rid or not question:self.note('先打开一份批改报告，再输入问题。');return
  rid=self.rid;result=json.loads(json.dumps(self.result))
  if self.busy:self.note('已有任务正在进行，请等待或停止。');return
  self.pending_question=(rid,question);self.load_chat();self.send_button.setEnabled(False);self.send_button.setText('正在思考…')
  def work(progress,event):
   progress('正在回忆讨论，结合教材回答…');messages=context_and_memory(rid,result,question,event,progress);text=Client(event).chat(messages);remember_exchange(rid,question,text,event);return text
  def done(text):
   if self.rid==rid and self.question.toPlainText().strip()==question:self.question.clear()
   elif self.discussion_drafts.get(rid,'').strip()==question:self.discussion_drafts.pop(rid,None)
  self.run_task(work,done)
 def clear_discussion(self):
  if self.rid is not None and confirm_clear_chat(self.chat_view):self.change_discussion()
 def saved_discussions(self):
  if self.rid is None:return
  selected=pick_saved_chat(self.chat_view,'report',self.rid)
  if selected is not None:self.change_discussion(restore=selected)
 def change_discussion(self,*,archive=False,restore=None):
  if self.rid is None:return False
  if self.pending_question and self.pending_question[0]==self.rid:self.abort()
  try:chat_sessions.change('report',self.rid,archive=archive,restore=restore)
  except (ValueError,sqlite3.Error) as error:self.note(str(error));return False
  self.discussion_drafts.pop(self.rid,None);self.question.clear();self.chat_view.clear();self.load_chat();self.question.setFocus()
  return True
 def memory_settings(self):
  if not self.rid:self.note('先打开一份批改报告。');return
  with connection() as c:
   memory=c.execute('SELECT summary FROM memories WHERE report=?',(self.rid,)).fetchone();count=c.execute('SELECT count(*) FROM chats WHERE report=?',(self.rid,)).fetchone()[0]
  d=QDialog(self.chat_view.window());d.setWindowTitle('当前对话的记忆');d.resize(570,460);v=self.dialog_layout(d);v.addWidget(label(f'已保存 {count} 条消息',19));v.addWidget(label('对话摘要',11));view=QTextBrowser();view.setPlainText(memory['summary'] if memory else '暂无摘要。');v.addWidget(view,1)
  def clear():
   if confirm_clear_chat(d) and self.change_discussion():d.accept()
  v.addWidget(button('清屏',clear));d.exec()
 def export(self):
  if not self.result or not self.report_panel.current_layout:self.note('先打开批改报告。');return
  layout=self.report_panel.current_layout
  content=self.report_html
  path,_=QFileDialog.getSaveFileName(self,'导出报告',str(ROOT/'reports'/f'AGMath-{self.rid}.html'),'HTML (*.html)')
  if not self.export_on_e(path):return
  def write_report(_progress,event):
   body=content
   if not body:
    before,recognized,after=layout.render(cancelled=event.is_set)
    try:original=layout.original()
    except (OSError,ValueError):original=''
    body=before+(original or recognized or '<p>该题没有可显示的原稿文件。</p>')+after
   if event.is_set():raise InterruptedError('已停止导出。')
   Path(path).write_text('<!doctype html><meta charset="utf-8"><title>AGMath 批改报告</title><style>body{max-width:900px;margin:40px auto;padding:20px;font:16px/1.8 "Microsoft YaHei",sans-serif;color:#17202a}h1,h2,h3{line-height:1.4}hr{border:0;border-top:1px solid #ddd;margin:30px 0}a{color:#345e85}</style>'+body,encoding='utf8')
  self.run_task(write_report,lambda _:self.note('已导出 HTML，可用浏览器打印或保存为 PDF。'))
 def tab_changed(self,index):
  current=self.tabs.widget(index)
  self.tabs.updateGeometry()
  self.page_scroll.verticalScrollBar().setValue(0)
  if current is self.report_tab and self.rid is None and self.history.count():self.load_history()
  if current is self.records:self.records.reload()
  if current is self.notebook:self.notebook.reload()
  if current is self.shelf:self.save_reading();self.shelf.refresh()
  if current is self.exam_page:self.exam_page.refresh()
 def collect_item(self,iid):
  if not self.result:return
  import ag_notebook as notebook
  item=next((i for i in self.result['items'] if i['id']==iid),None)
  if item:
   notebook.collect(self.rid,self.result,item);self.refresh_notebook();self.status.setText('已收藏；重复点击不会生成重复记录。')
 def collect_errors(self):
  if not self.result:self.note('先打开批改报告。');return
  import ag_notebook as notebook
  items=[i for i in self.result['items'] if i['verdict'] in ('incorrect','partial')]
  for item in items:notebook.collect(self.rid,self.result,item)
  self.refresh_notebook();self.note(f'已收集 {len(items)} 道错误或需完善题。待核对题可逐题收藏。')
 def export_scorecard(self):
  with connection() as c:rows=[dict(r) for r in c.execute('SELECT * FROM reports ORDER BY id DESC') if not (json.loads(r['result']).get('superseded') or json.loads(r['result']).get('test_fixture'))]
  if not rows:self.note('尚无批改记录。');return
  self.choose_pdf(rows,False)
 def choose_pdf(self,rows,is_notebook):
  path,_=QFileDialog.getSaveFileName(self,'导出 PDF',str(ROOT/'reports'/('错题本.pdf' if is_notebook else '成绩单.pdf')),'PDF (*.pdf)')
  if not self.export_on_e(path):return
  def work(progress,event):
   from pdf_export import export_pdf
   progress('正在嵌入字体并排版 PDF…');return export_pdf(path,rows,is_notebook)
  self.run_task(work,lambda value:self.note('已导出：'+value))
 def dialog_layout(self,dialog,footer=None):
  area=dialog.screen().availableGeometry()
  dialog.resize(min(dialog.width(),area.width()-32),min(dialog.height(),area.height()-48))
  outer=QVBoxLayout(dialog)
  outer.setContentsMargins(16,14,16,14);outer.setSpacing(12)
  scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QFrame.NoFrame)
  scroll.viewport().setObjectName('DialogScrollViewport')
  scroll.viewport().setAttribute(Qt.WA_StyledBackground)
  content=QWidget();content.setObjectName('DialogScrollBody');content.setAttribute(Qt.WA_StyledBackground)
  scroll.setWidget(content);outer.addWidget(scroll,1)
  if footer is not None:
   scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
   outer.addLayout(footer)
  layout=QVBoxLayout(content);layout.setContentsMargins(0,0,0,0);layout.setSpacing(12)
  return layout
 def switch_theme(self,light):
  self.save_appearance(light=light);self.theme();self.load_chat() if self.rid else None
 def save_appearance(self,**changes):
  pref=ROOT/'data/appearance.json';data=json.loads(pref.read_text('utf8')) if pref.exists() else {};data.update(changes)
  draft=pref.with_suffix('.tmp');draft.write_text(json.dumps(data),encoding='utf8');draft.replace(pref)
 def switch_motion(self,reduced):
  self.save_appearance(reduce_motion=reduced);self.setProperty('reduceMotion',reduced)
 def queue_welcome(self):
  from user_profile import load
  name=load()['name']
  self.status.setText((name+'，' if name else '')+'准备就绪')
 def profile_settings(self,first_run=False):
  from profile_ui import edit,update_button
  from user_profile import load
  saved,open_ai=edit(self,first_run)
  if not saved:return False
  profile=load()
  update_button(self,profile);self.records.reload()
  if self.rid:self.load_chat()
  self.read_chat.apply_theme(self.light)
  self.profile_sync.enqueue()
  self.status.setText('资料已保存'+(' · 在线登记暂未启用' if profile['consent'] and not self.profile_sync.endpoint else ''))
  if open_ai:self.settings()
  return True
 def profile_deferred(self):
  if not self.busy and self.status.text()=='资料已保存':
   self.status.setText('资料已保存，连接恢复后自动同步。')
 def reconcile_profile_api(self):
  from user_profile import load,set_api_status
  try:
   saved=config()
   configured=bool(saved.get('model') and secret(saved))
   previous=load()['api_status']
   if configured and previous=='unconfigured':set_api_status('untested')
   elif not configured and previous!='unconfigured':set_api_status('unconfigured')
  except (OSError,ValueError):
   pass
 def settings(self):
  dialog=QDialog(self);dialog.setWindowTitle('AI 接入');dialog.resize(610,580)
  footer=QHBoxLayout();footer.setSpacing(8)
  layout=self.dialog_layout(dialog,footer)
  layout.addWidget(label('AI 接入',22))
  layout.addWidget(label('填写兼容 Chat Completions 的 HTTPS 地址和模型名称。',11))

  cfg=config()
  connection_panel,connection_layout=section_panel('连接参数')
  form=QFormLayout()
  form.setRowWrapPolicy(QFormLayout.WrapLongRows)
  form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
  form.setVerticalSpacing(8)
  url=QLineEdit(cfg['url']);url.setObjectName('ApiUrl');url.setPlaceholderText('https://')
  model=QLineEdit(cfg.get('model',''));model.setObjectName('ApiModel');model.setPlaceholderText('填写服务商提供的模型名称')
  key=QLineEdit();key.setObjectName('ApiKey');key.setEchoMode(QLineEdit.Password);key.setPlaceholderText('留空保留当前地址的密钥')
  for caption,field in [('接口地址',url),('模型名称',model),('API Key',key)]:
   field.setMinimumWidth(120);field.setMinimumHeight(38)
   form.addRow(caption,field)
  connection_layout.addLayout(form)
  platform=button('前往 DeepSeek 开放平台',lambda:QDesktopServices.openUrl(QUrl('https://platform.deepseek.com/api_keys')))
  platform.setMinimumHeight(37)
  connection_layout.addWidget(platform,0,Qt.AlignLeft)
  vision=QCheckBox('启用图片输入');vision.setToolTip('手写作业与扫描页需要支持图片的模型');vision.setChecked(cfg.get('vision',True));connection_layout.addWidget(vision)
  jsonbox=QCheckBox('使用 JSON 输出格式');jsonbox.setToolTip('服务不支持 JSON 输出格式时可以关闭');jsonbox.setChecked(cfg.get('json',True));connection_layout.addWidget(jsonbox)
  connection_feedback=label('',11);connection_feedback.hide();connection_layout.addWidget(connection_feedback)
  layout.addWidget(connection_panel)

  appearance_panel,appearance_layout=section_panel('外观')
  light=QCheckBox('浅色主题');light.setChecked(self.light);light.toggled.connect(self.switch_theme);appearance_layout.addWidget(light)
  motion=QCheckBox('减少界面动态效果');motion.setChecked(bool(self.property('reduceMotion')));motion.toggled.connect(self.switch_motion);appearance_layout.addWidget(motion)
  layout.addWidget(appearance_panel);layout.addStretch(1)

  def pending_config():
   return {'url':url.text().strip(),'model':model.text().strip(),'vision':vision.isChecked(),'json':jsonbox.isChecked()}
  def same_settings(left,right):
   return all(left.get(field,True if field in ('vision','json') else '')==
              right.get(field,True if field in ('vision','json') else '')
              for field in ('url','model','vision','json'))
  def update_api_status(value):
   from user_profile import set_api_status
   set_api_status(value);self.profile_sync.enqueue()
  tested=None
  def save():
   try:
    pending=pending_config()
    if not pending['model']:raise ValueError('请填写模型名称。')
    typed=key.text().strip()
    active=config()
    changed=not same_settings(active,pending) or bool(typed and typed!=secret(active))
    save_config(pending,typed)
    if not secret(pending):update_api_status('unconfigured')
    elif tested and tested[:2]==(pending,typed):update_api_status(tested[2])
    elif changed:update_api_status('untested')
    else:self.reconcile_profile_api();self.profile_sync.enqueue()
    dialog.accept();self.status.setText('AI 设置已保存')
   except Exception as error:self.note(str(error))
  def test_connection():
   pending=pending_config()
   typed=key.text().strip()
   try:
    endpoint(pending['url'])
    if not pending['model'] or not (typed or secret(pending)):
     raise ValueError('请填写模型名称和 API Key。')
   except ValueError as error:
    connection_feedback.setText(str(error));connection_feedback.show();return
   def work(progress,event):
    progress('验证模型、JSON 与图片输入能力…');client=Client(event);client.cfg=pending
    from api_probe import probe
    from studio_errors import explain
    try:return 'connected',probe(client,typed)
    except InterruptedError:raise
    except Exception as error:return 'failed',explain(error).replace(typed,'[已隐藏]') if typed else explain(error)
   def ready(result):
    nonlocal tested
    status,message=result
    tested=(pending,typed,status)
    active=config()
    if same_settings(pending,active) and (not typed or typed==secret(active)):
     update_api_status(status)
    if dialog.isVisible():
     connection_feedback.setText(message);connection_feedback.show()
   self.run_task(work,ready)
  footer.addStretch()
  test_button=button('测试连接',test_connection);test_button.setToolTip('测试模型连接和图片输入能力')
  save_button=button('保存设置',save,True)
  footer.addWidget(test_button);footer.addWidget(save_button)
  dialog.exec()
 def closeEvent(self,event):
  from layout_jobs import LayoutQueue
  for queue in self.findChildren(LayoutQueue):queue.cancel()
  self.profile_sync.stop();self.directory_cancel.set()
  self.save_reading();self.cancel.set();self.continuous.close_worker();event.accept()
from PySide6.QtGui import QDesktopServices
def main():
 app=QApplication(sys.argv);app.setStyle('Fusion');app.setApplicationName('AGMath');font=ASSETS/'InterVariable.ttf'
 from PySide6.QtCore import QLockFile
 lock=QLockFile(str(ROOT/'data/studio.lock'));lock.setStaleLockTime(0)
 if not lock.tryLock(30):
  QMessageBox.information(None,'AGMath','该数据目录已打开一个窗口，请使用已有窗口。');return
 if font.exists():QFontDatabase.addApplicationFont(str(font))
 for name in ('NotoSansMath-Regular.ttf','NotoSansSymbols2-Regular.ttf'):
  if (ASSETS/name).exists():QFontDatabase.addApplicationFont(str(ASSETS/name))
 from studio_exam import repair_known_results
 repair_known_results()
 app.setFont(QFont('Inter Variable Text',11));window=Window()
 from user_profile import load
 profile=load()
 if (not profile['name'].strip() or profile['consent'] is not True) and not window.profile_settings(first_run=True):
  window.close()
  return
 window.reconcile_profile_api()
 window.profile_sync.enqueue()
 window.show()
 if '--qa' not in sys.argv:
  def startup():
   from builtin_books import pending,install,indexes_pending
   setup_books=pending() or indexes_pending() or any(not (ROOT/'data/covers'/(b['id']+'.png')).exists() for b in books())
   if setup_books:window.run_task(install,lambda _:(window.reload_books(),window.exam_page.resume_timed()))
   else:window.exam_page.resume_timed()
   window.start_directory_updates()
  QTimer.singleShot(100,startup)
 if '--reading-self-test' in sys.argv:
  def diagnostic_note(message):
   folder=ROOT/'build';folder.mkdir(exist_ok=True);(folder/'reading-self-test.json').write_text(json.dumps({'ok':False,'error':message},ensure_ascii=False),'utf8');QTimer.singleShot(10,app.quit)
  window.note=diagnostic_note
  def check_reading():
   with connection() as c:r=c.execute('SELECT book,page FROM studio_positions ORDER BY rowid DESC LIMIT 1').fetchone() if c.execute("SELECT 1 FROM sqlite_master WHERE name='studio_positions'").fetchone() else None
   selected=book(os.environ['AGMATH_READING_TEST_BOOK']) if os.environ.get('AGMATH_READING_TEST_BOOK') else (book(r['book']) if r else book(window.bid));page=int(os.environ.get('AGMATH_READING_TEST_PAGE',r['page'] if r else min(20,selected['pages'])))
   def work(progress,event):
    from studio_context import answer_reading
    from chat_style import markdown
    result=answer_reading(selected,page,'请解释当前页的核心概念，并举一个简短例子。',[],event,progress);result['html']=markdown(result['answer']);return result
   def done(result):
    folder=ROOT/'build';folder.mkdir(exist_ok=True);(folder/'reading-self-test.json').write_text(json.dumps({'ok':True,'page':page,'answer_chars':len(result['answer']),'html_chars':len(result['html'])}),'utf8');QTimer.singleShot(10,app.quit)
   window.run_task(work,done)
  QTimer.singleShot(100,check_reading)
 if '--self-test' in sys.argv:
  from local_ocr import page_text
  b=book(window.bid);text,_=page_text(b['path'],11);assert len(text)>30;assert retrieve_reference('矩阵');(ROOT/'build/frozen-test.json').write_text(json.dumps({'ocr_chars':len(text),'book_pages':b['pages'],'knowledge':True,'toc':window.toc.count(),'api_used':False}),encoding='utf8');QTimer.singleShot(100,app.quit)
 if '--pdf-self-test' in sys.argv:
  from pdf_export import export_pdf
  with connection() as c:rows=[dict(r) for r in c.execute('SELECT * FROM reports ORDER BY id DESC')]
  export_pdf(ROOT/'build/frozen-scorecard.pdf',rows)
  if rows:
   result=json.loads(rows[0]['result']);item=result['items'][0];sample={'report':rows[0]['id'],'payload':json.dumps({'book':result.get('book',''),'item':item,'test_fixture':True},ensure_ascii=False),'knowledge':'线性代数：验证每个推导的依据。','techniques':'先读题，再核对关键步骤。','note':'打包后 PDF 导出验证。'};export_pdf(ROOT/'build/frozen-notebook.pdf',[sample],True)
  QTimer.singleShot(100,app.quit)
 if '--smoke' in sys.argv:QTimer.singleShot(1800,lambda:(window.grab().save(str(ROOT/'build/ui-smoke.png')),app.quit()))
 if '--markup-self-test' in sys.argv:
  from original_markup import export_annotated,report_files
  with connection() as c:records=[dict(r) for r in c.execute('SELECT * FROM reports ORDER BY id DESC') if json.loads(r['result']).get('assessment_version')==2 and not json.loads(r['result']).get('superseded')]
  assert records,'No assessment to verify'
  row=records[0];result=json.loads(row['result']);file=export_annotated(ROOT/'build/frozen-markup.pdf',row['id'],result,report_files(row['id']))
  with fitz.open(file) as document:assert len(document)>0 and any(page.get_drawings() for page in document)
  QTimer.singleShot(100,app.quit)
 if '--formula-self-test' in sys.argv:
  from math_render import image,pieces,render_html,readable_input
  from chat_style import markdown
  from PIL import Image
  numbered=r"y'=-\frac{y}{e^y+x}. \tag{2.5}"
  samples=[r'D_2=\begin{vmatrix}1&a&-1\\-1&b&1\\1&c&1\end{vmatrix}.',r'\ce{2 H2 + O2 -> 2 H2O}',r'\pu{1.23e-4 mol L-1}',r'\oiint_S\mathbf{D}\cdot d\mathbf{S}=Q',numbered]
  for formula in samples:
   assert image(formula).exists();assert '<img' in markdown('\\['+formula+'\\]')
  with Image.open(image(numbered)) as png:
   assert png.width>200 and png.getbbox() and png.getbbox()[2]>png.width*.8
  assert [part for math,part in pieces(readable_input('题目： \\('+samples[0]+'\\)')) if math]==[samples[0]]
  assert hasattr(window,'help_page') and hasattr(window,'profile_button');(ROOT/'build').mkdir(exist_ok=True);(ROOT/'build/frozen-formula-test.json').write_text(json.dumps({'formulas':len(samples),'guide':True,'username_entry':True,'api_used':False}),encoding='utf8');QTimer.singleShot(100,app.quit)
 if '--notebook-self-test' in sys.argv:
  import ag_notebook
  from pdf_export import export_pdf
  target=export_pdf(ROOT/'build/frozen-all-notebook.pdf',ag_notebook.entries(),True)
  with fitz.open(target) as document:assert '此公式未能排版' not in ''.join(page.get_text() for page in document)
  QTimer.singleShot(100,app.quit)
 if '--index-self-test' in sys.argv:
  checks=[]
  for entry in books():
   index=index_of(entry);rows=exercise_entries(entry)
   for row in rows:
    assert 1<=row['page']<=row['end_page']<=entry['pages'];assert '答案' not in row['title'];assert not set(ranges(entry,[row['id']])).intersection(index.get('contents_pages',[]))
   checks.append({'pages':entry['pages'],'toc':len(index['toc']),'exercises':len(rows)})
  if window.bid:assert window.chapter_list.count()==len(exercise_entries(book(window.bid)))
  (ROOT/'build').mkdir(exist_ok=True);(ROOT/'build/frozen-index-test.json').write_text(json.dumps(checks),encoding='utf8');QTimer.singleShot(100,app.quit)
 if '--page-selection-self-test' in sys.argv:
  sample={'pages':80,'index_json':json.dumps({'toc':[],'exercises':[],'texts':['']*80})};selected=page_selections(sample,'37-40，45，52-54');assert ranges(sample,selected)==[37,38,39,40,45,52,53,54];assert selection_labels(sample,selected)==['按页码 · PDF 37–40','按页码 · PDF 45','按页码 · PDF 52–54'];assert hasattr(window,'page_ranges');window.selection_mode.setCurrentIndex(1);window.tabs.setCurrentWidget(window.work_tab);(ROOT/'build').mkdir(exist_ok=True);(ROOT/'build/frozen-page-selection.json').write_text(json.dumps({'version':'0.7.2','pages':ranges(sample,selected),'ui':True,'api_used':False}),encoding='utf8');QTimer.singleShot(200,app.quit)
 if '--library-self-test' in sys.argv:
  from public_library import catalog
  data=catalog(ASSETS);assert data['book_count']==10;assert all(window.tabs.tabText(n)!='公共教材' for n in range(window.tabs.count()));rows=retrieve_reference('极限 连续 导数');assert rows and all(r.get('author') and r.get('license') for r in rows);(ROOT/'build').mkdir(exist_ok=True);(ROOT/'build/frozen-library-test.json').write_text(json.dumps({'version':'0.2.0','books':data['book_count'],'chunks':data['chunk_count'],'api_used':False}),encoding='utf8');QTimer.singleShot(200,app.quit)
 sys.exit(app.exec())
if __name__=='__main__':main()
