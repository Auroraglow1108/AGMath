"""Shared visual language and lightweight motion for the desktop workspace."""
from PySide6.QtCore import QEasingCurve, QRectF, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPainterPath, QPalette, QPen, QLinearGradient, QRadialGradient, QRegion
from PySide6.QtWidgets import QApplication, QComboBox, QFrame, QGraphicsOpacityEffect, QListView, QSizePolicy, QTabWidget, QWidget

from core import ASSETS


def install_fonts():
    for name in ('InterVariable.ttf', 'SourceHanSansSC-Regular.otf', 'SourceHanSansSC-Bold.otf'):
        path = ASSETS / name
        if path.is_file():
            QFontDatabase.addApplicationFont(str(path))


def interface_font(size=15):
    font = QFont()
    font.setFamilies(['Inter Variable Text', 'Inter', 'Source Han Sans SC', 'Microsoft YaHei UI', 'Segoe UI'])
    font.setPixelSize(size)
    return font


def palette(light):
    if light:
        return dict(base='#edf2f2', surface='#ffffff', soft='#eaf1f0', edge='#d4e0df', ink='#152e35',
                    muted='#50686b', accent='#155c61', on='#ffffff', hover='#dcecea', focus='#187c80',
                    track='#c5d8d7', thumb='#829c9f', good='#21674a', bad='#a5293f', warn='#895615',
                    desk='#e1e9e9', glass_top='#ffffff', glass_bottom='#e1eeed', action_end='#19474f')
    return dict(base='#131d22', surface='#1b282e', soft='#23353a', edge='#364a50', ink='#ebf4f2',
                muted='#a5babb', accent='#a3dcd1', on='#102c30', hover='#314a50', focus='#94d1c7',
                track='#41575e', thumb='#75949b', good='#87d5ad', bad='#ffa0ac', warn='#f3c17e',
                desk='#10191e', glass_top='#2b3e45', glass_bottom='#1a292e', action_end='#79bfb3')


def apply_widget_palette(light):
    """Match Qt's default-painted widgets to the app theme, independent of Windows."""
    colors = palette(light)
    base = QApplication.style().standardPalette()
    roles = QPalette.ColorRole
    for role, key in {
        roles.Window: 'base', roles.Base: 'surface', roles.AlternateBase: 'soft',
        roles.Button: 'soft', roles.ToolTipBase: 'surface', roles.ToolTipText: 'ink',
        roles.WindowText: 'ink', roles.Text: 'ink', roles.ButtonText: 'ink',
        roles.PlaceholderText: 'muted', roles.Highlight: 'hover', roles.HighlightedText: 'ink',
        roles.Link: 'accent', roles.LinkVisited: 'accent', roles.Mid: 'edge',
    }.items():
        base.setColor(role, QColor(colors[key]))
    for role in (roles.WindowText, roles.Text, roles.ButtonText, roles.HighlightedText):
        base.setColor(QPalette.Disabled, role, QColor(colors['muted']))
    QApplication.setPalette(base)


