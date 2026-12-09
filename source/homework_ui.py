"""Responsive source selection and file intake for submissions."""
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from studio_style import GlassSurface, label_role, section_panel


FILE_EXTENSIONS = {'.pdf', '.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tif', '.tiff'}


class HomeworkDrop(QFrame):
    filesDropped = Signal(list)

    def __init__(self, choose_button):
        super().__init__()
        self.setObjectName('HomeworkDrop')
        self.setAcceptDrops(True)
        self.setMinimumHeight(130)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 16, 12, 16)
        layout.setSpacing(7)
        prompt = label_role(QLabel('把作业文件拖到这里'), 'section')
        prompt.setAlignment(Qt.AlignCenter)
        prompt.setWordWrap(True)
        layout.addWidget(prompt)
        layout.addWidget(choose_button, alignment=Qt.AlignHCenter)

    def set_receiving(self, value):
        self.setProperty('receiving', value)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def dragEnterEvent(self, event):
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            self.set_receiving(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.set_receiving(False)
        event.accept()

    def dropEvent(self, event):
        self.set_receiving(False)
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.filesDropped.emit(paths)
            event.acceptProposedAction()


class HomeworkPage(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 9, 8, 6)
        layout.setSpacing(14)
        layout.addWidget(label_role(QLabel('提交作业'), 'title'))

        self.scroll = QScrollArea()
        self.scroll.setObjectName('HomeworkScroll')
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 1, 3)
        body.setSpacing(0)
        self.scroll.setWidget(content)
        self.scroll.viewport().setAutoFillBackground(False)
        layout.addWidget(self.scroll, 1)
        self.columns = QBoxLayout(QBoxLayout.LeftToRight)
        self.columns.setSpacing(12)
        range_card, self.range_layout = section_panel('原题范围')
        files_card, self.files_layout = section_panel('作业文件')
        self.columns.addWidget(range_card, 5)
        self.columns.addWidget(files_card, 4)
        body.addLayout(self.columns)
        body.addStretch(1)

        self.footer = GlassSurface()
        self.actions = QHBoxLayout(self.footer)
        self.actions.setContentsMargins(14, 8, 9, 8)
        self.actions.setSpacing(10)
        layout.addWidget(self.footer)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.columns.setDirection(QBoxLayout.LeftToRight if self.width() >= 780 else QBoxLayout.TopToBottom)
