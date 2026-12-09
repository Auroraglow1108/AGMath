"""Navigation shared by every page of the desktop workspace."""
from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QButtonGroup, QLabel, QPushButton, QVBoxLayout

from studio_style import GlassSurface, palette


PATHS = {
    '书架': '<path d="M4 5h4v14H4zM9 5h4v14H9zM14 6l4-1 3 13-4 1z"/>',
    '教材': '<path d="M12 7c-4-3-7-2-9-1v13c3-1 6-1 9 1 3-2 6-2 9-1V6c-2-1-5-2-9 1zm0 0v13"/>',
    '提交作业': '<path d="M5 14v5h14v-5M12 16V4m-4 4 4-4 4 4"/>',
    '批改与讨论': '<path d="M20 15H9l-5 4V5h16v10zM8 10h8"/>',
    '自检与考试': '<path d="M7 5h10l3 3v12H4V5h3zm0 6 2 2 4-4m-6 7h10"/>',
    '学习记录': '<path d="M4 19h16M7 15v-4m5 4V6m5 9V9"/>',
    '错题本': '<path d="M6 4h12a2 2 0 0 1 2 2v14H7a3 3 0 0 1 0-6h13M6 4a2 2 0 0 0-2 2v11m5-7 2 2 4-4"/>',
    '使用指南': '<circle cx="12" cy="12" r="8"/><path d="M9 9a3 3 0 0 1 6 1c0 2-3 2-3 4m0 3h.01"/>',
    'AI 接入': '<path d="M12 3l2.3 6.7L21 12l-6.7 2.3L12 21l-2.3-6.7L3 12l6.7-2.3L12 3z"/>',
}


def rail_icon(name, color):
    content = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round">{PATHS[name]}</svg>'
    image = QPixmap(40, 40)
    image.setDevicePixelRatio(2)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(content.encode())).render(painter, QRectF(0, 0, 20, 20))
    painter.end()
    return QIcon(image)


class StudioRail(GlassSurface):
    def __init__(self, owner, tabs):
        super().__init__()
        self.tabs = tabs
        self.buttons = {}
        self.collapsed = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9,12,9,12)
        layout.setSpacing(6)
        self.toggle = QPushButton('‹   收起')
        self.toggle.setObjectName('RailToggle')
        self.toggle.setAccessibleName('展开或收起侧栏')
        self.toggle.setToolTip('展开或收起侧栏')
        self.toggle.clicked.connect(self.toggle_width)
        layout.addWidget(self.toggle)
        self.group = QButtonGroup(self)
        order = ('书架','教材','提交作业','批改与讨论','自检与考试','学习记录','错题本','使用指南','AI 接入')
        indices = {tabs.tabText(n):n for n in range(tabs.count())}
        for name in order:
            if name == '使用指南':
                layout.addStretch()
            if name not in indices and name != 'AI 接入':
                continue
            button = QPushButton(name)
            button.setObjectName('RailButton')
            button.setAccessibleName(name)
            button.setToolTip(name)
            button.setIconSize(QSize(20,20))
            button.setMinimumHeight(40)
            if name == 'AI 接入':
                button.clicked.connect(owner.settings)
            else:
                index = indices[name]
                button.setCheckable(True)
                self.group.addButton(button, index)
                button.clicked.connect(lambda checked=False, target=index:tabs.setCurrentIndex(target))
            self.buttons[name] = button
            layout.addWidget(button)
        tabs.currentChanged.connect(self.sync)
        self.sync(tabs.currentIndex())
        self.update_width()

    def update_width(self):
        self.setFixedWidth(58 if self.collapsed else 166)
        self.toggle.setText('›' if self.collapsed else '‹   收起')
        for name, button in self.buttons.items():
            button.setText('' if self.collapsed else name)

    def toggle_width(self):
        self.collapsed = not self.collapsed
        self.update_width()

    def sync(self, index):
        button = self.group.button(index)
        if button:
            button.setChecked(True)

    def apply_theme(self, light):
        for name, button in self.buttons.items():
            button.setIcon(rail_icon(name,palette(light)['ink']))
        self.update()