def style_sheet(light):
    p = palette(light)
    p.update(check=(ASSETS/'check.svg').as_posix(), down=(ASSETS/'chevron-down.svg').as_posix(),
             up=(ASSETS/'chevron-up.svg').as_posix(), knowledge='#674478' if light else '#d9b8eb')
    return '''
    QWidget { color: %(ink)s; font-family: "Inter Variable Text", "Source Han Sans SC", "Microsoft YaHei UI", "Segoe UI"; font-size: 15px; font-weight: 400; }
    QMainWindow, QDialog, QWidget#ReadingMessages, QWidget#PaperAnswerBody { background: %(base)s; }
    QTabWidget#StudioTabs, QWidget#ShelfGrid, QScrollArea#PageScroll, QScrollArea#ShelfScroll, QScrollArea#HomeworkScroll { background: transparent; }
    QWidget#DialogScrollBody, QWidget#DialogScrollViewport { background: %(base)s; }
    QLineEdit { placeholder-text-color: %(muted)s; }
    QLabel#StudioBrand { font-size: 25px; font-weight: 700; }
    QLabel[role="title"] { font-size: 30px; font-weight: 700; }
    QLabel[role="section"] { font-size: 17px; font-weight: 700; }
    QLabel[role="featured"] { font-size: 24px; font-weight: 700; }
    QLabel[role="quiet"] { color: %(muted)s; font-size: 13px; }
    QFrame[panel="true"] { background: %(surface)s; border: 1px solid %(edge)s; border-radius: 16px; }
    QFrame#StudioComposer { background: %(surface)s; border: 1px solid %(edge)s; border-radius: 13px; }
    QFrame#StudioComposer QPlainTextEdit { background: transparent; border: 0; }
    QFrame#StudioComposer QPlainTextEdit:focus { border: 1px solid %(focus)s; }
    QPushButton#BookTile { background: %(surface)s; border: 1px solid %(edge)s; border-radius: 13px; padding: 0; text-align: left; }
    QPushButton#BookTile:hover, QPushButton#BookTile:focus { background: %(soft)s; border-color: %(focus)s; }
    QPushButton#BookTile:pressed { background: %(hover)s; }
    QPushButton, QToolButton { background: %(soft)s; border: 1px solid transparent; border-radius: 9px; padding: 7px 13px; }
    #ChatActions QPushButton, #ChatActions QToolButton { padding: 4px 9px; }
    #ChatActions QToolButton::menu-indicator { image: none; }
    QPushButton:hover, QToolButton:hover { background: %(hover)s; }
    QPushButton:pressed, QToolButton:pressed { background: %(track)s; }
    QPushButton:checked, QToolButton:checked { background: %(hover)s; border-color: %(focus)s; }
    QPushButton[primary="true"], QToolButton[primary="true"] { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 %(accent)s,stop:1 %(action_end)s); color: %(on)s; font-weight: 700; }
    QPushButton[primary="true"]:hover { border-color: %(ink)s; }
    QPushButton[primary="true"]:pressed { border-color: %(ink)s; background: %(hover)s; color: %(ink)s; }
    QPushButton:disabled, QToolButton:disabled { color: %(muted)s; background: %(base)s; border-color: %(edge)s; }
    QLineEdit, QPlainTextEdit, QTextBrowser, QListWidget, QTableWidget, QComboBox, QSpinBox { background: %(surface)s; border: 1px solid %(edge)s; border-radius: 9px; padding: 7px 10px; selection-background-color: %(hover)s; selection-color: %(ink)s; }
    QMenu { background: %(surface)s; border: 1px solid %(edge)s; padding: 5px; selection-background-color: %(hover)s; selection-color: %(ink)s; }
    QComboBox QAbstractItemView { background:%(surface)s; border:1px solid %(edge)s; border-radius:12px; outline:0; padding:5px; selection-background-color:%(hover)s; selection-color:%(ink)s; }
    QListView#StudioComboOptions::item { min-height:21px; padding:6px 10px; margin:1px 2px; border:0; border-radius:7px; }
    QListView#StudioComboOptions::item:hover { background:%(soft)s; }
    QListView#StudioComboOptions::item:selected { background:%(hover)s; color:%(ink)s; }
    QMenu::item { padding: 7px 20px; border-radius: 5px; }
    QPushButton#RailButton { text-align:left; padding:8px 11px; border-left:3px solid transparent; background:transparent; font-weight:500; }
    QPushButton#RailButton:hover { background:%(soft)s; }
    QPushButton#RailButton:checked { background:%(hover)s; border-color:%(edge)s; border-left-color:%(focus)s; color:%(ink)s; font-weight:700; }
    QPushButton#RailButton:focus { border-color:%(focus)s; }
    QPushButton#RailToggle { background:transparent; color:%(muted)s; }
    QPushButton#RailToggle:hover { background:%(soft)s; color:%(ink)s; }
    QFrame#HomeworkDrop { background:%(soft)s; border:1px dashed %(thumb)s; border-radius:14px; }
    QFrame#HomeworkDrop[receiving="true"] { background:%(hover)s; border:1px solid %(focus)s; }
    QFrame#HomeworkDrop QPushButton { background:%(surface)s; border:1px solid %(edge)s; }
    QFrame#HomeworkDrop QPushButton:hover { background:%(hover)s; border-color:%(focus)s; }
    QListWidget#HomeworkChapters, QListWidget#HomeworkFiles { background:transparent; padding:2px; }
    QFrame#ReadingProgressDock { background:%(surface)s; border:1px solid %(edge)s; border-radius:11px; }
    QLabel#BookMeta { color:%(muted)s; font-size:12px; }
    QListWidget#QuestionMap::item { padding:7px; }
    QPushButton#SectionTab { border-radius:12px; padding:5px 20px; }
    QPushButton#SectionTab:checked { font-weight:700; }

    QProgressBar#ReadingProgress { border:none; background:%(soft)s; border-radius:2px; }
    QProgressBar#ReadingProgress::chunk { background:%(accent)s; border-radius:2px; }
    QPushButton:focus, QToolButton:focus, QLineEdit:focus, QPlainTextEdit:focus, QTextBrowser:focus, QComboBox:focus, QSpinBox:focus, QListWidget:focus, QTableWidget:focus { border: 1px solid %(focus)s; }
    QCheckBox:focus { outline: 1px solid %(focus)s; }
    QComboBox { padding-right: 29px; }
    QComboBox::drop-down { width: 27px; border: 0; }
    QComboBox::down-arrow { image: url("%(down)s"); width: 14px; height: 14px; }
    QSpinBox { padding-right: 27px; }
    QSpinBox::up-button { subcontrol-origin:border; subcontrol-position:top right; width:24px; border:0; }
    QSpinBox::down-button { subcontrol-origin:border; subcontrol-position:bottom right; width:24px; border:0; }
    QSpinBox::up-arrow { image:url("%(up)s"); width:12px; height:12px; }
    QSpinBox::down-arrow { image:url("%(down)s"); width:12px; height:12px; }
    QListWidget::item { padding: 8px; border-radius: 6px; }
    QListWidget::item:hover { background: %(soft)s; }
    QListWidget::item:selected, QTableWidget::item:selected { background: %(hover)s; color: %(ink)s; }
    QHeaderView, QHeaderView::section { background: %(soft)s; border: 0; padding: 7px; }
    QTabWidget::pane { border: 0; }
    QTabBar::tab { background: transparent; color: %(muted)s; border: 1px solid transparent; border-radius: 8px; padding: 8px 13px; margin: 1px 3px 3px 0; }
    QTabBar::tab:hover { background: %(soft)s; color: %(ink)s; }
    QTabBar::tab:selected { background: %(hover)s; color: %(ink)s; font-weight: 700; }
    QTabBar::tab:focus { border-color: %(focus)s; }
    QSplitter::handle { background: transparent; }
    QSplitter::handle:hover { background: %(track)s; }
    QScrollArea { background: transparent; border: 0; }
    QScrollBar:vertical { width: 9px; background: transparent; margin: 2px; }
    QScrollBar:horizontal { height: 9px; background: transparent; margin: 2px; }
    QScrollBar::handle { min-width: 28px; min-height: 28px; background: %(thumb)s; border-radius: 3px; }
    QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
    QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
    QSlider::groove:horizontal { height: 4px; background: %(track)s; border-radius: 2px; }
    QSlider::handle:horizontal { background: %(accent)s; width: 13px; margin: -5px 0; border-radius: 6px; }
    QCheckBox { spacing: 9px; padding: 5px; }
    QCheckBox::indicator, QListWidget::indicator { width: 18px; height: 18px; border: 1px solid %(thumb)s; border-radius: 5px; background: %(surface)s; }
    QCheckBox::indicator:checked, QListWidget::indicator:checked { image: url("%(check)s"); background: #dce8f5; }
    QWidget#NotebookBody { background: %(base)s; }
    QFrame#NotebookSummary { background: %(soft)s; }
    QFrame#NotebookCard, QFrame#NotebookTools { border-radius: 14px; }
    QListWidget#NotebookList { border: 0; padding: 1px; }
    QListWidget#NotebookList::item { padding: 8px; }
    QLineEdit#NotebookTopic { padding: 4px 8px; font-size: 19px; font-weight: 700; background: transparent; border-color: transparent; }
    QLineEdit#NotebookTopic:hover { border-color: %(edge)s; }
    QLineEdit#NotebookTopic:focus { background: %(surface)s; border-color: %(focus)s; }
    QTextBrowser#NotebookPreview { background: transparent; border: 0; padding: 2px; }
    QLabel#NotebookFieldTitle[field="question"] { color: %(accent)s; }
    QLabel#NotebookFieldTitle[field="original"] { color: %(bad)s; }
    QLabel#NotebookFieldTitle[field="solution"] { color: %(good)s; }
    QLabel#NotebookFieldTitle[field="knowledge"] { color: %(knowledge)s; }
    QLabel#NotebookFieldTitle[field="extension"] { color: %(warn)s; }
    QLabel#NotebookFieldTitle[field="note"] { color: %(muted)s; }
    ''' % p


