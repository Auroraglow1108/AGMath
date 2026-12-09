import unittest
from unittest.mock import Mock

from _isolated_env import temporary
from PySide6.QtCore import QCoreApplication, QEvent, QObject
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QWidget

from bookshelf_ui import BookTile, Shelf
from core import ASSETS


class ShelfWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_cards_never_show_as_independent_windows(self):
        owner = QWidget()
        owner.setWindowIcon(QIcon(str(ASSETS / 'icon.ico')))
        owner.open_studio_page = Mock()
        owner.import_book = Mock()
        shelf = Shelf(owner)
        shown_as_windows = []
        shown_as_children = []

        class ShowEvents(QObject):
            def eventFilter(self, widget, event):
                if event.type() == QEvent.Show and isinstance(widget, BookTile):
                    seen = shown_as_windows if widget.isWindow() else shown_as_children
                    seen.append(widget)
                return False

        events = ShowEvents()
        self.app.installEventFilter(events)
        try:
            shelf.rows = [
                {'id': f'fixture-{number}', 'title': f'教材 {number}', 'pages': 100}
                for number in range(11)
            ]
            shelf.layout_books()
            self.assertEqual(shown_as_windows, [])
            self.assertEqual(len(shelf.cards), 11)
            self.assertTrue(all(card.parentWidget() is shelf.content for card in shelf.cards))
            # A child shown before its shelf is exposed must not already be visible.
            self.assertTrue(all(not card.isWindow() and not card.isVisible() for card in shelf.cards))
            shelf.show()
            self.app.processEvents()
            self.assertTrue(all(card.isVisible() for card in shelf.cards))
            self.assertTrue(all(card in shown_as_children for card in shelf.cards))
            self.assertEqual(shown_as_windows, [])
        finally:
            self.app.removeEventFilter(events)
            shelf.close()
            shelf.deleteLater()
            QCoreApplication.sendPostedEvents(shelf, QEvent.DeferredDelete)
            owner.deleteLater()
            QCoreApplication.sendPostedEvents(owner, QEvent.DeferredDelete)
