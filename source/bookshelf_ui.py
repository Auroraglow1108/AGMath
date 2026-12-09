"""Centered, cover-led bookshelf with a reading and activity overview."""
import re
from PySide6.QtCore import QEvent, QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import (QComboBox,QGridLayout,QHBoxLayout,QLabel,QLineEdit,QProgressBar,
                               QPushButton,QScrollArea,QSizePolicy,QVBoxLayout,QWidget)
import core
from studio_style import StudioComboBox, GlassSurface, interface_font, label_role, motion_enabled, palette


def cover_path(book):
    return core.ROOT/'data/covers'/(book['id']+'.png')


def make_cover(book):
    target = cover_path(book)
    target.parent.mkdir(exist_ok=True)
    if not target.exists():
        with core.fitz.open(book['path']) as pdf:
            page = pdf[0]
            scale = min(1.4, 680/max(page.rect.width,page.rect.height))
            page.get_pixmap(matrix=core.fitz.Matrix(scale,scale),alpha=False).save(target)
    return target


def book_label(title):
    title, _, attribution = title.partition(' · ')
    if title.isascii():
        return title, attribution
    remark = re.search(r'[（(]([^）)]+)[）)]', title)
    band = re.search(r'([上下]册)$', title)
    parts = [remark[1] if remark else '', band[1] if band else '', attribution]
    if remark:title=title[:remark.start()]+title[remark.end():]
    if band:title=title.removesuffix(band[1])
    return title.strip(), ' · '.join(x for x in parts if x)


