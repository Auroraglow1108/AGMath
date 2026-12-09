"""Rounded, continuous reading conversations, with scoped textbook evidence."""
import html
import re
import sqlite3

from PySide6.QtCore import Qt, QSize, QTimer, QUrl
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel,
                             QPushButton, QScrollArea, QSizePolicy, QTextBrowser,
                             QToolButton, QVBoxLayout, QWidget)

import core
import chat_sessions
import reading_store as store
from chat_style import ChatComposer, PulseIndicator, chat_actions, confirm_clear_chat, markdown, pick_saved_chat
from layout_jobs import LayoutQueue
from reading_context import chapter_at, scope_at
from studio_style import StudioComboBox, interface_font, label_role, palette


class BubbleText(QTextBrowser):
    """Size text to its document, leaving scrolling to the conversation."""
    def __init__(self):
        super().__init__()
        self.source_html = None
        self.displayed_layout = None
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.document().setDocumentMargin(0)
        self.setMinimumWidth(0)
        self.document().documentLayout().documentSizeChanged.connect(self.fit_height)

    def set_content(self, content):
        self.source_html = content
        self.layout_content()

    def layout_content(self):
        if self.source_html is None:
            return
        width = max(80, self.viewport().width() - 2)
        layout = (self.source_html, width)
        if layout == self.displayed_layout:
            return
        self.displayed_layout = layout
        # Resize generated math pictures proportionally when the split is dragged.
        def size_image(match):
            w, h = int(match[1]), int(match[2])
            scale = min(1, width / max(1, w))
            return f'width="{max(1, int(w*scale))}" height="{max(1, int(h*scale))}"'
        content = re.sub(r'width="(\d+)" height="(\d+)"', size_image, self.source_html)
        self.setHtml(content)
        self.document().setTextWidth(width)
        self.fit_height()

    def fit_height(self, *_):
        extra = self.horizontalScrollBar().sizeHint().height() if self.horizontalScrollBar().isVisible() else 0
        self.setFixedHeight(max(28, int(self.document().size().height()) + 5 + extra))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self.layout_content()

    def loadResource(self, kind, url):
        # Only locally generated formula pictures are allowed inside model text.
        from pathlib import Path
        path = Path(url.toLocalFile()).resolve() if url.isLocalFile() else None
        if path and path.suffix.lower() == '.png' and path.is_relative_to((core.ROOT/'data/math-cache').resolve()):
            return super().loadResource(kind, url)
        return None


