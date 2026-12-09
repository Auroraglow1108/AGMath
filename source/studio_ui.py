"""Bookshelf, reading assistant and independent assessment interface."""
import html, json, math, re, time
from functools import partial
from pathlib import Path
from PySide6.QtCore import QTimer, Qt, QUrl, QSignalBlocker
from PySide6.QtGui import QDesktopServices,QKeySequence,QShortcut
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QPushButton,QLabel,
    QComboBox,QSpinBox,QSlider,QListWidget,QListWidgetItem,QAbstractItemView,QLineEdit,QTextBrowser,
    QPlainTextEdit,QRadioButton,QButtonGroup,QDialog,QMessageBox,QFileDialog,QScrollArea,QInputDialog,QApplication,QFrame,QSizePolicy,QStackedWidget)
import core
import studio_context as context
import studio_exam as exam
from chat_style import markdown
from fullscreen import FullscreenDialog
from layout_jobs import LayoutQueue
from studio_style import StudioComboBox, GlassSurface,fade_in,interface_font,label_role,section_panel,shrink_combo

def button(title, action, primary=False):
    b=QPushButton(title);b.setMinimumHeight(44);b.setProperty('primary',primary);b.clicked.connect(action);return b

def note(text):
    x=QLabel(text);x.setWordWrap(True);return x

def title(text):
    return label_role(note(text),'title')

LAYOUT_MARKER='<!--AGMathLayout5-->'
OPTION_MARKER='<!--AGMathOption-->'
def render_question(question,color,*,defer_math=False,cancelled=None):
    return LAYOUT_MARKER+OPTION_MARKER.join(
        markdown(text,color,defer_math=defer_math,cancelled=cancelled)
        for text in [question['question'],*question['options']])

class LocalMathBrowser(QTextBrowser):
    def loadResource(self,kind,url):
        # Model-controlled Markdown may contain image links. Only our generated math is rendered.
        path=Path(url.toLocalFile()).resolve() if url.isLocalFile() else None
        if path and path.suffix.lower()=='.png' and path.is_relative_to((core.ROOT/'data/math-cache').resolve()):
            return super().loadResource(kind,url)
        return None

from bookshelf_ui import Shelf
from exam_controls import StepCard,CardsGrid,ChoiceRadio,ChoicesGrid

from reading_chat import ReadingChat, BubbleText

STATUS={'ready':'未开始','active':'作答中','sealed':'已锁定 · 待批改','graded':'已批改'}