class BookTile(QPushButton):
    def __init__(self, book, image, open_book, parent):
        super().__init__(parent)
        self.book = book
        self.image = image
        self.book_title, self.meta = book_label(book['title'])
        self.cover = QPixmap()
        self.tint = image.toImage().scaled(1,1,Qt.IgnoreAspectRatio,Qt.SmoothTransformation).pixelColor(0,0) if not image.isNull() else QColor('#91b5ad')
        self.position = 0
        self.hover_amount = 0.
        self.point = QPointF()
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(165)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.animate)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName('阅读 '+book['title'])
        self.setToolTip(book['title'])
        self.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)
        self.clicked.connect(lambda: open_book(book['id'],None))
        self.pressed.connect(self.update)
        self.released.connect(self.update)

    def animate(self, value):
        self.hover_amount = float(value)
        self.update()

    def move_hover(self, value):
        self.motion.stop()
        if motion_enabled(self):
            self.motion.setStartValue(self.hover_amount)
            self.motion.setEndValue(value)
            self.motion.start()
        else:self.animate(value)

    def enterEvent(self,event):
        self.point = event.position()
        self.move_hover(1.)
        super().enterEvent(event)

    def leaveEvent(self,event):
        self.move_hover(0.)
        super().leaveEvent(event)

    def mouseMoveEvent(self,event):
        if motion_enabled(self):
            self.point = event.position()
            self.update()
        super().mouseMoveEvent(event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        ratio = self.devicePixelRatioF()
        self.cover = self.image.scaled(round((self.width()-45)*ratio),round((self.height()-111)*ratio),Qt.KeepAspectRatio,Qt.SmoothTransformation)
        self.cover.setDevicePixelRatio(ratio)

    def paintEvent(self,event):
        light = getattr(self.window(),'light',False)
        p = palette(light)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        lift = 2*self.hover_amount if motion_enabled(self) else 0
        press = 1 if self.isDown() and motion_enabled(self) else 0
        panel = QRectF(self.rect()).adjusted(1,3-lift+press,-1,-4-lift+press)
        path=QPainterPath();path.addRoundedRect(panel,13,13)
        shadow = QColor('#182d44');shadow.setAlpha(14+round(18*self.hover_amount))
        painter.setPen(Qt.NoPen);painter.setBrush(shadow);painter.drawRoundedRect(panel.translated(0,3),13,13)
        fill=QLinearGradient(panel.topLeft(),panel.bottomLeft())
        fill.setColorAt(0,QColor(p['glass_top']))
        fill.setColorAt(1,QColor(p['surface']))
        painter.fillPath(path,fill)
        well=panel.adjusted(8,8,-8,-76)
        opening=QPainterPath();opening.addRoundedRect(well,9,9)
        backing=QLinearGradient(well.topLeft(),well.bottomRight())
        backing.setColorAt(0,QColor(p['soft']))
        backing.setColorAt(1,QColor(p['desk']))
        painter.fillPath(opening,backing)
        tone=QColor(self.tint);tone.setAlpha(35 if light else 63)
        painter.fillPath(opening,tone)
        if self.hover_amount:
            center=self.point if motion_enabled(self) else panel.topLeft()+QPointF(panel.width()/2,24)
            glow=QRadialGradient(center,115)
            peak=QColor('#73c6b6' if light else '#9ddace');peak.setAlpha(round(43*self.hover_amount))
            glow.setColorAt(0,peak);glow.setColorAt(1,QColor(peak.red(),peak.green(),peak.blue(),0))
            painter.fillPath(path,glow)
        outline=p['focus'] if self.hasFocus() or self.hover_amount>.5 else p['edge']
        painter.setBrush(Qt.NoBrush);painter.setPen(QPen(QColor(outline),1));painter.drawPath(path)
        if not self.cover.isNull():
            size=self.cover.deviceIndependentSize();w,h=size.width(),size.height()
            base=QRectF(well.center().x()-w/2,well.center().y()-h/2,w,h)
            painter.setPen(Qt.NoPen);painter.setBrush(QColor(17,35,38,40));painter.drawRoundedRect(base.translated(2,4),3,3)
            painter.drawPixmap(base,self.cover,QRectF(self.cover.rect()))
        title_rect=QRectF(panel.left()+12,panel.bottom()-67,panel.width()-24,41)
        title_font=interface_font(16);title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font);painter.setPen(QColor(p['ink']))
        painter.save();painter.setClipRect(title_rect);painter.drawText(title_rect,Qt.AlignTop|Qt.TextWordWrap,self.book_title);painter.restore()
        painter.setFont(interface_font(12));painter.setPen(QColor(p['muted']))
        pages=f'{self.book["pages"]} 页'
        page_width=painter.fontMetrics().horizontalAdvance(pages)
        meta=QRectF(panel.left()+12,panel.bottom()-26,panel.width()-24,19)
        painter.drawText(meta,Qt.AlignRight|Qt.AlignVCenter,pages)
        painter.drawText(meta.adjusted(0,0,-page_width-7,0),Qt.AlignVCenter,
                         painter.fontMetrics().elidedText(self.meta,Qt.ElideRight,max(0,round(meta.width()-page_width-7))))
        if self.position:
            width=panel.width()-24
            rail=QRectF(panel.left()+12,panel.bottom()-5,width,2)
            painter.setPen(Qt.NoPen);painter.setBrush(QColor(p['soft']));painter.drawRoundedRect(rail,1,1)
            rail.setWidth(width*min(1,self.position/self.book['pages']))
            painter.setBrush(QColor(p['accent']));painter.drawRoundedRect(rail,1,1)


class ReadingFeature(GlassSurface):
    """A restrained graph-paper pattern under the featured textbook."""
    def __init__(self):
        super().__init__(feature=True)

    def paintEvent(self,event):
        super().paintEvent(event)
        painter=QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        panel=QRectF(self.rect()).adjusted(2,2,-2,-3)
        mask=QPainterPath();mask.addRoundedRect(panel,20,20);painter.setClipPath(mask)
        center=QPointF(panel.right()-12,panel.bottom()+13)
        light=getattr(self.window(),'light',False)
        color=QColor(palette(light)['accent']);color.setAlpha(28 if light else 45)
        painter.setPen(QPen(color,1))
        for radius in range(57,210,24):
            painter.drawEllipse(center,radius,radius)