class MessageBubble(QWidget):
    def __init__(self, role, text, caption, light, jump, citations=(), pending=False, *, profile=None, avatar=None):
        super().__init__()
        self.role, self.text, self.light = role, text, light
        row = QHBoxLayout(self)
        row.setContentsMargins(2, 3, 2, 9)
        row.setSpacing(8)
        portrait = QLabel()
        portrait.setFixedSize(34,34)
        portrait.setAlignment(Qt.AlignCenter)
        portrait.setAccessibleName('用户头像' if role=='user' else 'AGMath 头像')
        if avatar is not None:portrait.setPixmap(avatar)
        self.frame = QFrame()
        self.frame.setObjectName('ReadingBubble')
        self.frame.setAttribute(Qt.WA_StyledBackground, True)
        self.frame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        box = QVBoxLayout(self.frame)
        box.setContentsMargins(13, 10, 13, 10)
        box.setSpacing(7)
        header = QHBoxLayout()
        nickname = (profile or {}).get('name','')
        self.name = QLabel((nickname or '你') if role == 'user' else 'AGMath')
        self.name.setTextFormat(Qt.PlainText)
        self.name.setStyleSheet('font-family:"Inter Variable Text","Microsoft YaHei UI";font-size:14px;font-weight:600;background:transparent')
        header.addWidget(self.name)
        header.addStretch()
        meta = QLabel(caption)
        meta.setWordWrap(True)
        meta.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        meta.setStyleSheet('font-size:12px;background:transparent')
        header.addWidget(meta, 1)
        box.addLayout(header)
        self.body = BubbleText()
        self.body.document().setDefaultFont(interface_font(16))
        self.body.anchorClicked.connect(jump)
        box.addWidget(self.body)
        if role == 'user':
            self.body.set_content('<p style="font-size:13pt;margin:0;line-height:145%">' + html.escape(text).replace('\n', '<br>') + '</p>')
        elif pending:
            self.body.hide()
            waiting = QHBoxLayout()
            self.pulse = PulseIndicator()
            waiting.addWidget(self.pulse)
            waiting.addWidget(QLabel('正在结合教材思考…'), 1)
            box.addLayout(waiting)
        else:
            footer = QHBoxLayout()
            self.copy = QToolButton()
            self.copy.setText('复制')
            self.copy.setCursor(Qt.PointingHandCursor)
            self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.text))
            footer.addStretch()
            footer.addWidget(self.copy)
            box.addLayout(footer)
        self.citations = list(citations)
        if role == 'user':
            row.addStretch(2)
            row.addWidget(self.frame, 10)
            row.addWidget(portrait, 0, Qt.AlignTop)
        else:
            row.addWidget(portrait, 0, Qt.AlignTop)
            row.addWidget(self.frame, 22)
            row.addStretch(1)
        self.apply_theme(light)

    def apply_theme(self, light):
        self.light = light
        p = palette(light)
        user = self.role == 'user'
        background = p['hover'] if user else p['surface']
        edge, foreground, subtle = p['edge'], p['ink'], p['muted']
        corner = 'top-right' if user else 'top-left'
        self.frame.setStyleSheet(f'''QFrame#ReadingBubble{{background:{background};border:1px solid {edge};border-radius:15px;border-{corner}-radius:4px}}
            QLabel{{background:transparent;color:{subtle}}}
            QTextBrowser{{background:transparent;color:{foreground};border:0;border-radius:0;padding:0;font-size:17px}}
            QToolButton{{background:transparent;border:0;border-radius:5px;color:{subtle};padding:4px 7px;font-size:12px}}
            QToolButton:hover{{background:{edge};color:{foreground}}}''')

    def set_answer(self, content):
        content = re.sub(r'</?a\b[^>]*>', '', content, flags=re.I)
        color = '#345e82' if self.light else '#adcce7'
        linked = set()
        def citation(match):
            page = int(match[1])
            if page not in self.citations:
                return match[0]
            linked.add(page)
            return f'<a style="color:{color}" href="studio-page:{page}">{match[0]}</a>'
        chunks = re.split(r'(<[^>]*>)', content)
        content = ''.join(chunk if i%2 else re.sub(r'PDF\s*第\s*(\d+)\s*页', citation, chunk)
                          for i,chunk in enumerate(chunks))
        remaining = [p for p in self.citations if p not in linked]
        if remaining:
            content += '<p style="font-size:11pt;margin-top:15px;color:' + color + '">参考：' + ' · '.join(
                f'<a style="color:{color}" href="studio-page:{n}">PDF {n}</a>' for n in remaining) + '</p>'
        self.body.set_content('<style>p,li{line-height:150%;margin-top:5px;margin-bottom:10px}h1,h2,h3{font-size:14pt;margin-top:16px;margin-bottom:8px}pre{white-space:pre-wrap}</style>'
                              + content.replace('font-size:12pt;', 'font-size:13pt;'))


