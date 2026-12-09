"""Profile editing and the initial desktop setup."""
import base64
import binascii

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
)

from studio_style import GlassSurface, interface_font, label_role, palette, section_panel
import user_profile


def portrait(data, size, light):
    ratio = 2
    px = size * ratio
    pixmap = QPixmap(px, px)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    circle = QRectF(0, 0, size, size)
    mask = QPainterPath()
    mask.addEllipse(circle)
    painter.setClipPath(mask)
    photo = QPixmap()
    try:
        if data['avatar']:
            photo.loadFromData(QByteArray(base64.b64decode(data['avatar'], validate=True)), 'PNG')
    except (ValueError, binascii.Error):
        pass
    if photo.isNull():
        colors = palette(light)
        painter.fillRect(circle, QColor(colors['hover']))
        painter.setPen(QColor(colors['accent']))
        painter.setFont(interface_font(round(size * .38)))
        painter.drawText(circle, Qt.AlignCenter, (data['name'] or 'A')[0].upper())
    else:
        painter.drawPixmap(circle, photo, QRectF(photo.rect()))
    painter.end()
    return pixmap


def update_button(owner, profile):
    button = owner.profile_button
    button.setText(profile['name'] or '个人资料')
    button.setIcon(QIcon(portrait(profile, 23, owner.light)))
    button.setIconSize(QSize(23, 23))
    button.setToolTip('个人资料')
    button.setAccessibleName('个人资料' + (' · ' + profile['name'] if profile['name'] else ''))
    owner.setWindowTitle((profile['name'] + '的学习空间 · ' if profile['name'] else '') + 'AGMath')


def edit(owner, first_run=False):
    profile = user_profile.load()
    needs_consent = first_run and profile['consent'] is not True
    dialog = QDialog(owner)
    dialog.setWindowTitle('试用登记' if first_run else '个人资料')
    dialog.resize(590, 475 if needs_consent else 440)
    footer = QHBoxLayout()
    footer.setSpacing(8)
    layout = owner.dialog_layout(dialog, footer)

    feature = GlassSurface(feature=True)
    crest = QHBoxLayout(feature)
    crest.setContentsMargins(18, 14, 18, 14)
    crest.setSpacing(15)
    avatar_label = QLabel()
    avatar_label.setFixedSize(72, 72)
    avatar_label.setPixmap(portrait(profile, 72, owner.light))
    avatar_label.setAccessibleName('头像预览')
    crest.addWidget(avatar_label)
    headline = QVBoxLayout()
    headline.addWidget(label_role(QLabel('试用登记' if first_run else '个人资料'), 'featured'))
    tools = QHBoxLayout()
    choose = QPushButton('更换头像' if profile['avatar'] else '选择头像')
    remove = QPushButton('移除头像')
    remove.setVisible(bool(profile['avatar']))
    tools.addWidget(choose)
    tools.addWidget(remove)
    tools.addStretch()
    headline.addLayout(tools)
    crest.addLayout(headline, 1)
    layout.addWidget(feature)

    form, fields = section_panel()
    name = QLineEdit(profile['name'])
    name.setAccessibleName('昵称')
    name.setPlaceholderText('输入 1–24 个字符')
    name.setMaxLength(24)
    signature = QLineEdit(profile['signature'])
    signature.setAccessibleName('个性签名')
    signature.setPlaceholderText('写一句话介绍自己（选填）')
    signature.setMaxLength(80)
    for label, field in (('昵称', name), ('个性签名', signature)):
        label_widget = label_role(QLabel(label), 'section')
        label_widget.setBuddy(field)
        fields.addWidget(label_widget)
        field.setMinimumHeight(41)
        fields.addWidget(field)
    layout.addWidget(form)

    consent = None
    if needs_consent:
        consent_panel, consent_layout = section_panel()
        consent = QCheckBox('我同意同步个人资料和 API 连接状态，用于试用登记')
        consent_layout.addWidget(consent)
        layout.addWidget(consent_panel)

    feedback = label_role(QLabel(), 'quiet')
    feedback.setWordWrap(True)
    feedback.hide()
    layout.addWidget(feedback)
    layout.addStretch()
    avatar = profile['avatar']
    configure_ai = False

    def show_error(error):
        feedback.setText(str(error))
        feedback.show()

    def set_avatar(value):
        nonlocal avatar
        avatar = value
        avatar_label.setPixmap(portrait({'name': name.text().strip(), 'avatar': value}, 72, owner.light))
        choose.setText('更换头像' if value else '选择头像')
        remove.setVisible(bool(value))
        feedback.hide()

    def pick():
        path, _ = QFileDialog.getOpenFileName(dialog, '选择头像', '', '图像 (*.png *.jpg *.jpeg *.webp *.bmp)')
        if path:
            try:
                set_avatar(user_profile.avatar_from_file(path))
            except ValueError as error:
                show_error(error)

    def commit(open_ai=False):
        nonlocal configure_ai
        if consent is not None and not consent.isChecked():
            show_error('请先确认试用登记。')
            return
        try:
            user_profile.save(name.text(), signature=signature.text(), avatar=avatar,
                              consent=True if consent is not None else None)
        except (ValueError, OSError) as error:
            show_error(error)
            return
        configure_ai = open_ai
        dialog.accept()

    def action(caption, callback, primary=False):
        button = QPushButton(caption)
        button.setMinimumHeight(40)
        button.setProperty('primary', primary)
        button.setAutoDefault(primary)
        if primary:
            button.setDefault(True)
        button.clicked.connect(lambda: callback())
        footer.addWidget(button)
        return button

    choose.clicked.connect(pick)
    remove.clicked.connect(lambda: set_avatar(''))
    name.textChanged.connect(lambda text: avatar_label.setPixmap(
        portrait({'name': text.strip(), 'avatar': avatar}, 72, owner.light)) if not avatar else None)
    footer.addStretch()
    exit_label = '不同意并退出' if needs_consent else '退出 AGMath' if first_run else '取消'
    action(exit_label, dialog.reject)
    continue_buttons = []
    if first_run:
        continue_buttons.append(action('继续并设置 AI', lambda: commit(True)))
    continue_buttons.append(action('进入 AGMath' if first_run else '保存资料', commit, True))
    if consent is not None:
        def update_actions(checked):
            for button in continue_buttons:
                button.setEnabled(checked)
            if checked:
                feedback.hide()

        update_actions(False)
        consent.toggled.connect(update_actions)
    name.returnPressed.connect(commit)
    name.setFocus()
    name.selectAll()
    return dialog.exec() == QDialog.Accepted, configure_ai