class Shelf(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner=owner
        self.rows=[];self.rows_by_id={};self.positions={};self.tiles={};self.cards=[]
        self.resume_target=None;self.recent_target=None;self.signature=None
        self.needs_first_layout=True
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0)
        self.scroll=QScrollArea();self.scroll.setObjectName('ShelfScroll');self.scroll.setWidgetResizable(True);self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Keep the viewport width stable as the first layout changes the available scroll range.
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.scroll.verticalScrollBar().setSingleStep(38)
        outer.addWidget(self.scroll)
        pane=QWidget();pane.setObjectName('ShelfGrid');self.scroll.setWidget(pane);self.scroll.viewport().setAutoFillBackground(False)
        middle=QHBoxLayout(pane);middle.setContentsMargins(4,7,4,14)
        middle.setSizeConstraint(QHBoxLayout.SetMinimumSize)
        self.content=QWidget();middle.addStretch(1);middle.addWidget(self.content);middle.addStretch(1)
        stack=QVBoxLayout(self.content);stack.setContentsMargins(0,0,0,0);stack.setSpacing(15)
        self.name=label_role(QLabel('书架'),'title');stack.addWidget(self.name)
        self.hero_row=QHBoxLayout();self.hero_row.setSpacing(12);stack.addLayout(self.hero_row)
        self.resume=ReadingFeature();hero=QHBoxLayout(self.resume);hero.setContentsMargins(23,15,23,15);hero.setSpacing(20)
        words=QVBoxLayout();words.setSpacing(5);hero.addLayout(words,1)
        self.resume_caption=label_role(QLabel('上次阅读'),'quiet');words.addWidget(self.resume_caption)
        self.resume_text=label_role(QLabel(),'featured');self.resume_text.setWordWrap(True);self.resume_text.setMinimumWidth(0);words.addWidget(self.resume_text)
        self.resume_context=label_role(QLabel(),'quiet');self.resume_context.setWordWrap(True);self.resume_context.setMinimumWidth(0);words.addWidget(self.resume_context)
        self.reading_progress=QProgressBar();self.reading_progress.setObjectName('ReadingProgress');self.reading_progress.setTextVisible(False);self.reading_progress.setFixedHeight(5);self.reading_progress.setMaximumWidth(380);self.reading_progress.setAccessibleName('上次阅读进度');words.addWidget(self.reading_progress)
        line=QHBoxLayout();line.setContentsMargins(0,4,0,0);self.resume_button=QPushButton('继续阅读  ›');self.resume_button.setMinimumHeight(37);self.resume_button.setProperty('primary',True);self.resume_button.clicked.connect(self.open_resume);line.addWidget(self.resume_button);line.addStretch();words.addLayout(line)
        self.cover=QLabel();self.cover.setFixedSize(90,128);self.cover.setAlignment(Qt.AlignCenter);hero.addWidget(self.cover,0,Qt.AlignVCenter)
        self.hero_row.addWidget(self.resume,3)
        self.recent=GlassSurface();actions=QVBoxLayout(self.recent);actions.setContentsMargins(18,15,18,15);actions.setSpacing(8)
        self.recent_type=label_role(QLabel('最近学习'),'quiet');actions.addWidget(self.recent_type)
        self.recent_text=label_role(QLabel(),'section');self.recent_text.setMinimumWidth(0);self.recent_text.setWordWrap(True);actions.addWidget(self.recent_text,1)
        self.recent_button=QPushButton('打开');self.recent_button.clicked.connect(self.open_recent);actions.addWidget(self.recent_button,0,Qt.AlignLeft)
        self.hero_row.addWidget(self.recent,1)
        self.tools=QWidget();toolbar=QHBoxLayout(self.tools);toolbar.setContentsMargins(0,0,0,0);toolbar.setSpacing(8)
        self.info=label_role(QLabel(),'section');toolbar.addWidget(self.info);toolbar.addStretch()
        self.filter=StudioComboBox();self.filter.addItems(['全部','已打开','内置','已导入']);self.filter.setAccessibleName('筛选教材');self.filter.currentIndexChanged.connect(self.filter_books);toolbar.addWidget(self.filter)
        self.search=QLineEdit();self.search.setPlaceholderText('搜索书名');self.search.setAccessibleName('搜索书名');self.search.setClearButtonEnabled(True);self.search.setMinimumWidth(78);self.search.setMaximumWidth(220);self.search.textChanged.connect(self.filter_books);toolbar.addWidget(self.search)
        self.add=QPushButton('添加教材');self.add.setProperty('primary',True);self.add.clicked.connect(owner.import_book);toolbar.addWidget(self.add);stack.addWidget(self.tools)
        self.grid=QGridLayout();self.grid.setSpacing(16);self.grid.setAlignment(Qt.AlignLeft|Qt.AlignTop);stack.addLayout(self.grid)
        self.empty=label_role(QLabel(),'quiet');self.empty.setMinimumHeight(70);self.empty.setAlignment(Qt.AlignCenter);stack.addWidget(self.empty);self.empty.hide()
        stack.addStretch(1)
        self.relayout=QTimer(self);self.relayout.setSingleShot(True);self.relayout.setInterval(32);self.relayout.timeout.connect(self.layout_books)
        self.scroll.viewport().installEventFilter(self)

    def showEvent(self,event):
        self.needs_first_layout=True
        super().showEvent(event)

    def eventFilter(self,obj,event):
        if obj is self.scroll.viewport():
            if event.type()==QEvent.Resize:
                self.relayout.start()
            elif event.type()==QEvent.Paint and self.needs_first_layout:
                # The viewport gets its real width later than the shelf's show event.
                self.needs_first_layout=False
                self.relayout.stop()
                self.layout_books()
                self.content.layout().activate()
                self.scroll.widget().layout().activate()
        return super().eventFilter(obj,event)

    def refresh(self,*_):
        with core.connection() as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS studio_shelf(key TEXT PRIMARY KEY,book TEXT)')
            self.linked=dict(conn.execute('SELECT book,key FROM studio_shelf'))
            conn.execute('CREATE TABLE IF NOT EXISTS studio_positions(book TEXT PRIMARY KEY,page INTEGER)')
            ordered=list(conn.execute('SELECT book,page FROM studio_positions ORDER BY rowid DESC'))
            reports=conn.execute("SELECT id,book,result,strftime('%s',created) FROM reports ORDER BY id DESC LIMIT 30").fetchall()
        self.positions=dict(ordered)
        order=['course-analysis','course-linear','ecnu-1','ecnu-2','fudan-1','fudan-2','tj-1','tj-2','tj-linear','lebl','openstax']
        rank={name:i for i,name in enumerate(order)}
        self.rows=sorted(core.books(),key=lambda b:(rank.get(self.linked.get(b['id']),len(order)),b['title']))
        self.rows_by_id={b['id']:b for b in self.rows}
        for ident in self.tiles.keys()-self.rows_by_id.keys():self.tiles.pop(ident)[1].deleteLater()
        self.resume_target=next(((ident,page) for ident,page in ordered if ident in self.rows_by_id),None)
        if self.resume_target:
            from reading_context import chapter_at
            book=self.rows_by_id[self.resume_target[0]];page=self.resume_target[1];title,meta=book_label(book['title'])
            self.resume_text.setText(' · '.join(filter(None,(title,meta))))
            chapter=chapter_at(book,page)
            suffix=' · '+chapter['title'] if chapter else ''
            self.resume_context.setText(f'PDF {page} / {book["pages"]}'+suffix)
            self.reading_progress.setRange(0,book['pages']);self.reading_progress.setValue(page)
            pix=QPixmap(str(cover_path(book)));self.cover.setPixmap(pix.scaled(90,128,Qt.KeepAspectRatio,Qt.SmoothTransformation) if not pix.isNull() else pix)
        else:
            self.cover.clear();self.resume_text.setText('开始阅读');self.resume_context.setText('从下方选择一本教材')
        self.resume_button.setVisible(bool(self.resume_target));self.resume_caption.setVisible(bool(self.resume_target));self.reading_progress.setVisible(bool(self.resume_target))
        self.refresh_recent(reports)
        self.layout_books()

    def refresh_recent(self,reports):
        import json
        import studio_exam
        self.recent_target=None
        attempts=studio_exam.attempts()
        attempt=attempts[0] if attempts else None
        for rid,bid,raw,created in reports:
            try:result=json.loads(raw)
            except (TypeError,ValueError):continue
            if result.get('superseded') or result.get('test_fixture') or result.get('selection_kind')=='ai_self_check':continue
            if not attempt or float(created or 0)>=int(attempt['started']):
                self.recent_target=('report',rid);self.recent_type.setText('最近批改')
                self.recent_text.setText(self.rows_by_id.get(bid,{}).get('title','查看批改结果'));self.recent_button.setText('查看批改  ›')
            break
        if self.recent_target is None and attempt:
            self.recent_target=('exam',attempt['id']);self.recent_type.setText('最近试卷')
            self.recent_text.setText(attempt['title']);self.recent_button.setText('查看试卷  ›')
        if self.recent_target is None:
            self.recent_type.setText('自检与考试');self.recent_text.setText('按教材章节生成练习');self.recent_button.setText('进入自检  ›')

    def open_resume(self):
        if self.resume_target:self.owner.open_studio_page(*self.resume_target)

    def open_recent(self):
        target=self.recent_target
        if target and target[0]=='report':
            self.owner.reload_history();self.owner.history.setCurrentIndex(self.owner.history.findData(target[1]))
            self.owner.load_history();self.owner.tabs.setCurrentWidget(self.owner.report_tab)
        else:
            self.owner.tabs.setCurrentWidget(self.owner.exam_page)
            if target:self.owner.exam_page.open_history(target[1])

    def filter_books(self,*_):self.layout_books()

    def layout_books(self):
        width=max(1,min(1250,self.scroll.viewport().width()-14))
        self.content.setFixedWidth(width)
        mode=self.filter.currentIndex();query=self.search.text().strip().casefold()
        books=[b for b in self.rows if query in b['title'].casefold() and (mode==0 or mode==1 and b['id'] in self.positions or mode==2 and b['id'] in self.linked or mode==3 and b['id'] not in self.linked)]
        self.info.setText(f'{len(books)} 本教材')
        self.hero_row.setDirection(QHBoxLayout.LeftToRight if width>=660 else QHBoxLayout.TopToBottom);self.cover.setVisible(width>=430 and bool(self.resume_target))
        columns=max(1,min(5,(width+16)//190));card_width=min(245,(width-(columns-1)*16)//columns)
        span=columns*card_width+16*(columns-1)
        inset=max(0,(width-span)//2)
        self.grid.setContentsMargins(inset,0,inset,0)
        specs=tuple((b['id'],b['title'],cover_path(b).is_file()) for b in books)
        signature=(columns,card_width,specs,tuple(self.positions.get(b['id'],0) for b in books))
        if signature==self.signature:return
        self.signature=signature
        while self.grid.count():
            widget=self.grid.takeAt(0).widget()
            if widget:widget.hide()
        self.cards=[]
        for i,(book,spec) in enumerate(zip(books,specs)):
            entry=self.tiles.get(book['id'])
            if not entry or entry[0]!=spec:
                if entry:entry[1].deleteLater()
                image=QPixmap(str(cover_path(book))) if spec[2] else self.owner.windowIcon().pixmap(78,78)
                tile=BookTile(book,image,self.owner.open_studio_page,self.content)
                self.tiles[book['id']]=(spec,tile)
            else:tile=entry[1]
            tile.position=self.positions.get(book['id'],0)
            tile.setFixedSize(card_width, min(342,card_width+105));tile.update()
            self.grid.addWidget(tile,i//columns,i%columns)
            tile.show()
            self.cards.append(tile)
        self.empty.setText('没有匹配的教材' if self.rows else '添加 PDF 教材后即可在这里阅读')
        self.empty.setVisible(not bool(books))