class ExamPage(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner
        root=QVBoxLayout(self);root.setContentsMargins(0,8,0,0);root.setSpacing(12)
        heading=QHBoxLayout();heading.addWidget(title('自检与考试'),1);root.addLayout(heading)
        self.sections=QStackedWidget();self.create_page=QWidget();self.history_page=QWidget()
        self.sections.addWidget(self.create_page);self.sections.addWidget(self.history_page)
        nav=QHBoxLayout();self.section_group=QButtonGroup(self)
        for index,caption in enumerate(('出卷设置','历史试卷')):
            tab=QPushButton(caption);tab.setObjectName('SectionTab');tab.setCheckable(True);tab.setMinimumHeight(38)
            self.section_group.addButton(tab,index);nav.addWidget(tab)
        self.section_group.button(0).setChecked(True)
        self.section_group.idClicked.connect(self.sections.setCurrentIndex)
        self.sections.currentChanged.connect(lambda i:self.section_group.button(i).setChecked(True))
        nav.addStretch();root.addLayout(nav);root.addWidget(self.sections,1)
        v=QVBoxLayout(self.create_page);v.setContentsMargins(0,0,0,0);v.setSpacing(12)
        self.total=label_role(note(''),'quiet')

        scope,scope_layout=section_panel('教材范围');v.addWidget(scope)
        top=QHBoxLayout();self.book=StudioComboBox();self.mode=StudioComboBox();self.mode.addItems(['按页码','按章节','整本教材'])
        shrink_combo(self.book);self.book.setAccessibleName('出题教材');top.addWidget(self.book,1);top.addWidget(self.mode);scope_layout.addLayout(top)
        self.pages=QLineEdit();self.pages.setPlaceholderText('例如 37-40，45，52-54');scope_layout.addWidget(self.pages)
        self.chapters=QListWidget();self.chapters.setMaximumHeight(155);self.chapters.setSelectionMode(QAbstractItemView.MultiSelection);scope_layout.addWidget(self.chapters)
        self.scope_hint=label_role(note(''),'quiet');scope_layout.addWidget(self.scope_hint)
        amounts=QHBoxLayout();amounts.addWidget(label_role(note('题量与难度'),'section'),1);amounts.addWidget(self.total);v.addLayout(amounts)
        self.counts={};self.setting_cards=[]
        for i,(k,n) in enumerate(zip(exam.KINDS,(3,2,1))):
            card=StepCard(exam.LABELS[k],0,20,n);self.setting_cards.append(card);self.counts[k]=card.spin
        card=StepCard('难度',1,10,4,'1–10');self.setting_cards.append(card);self.difficulty=card.spin
        self.cards_grid=CardsGrid(self.setting_cards);v.addWidget(self.cards_grid)
        options,options_layout=section_panel();v.addWidget(options)
        directions_bar=QHBoxLayout();directions_bar.addWidget(label_role(note('生成设置'),'section'),1);directions_bar.addWidget(button('基础提示词',self.show_base_prompt));options_layout.addLayout(directions_bar)
        self.requirements=QPlainTextEdit();self.requirements.setObjectName('examRequirements');self.requirements.setAccessibleName('出题要求')
        self.requirements.setPlaceholderText('例如：侧重极限与连续，增加含参数的讨论题；少出机械计算题。')
        self.requirements.setMinimumHeight(62);self.requirements.setMaximumHeight(82);self.requirements.setPlainText(exam.generation_requirements());options_layout.addWidget(label_role(note('补充出题要求（选填）'),'quiet'));options_layout.addWidget(self.requirements)
        timing=QHBoxLayout();self.timing=StudioComboBox();self.timing.addItems(['普通自检','限时考试']);timing.addWidget(self.timing)
        self.minutes=QSpinBox();self.minutes.setRange(1,240);self.minutes.setValue(45);self.minutes.setSuffix(' 分钟');self.minutes.hide()
        timing.addWidget(self.minutes);self.timing.currentIndexChanged.connect(lambda i:self.minutes.setVisible(bool(i)))
        timing.addStretch();self.preview_button=button('查看原页',self.preview);timing.addWidget(self.preview_button);self.generate_button=button('生成试卷',self.generate,True);timing.addWidget(self.generate_button);options_layout.addLayout(timing)
        v.addStretch()
        records=QVBoxLayout(self.history_page);records.setContentsMargins(0,0,0,0);records.setSpacing(12)
        self.attempt=StudioComboBox();self.attempt.hide()
        self.attempt_list=QListWidget();self.attempt_list.setObjectName('QuestionMap');self.attempt_list.setAccessibleName('历史试卷')
        self.attempt_list.setMinimumHeight(170);self.attempt_list.setSpacing(4)
        self.attempt_list.currentRowChanged.connect(self.attempt.setCurrentIndex)
        self.attempt_list.itemActivated.connect(lambda _:self.open_current())
        records.addWidget(self.attempt_list,1);self.empty_history=note('暂无历史试卷');records.addWidget(self.empty_history)
        history=QHBoxLayout();history.addStretch();self.recheck=button('重新核对',self.regrade);history.addWidget(self.recheck)
        self.pdf_button=button('导出 PDF',self.export_pdf);history.addWidget(self.pdf_button)
        self.action=button('打开试卷',self.open_current,True);history.addWidget(self.action);records.addLayout(history)
        self.attempt.currentIndexChanged.connect(self.attempt_list.setCurrentRow)
        self.attempt.currentIndexChanged.connect(self.action_state)
        self.mode.currentIndexChanged.connect(self.mode_change);self.book.currentIndexChanged.connect(self.load_chapters);self.mode_change(0)
        self.pages.textChanged.connect(self.update_total);self.chapters.itemSelectionChanged.connect(self.update_total)
        for spin in self.counts.values():spin.valueChanged.connect(self.update_total)
        self.apply_theme(getattr(owner,'light',False));self.update_total()
    def update_total(self,*_):
        total=sum(spin.value() for spin in self.counts.values())
        self.total.setText(f'共 {total} 题'+(' · 每卷 1–20 题' if not 1<=total<=20 else ''))
        try:
            _,pages,_=self.range()
            self.scope_hint.setText(f'范围已选定 · {len(pages)} 个 PDF 页')
        except (ValueError,FileNotFoundError,StopIteration) as error:
            self.scope_hint.setText('请输入原题所在的 PDF 页码。' if self.mode.currentIndex()==0 and self.book.currentData() and not self.pages.text().strip() else str(error))
            ready=False
        else:ready=True
        self.preview_button.setEnabled(ready)
        self.generate_button.setEnabled(ready and 1<=total<=20)
    def apply_theme(self,light):
        for card in self.setting_cards:card.apply_theme(light)
    def show_base_prompt(self):
        from exam_prompts import BASE_PROMPT
        dialog=QDialog(self);dialog.setWindowTitle('基础命题提示词');area=self.screen().availableGeometry()
        dialog.resize(min(760,area.width()-40),min(680,area.height()-60));dialog.setSizeGripEnabled(True)
        layout=QVBoxLayout(dialog);layout.setContentsMargins(24,20,24,20);layout.setSpacing(12)
        layout.addWidget(title('基础命题提示词'))
        text=QPlainTextEdit();text.setPlainText(BASE_PROMPT);text.setReadOnly(True);layout.addWidget(text,1)
        actions=QHBoxLayout();actions.addWidget(button('复制提示词',lambda:QApplication.clipboard().setText(BASE_PROMPT)));actions.addStretch();actions.addWidget(button('关闭',dialog.accept,True));layout.addLayout(actions)
        dialog.exec()
    def refresh(self):
        bid=self.book.currentData() or getattr(self.owner,'bid',None);self.book.blockSignals(True);self.book.clear()
        for b in core.books():self.book.addItem(b['title'],b['id'])
        n=self.book.findData(bid)
        if n>=0:self.book.setCurrentIndex(n)
        self.book.blockSignals(False);self.load_chapters()
        ident=self.attempt.currentData()
        with QSignalBlocker(self.attempt),QSignalBlocker(self.attempt_list):
            self.attempt.clear();self.attempt_list.clear()
            for r in exam.attempts():
                state=exam.view(r['id'])['status'] if r['status']=='active' else r['status']
                caption=r['title']+'   ·   '+STATUS[state]+'   ·   '+time.strftime('%m-%d %H:%M',time.localtime(r['started']))
                self.attempt.addItem(caption,r['id'])
                item=QListWidgetItem(caption);item.setToolTip(json.loads(r['config']).get('requirements',''));self.attempt_list.addItem(item)
            row=max(0,self.attempt.findData(ident)) if self.attempt.count() else -1
            self.attempt.setCurrentIndex(row);self.attempt_list.setCurrentRow(row)
        self.empty_history.setVisible(not self.attempt.count())
        self.action_state()
    def open_history(self,ident=None):
        self.refresh();self.sections.setCurrentWidget(self.history_page)
        index=self.attempt.findData(ident)
        if index>=0:self.attempt.setCurrentIndex(index)

    def action_state(self,*_):
        ident=self.attempt.currentData();self.action.setEnabled(bool(ident));self.pdf_button.setEnabled(bool(ident));self.recheck.setEnabled(bool(ident and exam.view(ident)['status']=='graded'))
    def export_pdf(self):
        ident=self.attempt.currentData()
        if not ident:return
        include=False
        if exam.view(ident)['status']=='graded':
            choice,ok=QInputDialog.getItem(self,'导出试卷','内容',['试卷（无答案）','试卷与解析'],0,False)
            if not ok:return
            include=choice=='试卷与解析'
        path,_=QFileDialog.getSaveFileName(self,'导出试卷 PDF',str(core.ROOT/'reports'/('自检试卷与解析.pdf' if include else '自检试卷.pdf')),'PDF (*.pdf)')
        if not path:return
        from exam_pdf import export_exam
        self.owner.run_task(lambda p,e:export_exam(ident,path,include,p,e),lambda _:self.owner.note('PDF 已导出。'))
    def regrade(self):
        ident=self.attempt.currentData()
        if ident and exam.view(ident)['status']=='graded':self.owner.run_task(lambda p,e:exam.grade(ident,e,p,True),self.show_report)
    def mode_change(self,i):
        self.chapters.setVisible(i==1);self.pages.setVisible(i==0);self.update_total()
    def load_chapters(self,*_):
        bid=self.book.currentData()
        old={tuple(x.data(Qt.UserRole)) for x in self.chapters.selectedItems()} if getattr(self,'chapter_book',None)==bid else set()
        self.chapter_book=bid
        with QSignalBlocker(self.chapters):
            self.chapters.clear()
            if bid:
                for name,start,end in context.chapters(core.book(bid)):
                    x=QListWidgetItem(f'{name} · PDF {start}–{end}');x.setData(Qt.UserRole,(name,start,end));self.chapters.addItem(x)
                    if (name,start,end) in old:x.setSelected(True)
        self.update_total()
    def from_reader(self,bid,page,chapter=False):
        self.sections.setCurrentWidget(self.create_page);self.refresh();self.book.setCurrentIndex(self.book.findData(bid));self.mode.setCurrentIndex(0);self.pages.setText(str(page))
        if chapter:
            choices=[]
            for i in range(self.chapters.count()):
                item=self.chapters.item(i);_,start,end=item.data(Qt.UserRole)
                if start<=page<=end:choices.append((end-start,-start,i))
            if choices:
                self.chapters.clearSelection();self.chapters.item(min(choices)[2]).setSelected(True);self.mode.setCurrentIndex(1)
    def range(self):
        bid=self.book.currentData()
        if not bid:raise ValueError('先从书架打开或导入教材。')
        b=core.book(bid)
        if self.mode.currentIndex()==2:return b,list(range(1,b['pages']+1)),['整本教材']
        if self.mode.currentIndex()==1:
            entries=[x.data(Qt.UserRole) for x in self.chapters.selectedItems()]
            if not entries:raise ValueError('请选择一章或多章；没有目录时可按页码。')
            return b,context.selected_pages(b,[(s,e) for _,s,e in entries]),[f'{t} · PDF {s}–{e}' for t,s,e in entries]
        pages=context.parse_scope(b,self.pages.text())
        return b,pages,['PDF '+self.pages.text().strip()]
    def preview(self):
        try:b,pages,_=self.range();self.owner.open_studio_page(b['id'],pages[0])
        except ValueError as e:self.owner.note(str(e))
    def generate(self):
        try:b,pages,labels=self.range()
        except ValueError as e:self.owner.note(str(e));return
        counts={k:v.value() for k,v in self.counts.items()};difficulty=self.difficulty.value();minutes=self.minutes.value() if self.timing.currentIndex() else 0
        if not 1<=sum(counts.values())<=20:self.owner.note('每套请设置 1–20 题。');return
        try:
            from exam_requirements import normalize
            requirements=normalize(self.requirements.toPlainText())
        except ValueError as e:self.owner.note(str(e));return
        exam.generation_requirements(requirements)
        def work(progress,event):
            return exam.generate(b,pages,labels,counts,difficulty,minutes,event,progress,requirements)
        def done(ident):
            self.refresh();self.attempt.setCurrentIndex(self.attempt.findData(ident));self.owner.status.setText('试卷已生成')
        self.owner.run_task(work,done)
    def open_current(self):
        ident=self.attempt.currentData()
        if not ident:return
        data=exam.view(ident)
        if data['status']=='graded':self.show_report(data['report']);return
        if data['status']=='sealed':self.grade(ident);return
        if data['status']=='ready':
            if QMessageBox.question(self,'开始作答','现在开始作答？限时考试将在确认后开始计时。')!=QMessageBox.Yes:return
            try:exam.begin(ident)
            except ValueError as error:self.owner.note(str(error));return
        self.show_paper(ident)
    def resume_timed(self):
        ident=exam.active_timed()
        if not ident:return
        self.show_paper(ident)
    def show_paper(self,ident):
        data=exam.view(ident)
        if data['status']=='active':
            PaperDialog(self.owner,data).exec()
        self.refresh();self.attempt.setCurrentIndex(self.attempt.findData(ident))
        if exam.view(ident)['status']=='sealed':self.grade(ident)
    def grade(self,ident):
        self.owner.run_task(lambda p,e:exam.grade(ident,e,p),self.show_report)
    def show_report(self,rid):
        self.refresh()
        with core.connection() as c:r=c.execute('SELECT result,book FROM reports WHERE id=?',(rid,)).fetchone()
        if r:self.owner.bid=r['book'];self.owner.show_new_report((rid,json.loads(r['result'])))

class PaperDialog(FullscreenDialog):
    def __init__(self,owner,data,rendered=None):
        super().__init__(owner);self.setWindowTitle('AGMath · 作答');self.setWindowModality(Qt.ApplicationModal)
        self.id=data['id'];self.deadline=data['deadline'];self.data=data;self.rendered=dict(rendered or {});self.idx=0;self.closed=False;self.loading=False;self.full=bool(self.deadline);self.marks=exam.review_marks(self.id)
        self.layout_queue=LayoutQueue(self)
        self.layout_color='#17202b' if getattr(owner,'light',False) else '#d7dee8'
        self.layout_question=None
        self.visible_layout=None
        if self.full:
            self.setWindowFlag(Qt.WindowStaysOnTopHint,True)
            if owner is not None:self.setScreen(owner.screen())
        area=self.screen().availableGeometry();self.resize(min(1120,area.width()-40),min(820,area.height()-40));self.setSizeGripEnabled(True)
        v=QVBoxLayout(self);v.setContentsMargins(18,17,18,15);v.setSpacing(12)
        head=GlassSurface();top=QHBoxLayout(head);top.setContentsMargins(12,7,12,7)
        top.addWidget(title('限时考试' if self.full else '自检练习'),1)
        self.clock=note('');top.addWidget(self.clock)
        if self.full:
            self.full_button=button('退出全屏',self.toggle_full)
            top.addWidget(self.full_button)
        self.map_toggle=QPushButton('答题卡');self.map_toggle.setCheckable(True);top.addWidget(self.map_toggle);v.addWidget(head)
        self.location=label_role(note(''),'quiet');self.location.setWordWrap(True);v.addWidget(self.location)
        self.answer_scroll=QScrollArea();self.answer_scroll.setWidgetResizable(True);self.answer_scroll.setFrameShape(QFrame.NoFrame);self.answer_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body=QWidget();body.setObjectName('PaperAnswerBody');answer_layout=QVBoxLayout(body);answer_layout.setContentsMargins(0,0,0,0);answer_layout.setSpacing(16);answer_layout.setAlignment(Qt.AlignTop);self.answer_scroll.setWidget(body)
        center=QHBoxLayout();center.setSpacing(12);v.addLayout(center,1)
        self.map_panel=GlassSurface();self.map_panel.setFixedWidth(150);map_layout=QVBoxLayout(self.map_panel);map_layout.setContentsMargins(8,9,8,8)
        self.answered=label_role(note(''),'quiet');map_layout.addWidget(self.answered)
        self.question_map=QListWidget();self.question_map.setObjectName('QuestionMap');self.question_map.setAccessibleName('答题卡题号');map_layout.addWidget(self.question_map,1)
        for _ in data['items']:self.question_map.addItem('')
        self.map_panel.hide();self.map_toggle.toggled.connect(self.map_panel.setVisible)
        center.addWidget(self.map_panel);center.addWidget(self.answer_scroll,1)
        self.question=LocalMathBrowser();self.question.setOpenLinks(False);self.question.document().setDefaultFont(interface_font(17));self.question.setMinimumHeight(65);self.question.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed);answer_layout.addWidget(self.question)
        self.fit_timer=QTimer(self);self.fit_timer.setSingleShot(True);self.fit_timer.setInterval(0);self.fit_timer.timeout.connect(self.fit_question)
        self.group=QButtonGroup(self);option_buttons=[];self.choice_shortcuts=[]
        for letter in 'ABCD':
            option=ChoiceRadio(letter);self.group.addButton(option,ord(letter));option_buttons.append(option)
            browser=BubbleText();browser.document().setDefaultFont(interface_font(16));option.attach_option(browser)
            shortcut=QShortcut(QKeySequence(letter),self)
            shortcut.activated.connect(lambda value=letter:self.select_letter(value))
            shortcut.setAutoRepeat(False)
            self.choice_shortcuts.append(shortcut)
        self.choices=ChoicesGrid(option_buttons,getattr(owner,'light',False))
        self.choices.layoutChanged.connect(self.schedule_fit)
        self.group.idClicked.connect(lambda i:self.save(chr(i)));answer_layout.addWidget(self.choices)
        self.entry=QLineEdit();self.entry.setMinimumHeight(52);self.entry.setMaxLength(4000);self.entry.setPlaceholderText('输入填空答案（分数可用 1/2）');self.entry.textChanged.connect(self.save);answer_layout.addWidget(self.entry)
        photo_row=QHBoxLayout();self.upload=button('上传本题解答照片',self.pick_photo);photo_row.addWidget(self.upload);self.photo=note('');photo_row.addWidget(self.photo,1);answer_layout.addLayout(photo_row);answer_layout.addStretch(0)
        base=GlassSurface();footer=QVBoxLayout(base);footer.setSpacing(5);footer.setContentsMargins(8,7,8,7);nav=QHBoxLayout();nav.addWidget(button('上一题',lambda:self.move(-1)));self.jump=StudioComboBox()
        for q in data['items']:self.jump.addItem('第 '+q['id']+' 题')
        self.jump.currentIndexChanged.connect(self.display);nav.addWidget(self.jump,1);nav.addWidget(button('下一题',lambda:self.move(1)))
        self.question_map.currentRowChanged.connect(self.jump.setCurrentIndex)
        self.mark=QPushButton('标记复查');self.mark.setCheckable(True);self.mark.setMinimumHeight(42);self.mark.clicked.connect(self.toggle_mark);nav.addWidget(self.mark)
        footer.addLayout(nav)
        commands=QHBoxLayout();commands.addWidget(button('清空本题作答',self.clear_answer));commands.addStretch();commands.addWidget(button('整卷交卷',self.submit,True));footer.addLayout(commands)
        v.addWidget(base);self.map_toggle.setChecked(area.width()>=1040)
        self.timer=QTimer(self);self.timer.setInterval(250);self.timer.timeout.connect(self.tick)
        self.display(0);self.timer.start()
        if self.full:self.setWindowState(self.windowState()|Qt.WindowFullScreen)
    def toggle_full(self):
        if self.isFullScreen():
            self.showNormal()
            self.full_button.setText('全屏')
        else:
            self.showFullScreen()
            self.full_button.setText('退出全屏')
    def current(self):return self.data['items'][self.idx]
    def select_letter(self,letter):
        if not self.closed and self.current()['kind']=='choice':
            target=self.group.button(ord(letter));target.click();target.setFocus(Qt.ShortcutFocusReason)
    def move(self,delta):self.jump.setCurrentIndex(max(0,min(len(self.data['items'])-1,self.idx+delta)))
    def display(self,i):
        if i<0:return
        self.loading=True;self.idx=i;q=self.current();k=q['kind'];a=self.data['answers'].get(q['id'],'')
        self.location.setText(f'{self.data["title"]} · 第 {i+1}/{len(self.data["items"])} 题 · {exam.LABELS[k]}')
        self.show_question(q)
        self.choices.setVisible(k=='choice');self.entry.setVisible(k=='blank');self.upload.setVisible(k=='written');self.photo.setVisible(k=='written')
        for shortcut in self.choice_shortcuts:shortcut.setEnabled(k=='choice')
        self.answer_scroll.verticalScrollBar().setValue(0);self.schedule_fit()
        self.group.setExclusive(False)
        for b in self.group.buttons():b.setChecked(b.text()==a)
        self.group.setExclusive(True);self.entry.setText(a if k=='blank' else '')
        self.photo.setText('已上传照片' if k=='written' and a else '尚未上传照片')
        self.loading=False
        self.refresh_map()
    def show_question(self,q):
        qid=q['id']
        if qid==self.layout_question:
            return
        self.layout_question=qid
        self.layout_queue.cancel()
        if qid in self.rendered:
            self.apply_question_layout(self.rendered[qid])
            return
        preview=render_question(q,self.layout_color,defer_math=True)
        self.apply_question_layout(preview)
        def work(cancelled,publish):
            publish(render_question(q,self.layout_color,cancelled=cancelled))
        def ready(content):
            if not self.closed:
                self.rendered[qid]=content
                self.apply_question_layout(content)
        self.layout_queue.submit(work,ready)
    def apply_question_layout(self,content):
        q=self.current()
        key=q['id'],content
        if key==self.visible_layout:
            return
        self.visible_layout=key
        html_parts=content.removeprefix(LAYOUT_MARKER).split(OPTION_MARKER)
        self.question.setHtml(html_parts[0])
        if q['kind']=='choice':
            for index,button in enumerate(self.choices.buttons):
                text=q['options'][index]
                body=html_parts[index+1] if len(html_parts)>index+1 else '<p>'+html.escape(text)+'</p>'
                button.option.set_content(body)
                button.setAccessibleName(f'选项 {button.text()} · {text}')
        self.schedule_fit()
    def refresh_map(self):
        answered=0
        for i,q in enumerate(self.data['items']):
            active=bool(self.data['answers'].get(q['id'],'').strip());answered+=int(active)
            marked='  ★' if q['id'] in self.marks else ''
            self.question_map.item(i).setText(f'{i+1:02d}   '+('已答' if active else '未答')+marked)
        self.answered.setText(f'已答 {answered} / {len(self.data["items"])}')
        with QSignalBlocker(self.question_map):self.question_map.setCurrentRow(self.idx)
        self.mark.setChecked(self.current()['id'] in self.marks)
        self.mark.setText('取消标记' if self.mark.isChecked() else '标记复查')
    def toggle_mark(self,checked):
        qid=self.current()['id']
        if exam.mark_for_review(self.id,qid,checked):
            if checked:self.marks.add(qid)
            else:self.marks.discard(qid)
        else:self.tick()
        self.refresh_map()
    def fit_question(self):
        if self.closed:return
        self.question.document().setTextWidth(max(220,self.question.viewport().width()-15))
        self.question.setFixedHeight(max(65,min(650,round(self.question.document().size().height()+28))))
    def schedule_fit(self):
        if not self.closed:self.fit_timer.start()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'fit_timer'):self.schedule_fit()
    def save(self,value):
        if self.loading or self.closed:return
        ident=self.current()['id']
        if exam.save(self.id,ident,value):self.data['answers'][ident]=value;self.refresh_map()
        else:self.tick()
    def clear_answer(self):
        self.save('')
        if not self.closed:self.display(self.idx)
    def pick_photo(self):
        if self.closed:return
        dialog=QFileDialog(self,'上传本题解答照片',str(core.ROOT),'图片 (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)')
        dialog.setOption(QFileDialog.DontUseNativeDialog,True);dialog.setFileMode(QFileDialog.ExistingFile)
        if not dialog.exec() or self.closed:return
        source=Path(dialog.selectedFiles()[0])
        try:
            from PIL import Image,ImageOps
            import hashlib,io
            if source.stat().st_size>25*1024*1024:raise ValueError('请选择 25 MB 以内的单张照片。')
            with Image.open(source) as raw:
                if raw.width*raw.height>30_000_000:raise ValueError('照片像素过大，请裁剪后上传。')
                im=ImageOps.exif_transpose(raw).convert('RGB');im.thumbnail((2100,2100));buf=io.BytesIO();im.save(buf,format='PNG')
            data=buf.getvalue();target=core.ROOT/'submissions'/('studio-'+hashlib.sha256(data).hexdigest()+'.png')
            if not target.exists():target.write_bytes(data)
            self.save(str(target))
            if not self.closed:self.display(self.idx)
        except Exception as e:QMessageBox.warning(self,'未上传照片',str(e))
    def tick(self):
        if self.closed:return
        if self.deadline is None:self.clock.setText('不限时');return
        remaining=max(0,math.ceil(self.deadline-time.time()))
        self.clock.setText(f'剩余 {remaining//60:02d}:{remaining%60:02d}')
        if remaining==0:self.finish()
    def submit(self):
        if self.closed:return
        if QMessageBox.question(self,'整卷交卷','交卷后将锁定所有作答，未答题按未作答处理。现在交卷？')==QMessageBox.Yes:self.finish()
    def finish(self):
        if self.closed:return
        exam.seal(self.id);self.closed=True;self.layout_queue.cancel();self.timer.stop();self.fit_timer.stop()
        for child in self.findChildren(QDialog):
            if child.isVisible():child.reject()
        self.accept()
    def reject(self):
        if self.closed:super().reject();return
        if QMessageBox.question(self,'结束作答','关闭作答窗口会锁定并交卷。是否结束？')==QMessageBox.Yes:self.finish()
