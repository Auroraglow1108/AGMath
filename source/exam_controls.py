"""Large, keyboard-accessible exam controls with responsive layouts."""
from PySide6.QtCore import Qt,QSize,Signal,QEvent
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,
    QLineEdit,QPushButton,QRadioButton,QSizePolicy,QLayout)
from core import ASSETS
from studio_style import palette

class CounterValue(QLineEdit):
    valueChanged=Signal(int)
    def __init__(self):
        super().__init__();self._minimum=0;self._maximum=20;self._value=0
        self._validator=QIntValidator(0,20,self);self.setValidator(self._validator)
        self.setText('0');self.editingFinished.connect(self.commit);self.textEdited.connect(self.edited)
    def setRange(self,minimum,maximum):
        self._minimum,self._maximum=minimum,maximum;self._validator.setRange(minimum,maximum);self.setValue(self._value)
    def minimum(self):return self._minimum
    def maximum(self):return self._maximum
    def value(self):
        try:return max(self._minimum,min(self._maximum,int(self.text())))
        except ValueError:return self._value
    def setValue(self,value):
        value=max(self._minimum,min(self._maximum,int(value)));old=self._value
        self._value=value;self.setText(str(value))
        if old!=value:self.valueChanged.emit(value)
    def commit(self):self.setValue(self.value())
    def edited(self,*_):
        if self.hasAcceptableInput():
            value=self.value()
            if self._value!=value:self._value=value;self.valueChanged.emit(value)
    def stepUp(self):self.setValue(self.value()+1)
    def stepDown(self):self.setValue(self.value()-1)
    def focusOutEvent(self,event):
        self.commit();super().focusOutEvent(event)
    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Up:self.stepUp();event.accept()
        elif event.key()==Qt.Key_Down:self.stepDown();event.accept()
        else:super().keyPressEvent(event)
    def wheelEvent(self,event):
        event.ignore()

class StepCard(QWidget):
    def __init__(self,title,minimum,maximum,value,unit='题'):
        super().__init__();self.setObjectName('ExamSettingCard');self.setMinimumWidth(176)
        self.setAttribute(Qt.WA_StyledBackground,True)
        self.setMinimumHeight(112);self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        layout=QVBoxLayout(self);layout.setContentsMargins(12,12,12,12);layout.setSpacing(8)
        heading=QHBoxLayout();self.caption=QLabel(title);heading.addWidget(self.caption,1)
        self.unit=QLabel(unit);self.unit.setObjectName('ExamSettingUnit');heading.addWidget(self.unit);layout.addLayout(heading)
        row=QHBoxLayout();row.setSpacing(6)
        self.minus=QPushButton('−');self.plus=QPushButton('+')
        for control,name in ((self.minus,'减少'),(self.plus,'增加')):
            control.setObjectName('ExamStepButton');control.setFixedSize(44,44)
            control.setCursor(Qt.PointingHandCursor);control.setAccessibleName(name+title)
        self.spin=CounterValue();self.spin.setObjectName('ExamCounterValue');self.spin.setRange(minimum,maximum)
        self.spin.setValue(value)
        self.spin.setAlignment(Qt.AlignCenter);self.spin.setMinimumHeight(50)
        self.spin.setMinimumWidth(42);self.spin.setAccessibleName(title)
        row.addWidget(self.minus);row.addWidget(self.spin,1);row.addWidget(self.plus);layout.addLayout(row)
        self.minus.clicked.connect(self.spin.stepDown);self.plus.clicked.connect(self.spin.stepUp)
        self.spin.valueChanged.connect(self.sync);self.sync()
    def sync(self,*_):
        self.minus.setEnabled(self.spin.value()>self.spin.minimum())
        self.plus.setEnabled(self.spin.value()<self.spin.maximum())
    def apply_theme(self,light):
        colors=palette(light)
        surface,edge,ink,muted,button,hover=(colors[name] for name in ('surface','edge','ink','muted','soft','hover'))
        self.setStyleSheet(f'''
            QWidget#ExamSettingCard{{background:{surface};border:1px solid {edge};border-radius:16px}}
            QWidget#ExamSettingCard QLabel{{background:transparent;border:0;color:{ink};font-size:15px}}
            QLabel#ExamSettingUnit{{color:{muted};font-size:12px}}
            QLineEdit#ExamCounterValue{{background:transparent;border:0;padding:0;color:{ink};font-family:"Inter Variable Text","Segoe UI";font-size:29px;font-weight:600}}
            QPushButton#ExamStepButton{{background:{button};border:1px solid {edge};border-radius:12px;padding:0;color:{ink};font-size:24px}}
            QPushButton#ExamStepButton:hover{{background:{hover}}}
            QPushButton#ExamStepButton:focus{{border:2px solid {muted}}}
            QPushButton#ExamStepButton:disabled{{color:{muted};background:{surface}}}
        ''')