class ReadingChat(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner, self.bid, self.page = owner, None, 1
        self.allowed_pages = set()
        self.rows, self.messages = [], []
        self.layout_queue = LayoutQueue(self)
        self.pending = None
        self.limit = 20
        self.drafts = {}
        self.current_book = None
        self.current_chapter = None
        self.setMinimumWidth(285)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 0, 0, 0)
        layout.setSpacing(10)
        heading = QHBoxLayout()
        name = QLabel('教材对话')
        name.setStyleSheet('font-size:21px;font-weight:600')
        heading.addWidget(name, 1)
        self.actions = chat_actions(lambda: self.change_chat(archive=True), self.clear_chat, self.saved_chats)
        heading.addWidget(self.actions)
        self.scope = StudioComboBox()
        self.scope.addItem('参考当页', 'page')
        self.scope.addItem('参考本章', 'chapter')
        self.scope.setMinimumHeight(42)
        self.scope.setMinimumWidth(118)
        self.scope.currentIndexChanged.connect(self.scope_changed)
        layout.addLayout(heading)
        self.context = label_role(QLabel(), 'quiet')
        self.context.setWordWrap(True)
        layout.addWidget(self.context)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.content.setObjectName('ReadingMessages')
        self.flow = QVBoxLayout(self.content)
        self.flow.setContentsMargins(0, 3, 6, 3)
        self.flow.setSpacing(0)
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll, 1)
        self.composer = QFrame()
        self.composer.setObjectName('StudioComposer')
        compose_layout = QVBoxLayout(self.composer)
        compose_layout.setContentsMargins(7,4,7,6)
        compose_layout.setSpacing(2)
        self.input = ChatComposer()
        self.input.setPlaceholderText('问一个具体问题，或继续追问…')
        self.input.setFixedHeight(60)
        self.input.sendRequested.connect(self.ask)
        compose_layout.addWidget(self.input)
        footer = QHBoxLayout()
        footer.addWidget(self.scope)
        footer.addStretch()
        self.send = QPushButton('发送  ↑')
        self.send.setProperty('primary', True)
        self.send.setMinimumSize(94, 35)
        self.send.clicked.connect(self.ask)
        footer.addWidget(self.send)
        compose_layout.addLayout(footer)
        layout.addWidget(self.composer)
        self.poll = QTimer(self)
        self.poll.setInterval(150)
        self.poll.timeout.connect(self.task_state)
        self.scroll_timer = QTimer(self)
        self.scroll_timer.setSingleShot(True)
        self.scroll_timer.setInterval(20)
        self.scroll_timer.timeout.connect(self.to_bottom)
        store.initialize()
        self.rebuild()

    def scope_changed(self, *_):
        if self.bid:
            store.preference(self.bid, self.scope.currentData())
        self.update_context()

    def update_context(self):
        self.actions.setEnabled(bool(self.bid))
        if not self.bid:
            self.context.setText('请先打开一本教材')
            self.send.setEnabled(False)
            return
        try:
            if self.current_book is None:
                self.current_book = core.book(self.bid)
            chapter = self.current_chapter
            if not chapter or not chapter['start'] <= self.page <= chapter['end']:
                chapter = self.current_chapter = chapter_at(self.current_book, self.page)
            if self.scope.currentData() == 'chapter':
                self.context.setText((chapter['title'] + f' · PDF {chapter["start"]}–{chapter["end"]}') if chapter else '当前页未定位章节，请切换到章内页面')
                ready = chapter is not None
            else:
                self.context.setText(f'PDF 第 {self.page} 页' + (' · ' + chapter['title'] if chapter else ''))
                ready = True
            self.send.setEnabled(ready and not self.pending)
        except (ValueError, FileNotFoundError, StopIteration):
            self.context.setText('教材暂不可用，请重新打开')
            self.send.setEnabled(False)

    def set_context(self, bid, page, book=None):
        previous = self.bid
        if previous != bid:
            if previous:
                self.drafts[previous] = self.input.toPlainText()
            self.bid, self.page, self.limit = bid, page, 20
            self.current_book, self.current_chapter = None, None
            self.input.setPlainText(self.drafts.get(bid, ''))
            self.scope.blockSignals(True)
            self.scope.setCurrentIndex(1 if bid and store.preference(bid) == 'chapter' else 0)
            self.scope.blockSignals(False)
            self.rows = store.exchanges(bid, limit=self.limit) if bid else []
            self.rebuild()
        else:
            self.page = page
        if book is not None and book is not self.current_book:
            self.current_book, self.current_chapter = book, None
        self.update_context()

    def rebuild(self, bottom=True):
        self.layout_queue.cancel()
        while self.flow.count():
            item = self.flow.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        self.messages = []
        self.allowed_pages = {p for row in self.rows for p in row['pages']}
        if len(self.rows) >= self.limit:
            earlier = QPushButton('查看更早的对话')
            earlier.setMinimumHeight(36)
            earlier.clicked.connect(self.load_older)
            self.flow.addWidget(earlier)
        light = getattr(self.owner, 'light', False)
        color = '#172533' if light else '#e0e7ef'
        from profile_ui import portrait
        from user_profile import load
        profile = load()
        user_avatar = portrait(profile,34,light)
        assistant_avatar = QIcon(str(core.ASSETS/'icon.png')).pixmap(QSize(34,34),self.devicePixelRatioF())
        render = []
        for row in self.rows:
            caption = self.caption(row)
            user = MessageBubble('user', row['question'], caption, light, self.jump, profile=profile,avatar=user_avatar)
            assistant = MessageBubble('assistant', row['answer'], '', light, self.jump, row['pages'],avatar=assistant_avatar)
            preview = markdown(row['answer'], color, 1200, defer_math=True)
            assistant.set_answer(preview)
            self.flow.addWidget(user)
            self.flow.addWidget(assistant)
            self.messages += [user, assistant]
            render.append((assistant, row['answer'], preview))
        if self.pending and self.pending['bid'] == self.bid:
            user = MessageBubble('user', self.pending['question'], self.caption(self.pending), light, self.jump,profile=profile,avatar=user_avatar)
            assistant = MessageBubble('assistant', '', '', light, self.jump, pending=True,avatar=assistant_avatar)
            self.flow.addWidget(user)
            self.flow.addWidget(assistant)
            self.messages += [user, assistant]
        if not self.messages:
            welcome = QLabel('从一个定义、一道推导开始。' if self.bid else '打开教材后，可以在这里讨论。')
            welcome.setWordWrap(True)
            welcome.setAlignment(Qt.AlignCenter)
            welcome.setStyleSheet(f'font-size:15px;color:{palette(light)["muted"]};padding:35px 12px')
            self.flow.addWidget(welcome)
        self.flow.addStretch(1)
        if render:
            order = reversed(render) if bottom else iter(render)
            def work(cancelled, publish):
                for bubble, text, preview in order:
                    if cancelled():
                        return
                    content = markdown(text, color, 1200, cancelled=cancelled)
                    if content != preview:
                        publish((bubble, content))
            def display(data):
                bar = self.scroll.verticalScrollBar()
                at_bottom = bar.maximum() - bar.value() <= 12
                bubble, content = data
                bubble.set_answer(content)
                if bottom and at_bottom:
                    self.scroll_timer.start()
            self.layout_queue.submit(work, display)
        if bottom:
            self.scroll_timer.start()

    @staticmethod
    def caption(row):
        if row.get('scope') == 'chapter':
            return f'本章 · PDF {row.get("start_page") or row["page"]}–{row.get("end_page") or row["page"]}'
        return f'当页 · PDF {row["page"]}'

    def load_older(self):
        self.limit += 20
        self.rows = store.exchanges(self.bid, limit=self.limit)
        self.rebuild(bottom=False)

    def to_bottom(self):
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def apply_theme(self, *_):
        self.rebuild(bottom=False)

    def jump(self, url):
        p = url.path()
        if url.scheme() == 'studio-page' and p.isascii() and p.isdigit() and len(p) < 10 and int(p) in self.allowed_pages and self.bid:
            self.owner.open_studio_page(self.bid, int(p))
            self.owner.read_workspace.choose('教材与 AI')
            self.owner.read_workspace.show_compact_pane('教材')

    def task_state(self):
        if not self.is_answering():
            self.poll.stop()
            if self.pending:
                self.pending = None
                self.rebuild()
            self.update_context()

    def is_answering(self):
        return bool(self.pending and self.owner.busy and
                    self.pending.get('task_token') == getattr(self.owner, 'token', None))

    def clear_chat(self):
        if self.bid and confirm_clear_chat(self):
            self.change_chat()

    def saved_chats(self):
        if self.bid:
            selected = pick_saved_chat(self, 'book', self.bid)
            if selected is not None:
                self.change_chat(restore=selected)

    def change_chat(self, *, archive=False, restore=None):
        if not self.bid:
            return
        if self.pending and self.pending['bid'] == self.bid:
            if self.is_answering():
                self.owner.abort()
            self.pending = None
            self.poll.stop()
        try:
            chat_sessions.change('book', self.bid, archive=archive, restore=restore)
        except (ValueError, sqlite3.Error) as error:
            self.owner.note(str(error))
            self.rebuild()
            self.update_context()
            return
        self.drafts.pop(self.bid, None)
        self.input.clear()
        self.limit = 20
        self.rows = store.exchanges(self.bid, limit=self.limit) if restore is not None else []
        self.rebuild()
        self.update_context()
        self.input.setFocus()

    def ask(self):
        text = self.input.toPlainText().strip()
        if not self.bid or not text:
            return
        if self.pending or getattr(self.owner, 'busy', False):
            self.owner.note('请先等待或停止当前任务。')
            return
        if len(text) > 2500:
            self.owner.note('问题请控制在 2500 字内。')
            return
        try:
            b, page = core.book(self.bid), self.page
            mode = self.scope.currentData()
            scope = scope_at(b, page, mode)
        except Exception as error:
            self.owner.note(str(error))
            return
        history = [{k: r[k] for k in ('page', 'question', 'answer', 'scope', 'scope_title')} for r in store.exchanges(b['id'], limit=8)]
        request = self.pending = dict(bid=b['id'], page=page, question=text, scope=mode, start_page=scope['start'], end_page=scope['end'])
        self.send.setEnabled(False)
        self.rebuild()
        def work(progress, event):
            from reading_context import answer_reading
            return answer_reading(b, page, text, history, event, progress, mode)
        def done(result):
            if self.pending is not request:
                return
            store.remember(b['id'], page, text, result)
            self.pending = None
            if self.bid == b['id']:
                if self.input.toPlainText().strip() == text:
                    self.input.clear()
                    self.drafts.pop(self.bid, None)
                self.rows = store.exchanges(self.bid, limit=self.limit)
                self.rebuild()
            elif self.drafts.get(b['id'], '').strip() == text:
                self.drafts.pop(b['id'], None)
            self.update_context()
        self.owner.run_task(work, done)
        request['task_token'] = getattr(self.owner, 'token', None)
        self.poll.start()