def label_role(label, role):
    label.setProperty('role', role)
    return label


class StudioComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        view = QListView()
        view.setObjectName('StudioComboOptions')
        view.setMouseTracking(True)
        view.setUniformItemSizes(True)
        self.setView(view)
        self.setMaxVisibleItems(11)

    def showPopup(self):
        super().showPopup()
        popup = self.view().window()
        if popup is not self.window() and popup.width()>0 and popup.height()>0:
            shape=QPainterPath()
            shape.addRoundedRect(QRectF(popup.rect()),12,12)
            popup.setMask(QRegion(shape.toFillPolygon().toPolygon()))


def shrink_combo(combo, width=140):
    combo.setSizeAdjustPolicy(combo.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(7)
    combo.setMinimumWidth(width)
    combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)


def motion_enabled(widget):
    parent=widget
    while parent is not None:
        if parent.property('reduceMotion'):return False
        parent=parent.parentWidget()
    return system_motion_enabled()


def system_motion_enabled():
    import sys
    if sys.platform == 'win32':
        import ctypes
        enabled = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
        return bool(enabled.value)
    return True


def fade_in(widget):
    if not widget.isVisible() or not motion_enabled(widget) or widget.graphicsEffect() is not None:
        return
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    animation = QVariantAnimation(effect)
    animation.setDuration(145)
    animation.setStartValue(.76)
    animation.setEndValue(1.0)
    animation.setEasingCurve(QEasingCurve.OutCubic)
    animation.valueChanged.connect(effect.setOpacity)
    animation.finished.connect(lambda: widget.setGraphicsEffect(None))
    effect.setOpacity(.76)
    animation.start()