class CardsGrid(QWidget):
    def __init__(self,cards):
        super().__init__();self.cards=cards;self.columns=0
        self.grid=QGridLayout(self);self.grid.setContentsMargins(0,0,0,0);self.grid.setSpacing(12)
        self.grid.setSizeConstraint(QLayout.SetNoConstraint);self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed);self.reflow()
    def minimumSizeHint(self):return QSize(176,112)
    def reflow(self):
        columns=4 if self.width()>=740 else (2 if self.width()>=364 else 1)
        if columns==self.columns:return
        self.columns=columns
        for card in self.cards:self.grid.removeWidget(card)
        for n,card in enumerate(self.cards):self.grid.addWidget(card,n//columns,n%columns)
        for n in range(4):self.grid.setColumnStretch(n,int(n<columns))
        rows=(len(self.cards)+columns-1)//columns
        self.setFixedHeight(rows*112+(rows-1)*12);self.updateGeometry()
    def resizeEvent(self,event):
        super().resizeEvent(event);self.reflow()

class ChoiceRadio(QRadioButton):
    def __init__(self, letter):
        super().__init__(letter)
        self.option = None

    def attach_option(self, browser):
        self.option = browser
        browser.setParent(self)
        browser.setFocusPolicy(Qt.NoFocus)
        browser.setTextInteractionFlags(Qt.NoTextInteraction)
        browser.setAttribute(Qt.WA_TransparentForMouseEvents)
        browser.setStyleSheet('background:transparent;border:0;padding:0;')
        browser.installEventFilter(self)
        self.position_option()

    def position_option(self):
        if self.option:
            self.option.setFixedWidth(max(60,self.width()-101))
            self.option.move(88,max(9,(self.height()-self.option.height())//2))

    def eventFilter(self,obj,event):
        if obj is self.option and event.type()==QEvent.Resize:
            needed=max(62,self.option.height()+24)
            if self.minimumHeight()!=needed:self.setMinimumHeight(needed)
            self.option.move(88,max(9,(self.height()-self.option.height())//2))
        return super().eventFilter(obj,event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.position_option()

    def keyPressEvent(self,event):
        group = self.group()
        key = event.key()
        if group and key in (Qt.Key_Right, Qt.Key_Down, Qt.Key_Left, Qt.Key_Up):
            options = group.buttons()
            step = 1 if key in (Qt.Key_Right, Qt.Key_Down) else -1
            target = options[(options.index(self)+step)%len(options)]
            target.setFocus(Qt.TabFocusReason)
            target.click()
            event.accept()
            return
        super().keyPressEvent(event)

    def hitButton(self,point):
        return self.rect().contains(point)
    def sizeHint(self):return QSize(220,self.minimumHeight())
    def minimumSizeHint(self):return QSize(150,self.minimumHeight())

class ChoicesGrid(QWidget):
    layoutChanged=Signal()
    def __init__(self,buttons,light):
        super().__init__();self.buttons=buttons;self.columns=0;self.setMinimumWidth(0)
        self.grid=QGridLayout(self);self.grid.setContentsMargins(0,0,0,0);self.grid.setSpacing(12)
        for button in buttons:
            button.setObjectName('ExamChoice');button.setMinimumSize(150,62)
            button.setCursor(Qt.PointingHandCursor);button.setAccessibleName('选项 '+button.text())
        self.apply_theme(light);self.reflow()
    def minimumSizeHint(self):return QSize(150,self.grid.minimumSize().height())
    def apply_theme(self,light):
        colors=palette(light)
        surface,edge,ink,selected,circle=(colors[name] for name in ('surface','edge','ink','hover','accent'))
        dot=(ASSETS/('radio-dot-light.svg' if light else 'radio-dot-dark.svg')).as_posix()
        self.setStyleSheet(f'''
            QRadioButton#ExamChoice{{background:{surface};color:{ink};border:1px solid {edge};border-radius:16px;padding:12px 14px;spacing:12px;font-family:"Inter Variable Text","Segoe UI";font-size:21px;font-weight:600}}
            QRadioButton#ExamChoice:hover{{border:2px solid {ink}}}
            QRadioButton#ExamChoice:checked{{background:{selected};border:2px solid {ink}}}
            QRadioButton#ExamChoice:focus{{border:2px solid {ink}}}
            QRadioButton#ExamChoice::indicator{{width:32px;height:32px;border:2px solid {edge};border-radius:18px;background:{surface}}}
            QRadioButton#ExamChoice::indicator:checked{{background:{circle};border:2px solid {circle};image:url("{dot}")}}
        ''')
    def reflow(self):
        columns=2 if self.width()>=720 else 1
        if columns==self.columns:return
        self.columns=columns
        for button in self.buttons:self.grid.removeWidget(button)
        for n,button in enumerate(self.buttons):self.grid.addWidget(button,n//columns,n%columns)
        for n in range(2):self.grid.setColumnStretch(n,int(n<columns))
        self.updateGeometry();self.layoutChanged.emit()
    def resizeEvent(self,event):
        super().resizeEvent(event);self.reflow()
