import html
from pathlib import Path
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QLineEdit,QPushButton,QTextBrowser
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from core import ASSETS
from public_library import catalog,retrieve

class PublicLibraryPage(QWidget):
 def __init__(self,owner):
  super().__init__();self.owner=owner;self.data=catalog(ASSETS);layout=QVBoxLayout(self)
  title=QLabel('10 本教材，有来源的参考。');title.setStyleSheet('font-size:24px;font-weight:600');layout.addWidget(title)
  note=QLabel('公共教材按需检索；优先使用你的教材原题。检索命中不代表标准答案已验证，复杂公式请核对原书。');note.setWordWrap(True);layout.addWidget(note)
  row=QHBoxLayout();self.books=QComboBox();self.books.setMinimumHeight(44);self.books.addItem('全部公共教材',None)
  for book in self.data['books']:self.books.addItem(book['title'],book['id'])
  row.addWidget(self.books,1);self.open_button=QPushButton('打开原书');self.open_button.setMinimumHeight(44);self.open_button.clicked.connect(self.open_book);row.addWidget(self.open_button);layout.addLayout(row)
  search=QHBoxLayout();self.query=QLineEdit();self.query.setMinimumHeight(44);self.query.setPlaceholderText('搜索极限、洛必达、中值定理、归纳法、动态规划、散列表…');search.addWidget(self.query,1);self.search_button=QPushButton('检索参考');self.search_button.setMinimumHeight(44);search.addWidget(self.search_button);layout.addLayout(search)
  self.view=QTextBrowser();self.view.setOpenExternalLinks(True);layout.addWidget(self.view,1);self.books.currentIndexChanged.connect(self.overview);self.query.returnPressed.connect(self.search);self.search_button.clicked.connect(self.search);self.overview()
 def chosen(self):return next((b for b in self.data['books'] if b['id']==self.books.currentData()),None)
 def frame(self,body):
  return '<style>body{font-family:"Inter Variable Text","Microsoft YaHei UI";font-size:16px}h2{font-size:20px;margin-top:24px}p{line-height:1.7}a{color:#7b9fc4}</style>'+body
 def attribution(self,book):
  return '<p>'+html.escape(book['author'])+' · '+html.escape(book.get('institution',''))+'</p><p>许可：'+html.escape(book['license'])+'<br>Download for free at <a href="'+html.escape(book['source'],quote=True)+'">'+html.escape(book['source'])+'</a></p>'
 def overview(self,*args):
  selected=self.chosen();self.open_button.setEnabled(selected is not None);books=[selected] if selected else self.data['books'];body='<p>共 '+str(self.data['book_count'])+' 本教材 · '+str(self.data['chunk_count'])+' 个参考片段。以下配套示例不另计为教材。</p>'
  for book in books:body+='<h2>'+html.escape(book['title'])+'</h2>'+self.attribution(book)+'<p>'+html.escape(book['topics'])+'<br>'+ (str(book.get('pages',0))+' 页 PDF' if book['format']=='pdf' else str(book.get('source_files',0))+' 个章节文件')+' · '+str(book['chunks'])+' 个正文片段</p>'
  self.view.setHtml(self.frame(body))
 def open_book(self):
  book=self.chosen()
  if not book:return
  path=ASSETS/'references'/book['file']
  QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)) if book['format']=='pdf' and path.exists() else QUrl(book['source']))
 def search(self):
  query=self.query.text().strip();book_id=self.books.currentData()
  if not query:self.overview();return
  def work(progress,event):
   from chat_style import markdown
   progress('检索公共教材并排版参考片段…');rows=retrieve(ASSETS,query,6,book_id);body='<h2>参考检索 · '+html.escape(query)+'</h2>'
   if not rows:return self.frame(body+'<p>未找到直接匹配的片段，可换用英文术语或更具体的关键词。未命中不代表原书没有该知识点。</p>')
   for row in rows:
    if event.is_set():raise InterruptedError('已停止参考检索。')
    body+='<h2>'+html.escape(row.get('title',''))+'</h2><p>'+html.escape(row['locator'])+'</p>'+self.attribution(row)+markdown(row['text'])
   return self.frame(body)
  self.owner.run_task(work,self.view.setHtml)