class StudioTabs(QTabWidget):
    """Size to the selected page; hidden toolbars cannot dictate the window size."""
    fitted_pages = ()

    def minimumSizeHint(self):
        return self.sizeHint()

    def sizeHint(self):
        from PySide6.QtCore import QSize
        page = self.currentWidget()
        height = 380
        if page and page not in self.fitted_pages:
            height = max(380, page.minimumSizeHint().height())
        return QSize(320, height + (self.tabBar().sizeHint().height() if not self.tabBar().isHidden() else 0))


class StudioCanvas(QWidget):
    """Paint a subtle tint behind the reading and navigation surfaces."""
    def paintEvent(self, event):
        painter = QPainter(self)
        light = bool(getattr(self.window(), 'light', False))
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(palette(light)['base']))
        wash = QRadialGradient(rect.topRight(), max(400, rect.width() * .64))
        wash.setColorAt(0, QColor('#dceae7' if light else '#244141'))
        wash.setColorAt(1, QColor(0, 0, 0, 0))
        painter.fillRect(rect, wash)


class GlassSurface(QFrame):
    """Paint a tinted edge and reflected light without blurring text or the desktop."""
    def __init__(self, feature=False):
        super().__init__()
        self.feature = feature

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        rect = QRectF(self.rect()).adjusted(.5,.5,-.5,-1.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 21 if self.feature else 15, 21 if self.feature else 15)
        painter.setRenderHint(QPainter.Antialiasing)
        parent = self.window()
        while parent is not None and not hasattr(parent,'light'):
            parent = parent.parentWidget()
        light = bool(parent and parent.light)
        p = palette(light)
        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        fill.setColorAt(0, QColor(p['glass_top']))
        fill.setColorAt(.44, QColor(p['surface']))
        fill.setColorAt(1, QColor(p['glass_bottom']))
        painter.fillPath(path, fill)
        rim = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        rim.setColorAt(0, QColor('#ffffff' if light else '#567178'))
        rim.setColorAt(1, QColor(p['edge']))
        painter.setPen(QPen(rim, 1))
        painter.drawPath(path)


def section_panel(title=None):
    from PySide6.QtWidgets import QLabel, QVBoxLayout
    frame = QFrame()
    frame.setProperty('panel', True)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16,12,16,14)
    layout.setSpacing(9)
    if title:
        layout.addWidget(label_role(QLabel(title), 'section'))
    return frame, layout
