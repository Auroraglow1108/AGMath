from threading import Event
from time import monotonic
from unittest import TestCase, mock

from _isolated_env import temporary
from PIL import Image
from PySide6.QtCore import QThreadPool
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

import math_render
from report_panel import ReportPanel


class ProgressiveLayoutTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait_for(self, check):
        deadline = monotonic() + 8
        while not check() and monotonic() < deadline:
            QTest.qWait(10)
        self.assertTrue(check())

    def test_formula_worker_reuses_process_and_recovers_after_exit(self):
        def request(formula):
            return math_render.engine_request({'formula': formula, 'color': '#17202b'})

        self.assertIn('svg', request(r'\ce{2H2 + O2 -> 2H2O}'))
        process = math_render._ENGINE.process
        self.assertIn('error', request(r'\invalidcmd'))
        self.assertIn('svg', request(r'D_2=\begin{vmatrix}1&a&-1\\-1&b&1\\1&c&1\end{vmatrix}'))
        self.assertIs(math_render._ENGINE.process, process)
        process.kill()
        process.wait()
        self.assertIn('svg', request(r'\dv{f}{x}'))
        self.assertIsNot(math_render._ENGINE.process, process)

    def test_numbered_equations_render_equation_and_tag_as_visible_images(self):
        from chat_style import markdown

        formulas = [
            r"e^yy'+xy'+y=0. \tag{2.4}",
            r"y'=-\frac{y}{e^y+x}. \tag{2.5}",
            r"\begin{align} a&=b\\c&=d\tag{4}\\e&=f\tag*{(5)}\end{align}",
        ]
        color = '#172533'
        for formula in formulas:
            with self.subTest(formula=formula):
                svg = math_render.engine_request({'formula': formula, 'color': color})['svg']
                self.assertIn('viewBox=', svg.split('>', 1)[0])
                self.assertIn('data-labels=', svg)
                with Image.open(math_render.image(formula, color)) as image:
                    alpha = image.getchannel('A')
                    self.assertGreater(image.width, 200)
                    self.assertIsNotNone(alpha.crop((0, 0, image.width // 2, image.height)).getbbox())
                    self.assertIsNotNone(alpha.crop((image.width * 4 // 5, 0, image.width, image.height)).getbbox())
        reply = '先两边求导：\n\\[' + formulas[0] + '\\]\n解出\n\\[' + formulas[1] + '\\]'
        rendered = markdown(reply, color)
        self.assertEqual(rendered.count('<img'), 2)
        self.assertNotIn('此公式未能排版', rendered)

    def test_report_typesets_formulas_while_original_is_still_loading(self):
        owner = QWidget()
        panel = ReportPanel(owner)
        original_started = Event()
        release_original = Event()

        def original(layout):
            original_started.set()
            release_original.wait(10)
            return '<p>原稿已加载</p>'

        def item(n, title):
            return {
                'id': str(n), 'number': str(n), 'verdict': 'incorrect',
                'question': title + r'\(\int_0^1 x^{57}\,dx\)。',
                'solution': '例题解析。',
            }

        try:
            with mock.patch('report_panel.ReportLayout.original', original):
                panel.set_report(1, {'summary': '课堂练习', 'items': [item(1, '第一题'), item(2, '第二题')]})
                self.assertIn('第一题', panel.detail.toPlainText())
                self.wait_for(original_started.is_set)
                panel.list.setCurrentRow(1)
                self.assertIn('第二题', panel.detail.toPlainText())
                self.assertNotIn('第一题', panel.detail.toPlainText())
                self.wait_for(lambda: '<img' in panel.detail.toHtml())
                self.assertNotIn('原稿已加载', panel.detail.toPlainText())
                release_original.set()
                self.wait_for(lambda: '原稿已加载' in panel.detail.toPlainText())
        finally:
            release_original.set()
            panel.text_layout.cancel()
            panel.original_layout.cancel()
            QThreadPool.globalInstance().waitForDone(5000)
            owner.close()
