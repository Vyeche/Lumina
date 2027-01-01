"""Settings > Logs: what Lumina writes down, and what to do with it.

The same four parts, in the same order, as in the author's other apps: the
switch, where the logs are, what sharing them would show, and deleting them.
"""
from PyQt5.QtCore import Qt, QTimer, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel,
                             QPlainTextEdit, QPushButton, QVBoxLayout)

from . import lumina_logging
from .color_controls import CheckBox

NOTHING = "Nothing to share: the log is empty."

_BTN = ("QPushButton { background-color: #2a2f3c; color: #e2e6ef; "
        "border: 1px solid rgba(255,255,255,60); border-radius: 5px; "
        "font-size: 11px; padding: 5px 10px; }"
        "QPushButton:hover { background-color: #3a4250; }"
        "QPushButton:focus { border-color: #9ad7ff; }"
        "QPushButton:disabled { color: #6f7a8d; }")


class LogsDialog(QDialog):
    def __init__(self, on_activity, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Lumina logs")
        self.setStyleSheet(
            "QDialog { background-color: #343941; }"
            "QWidget { background-color: #343941; color: #e2e6ef; font-size: 11px; }"
            "QPlainTextEdit { background-color: #21252e; border: 1px solid #4a5260; "
            "font-family: monospace; }")
        root = QVBoxLayout(self)
        root.setSpacing(8)

        self.activity_cb = CheckBox("Log what I use")
        self.activity_cb.setChecked(lumina_logging.activity())
        self.activity_cb.toggled.connect(on_activity)
        self.activity_cb.toggled.connect(lambda _on: self.refresh())
        root.addWidget(self.activity_cb)
        root.addWidget(self._note(
            "This stays on this computer. Nothing is sent. Switched on, Lumina also "
            "notes the colours you pick, the controls you move and how long drawing "
            "the sphere takes, which helps to find a bug. Errors are always noted."))

        root.addWidget(self._heading("Where your logs are"))
        row = QHBoxLayout()
        self.folder = self._note(lumina_logging.log_folder())
        self.folder.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(self.folder, 1)
        self.open_btn = self._button("Open folder", self._open_folder)
        row.addWidget(self.open_btn)
        root.addLayout(row)

        row = QHBoxLayout()
        self.see_btn = self._button("See what you'd share", self._toggle_text)
        row.addWidget(self.see_btn)
        self.copy_btn = self._button("Copy for a GitHub issue", self._copy)
        row.addWidget(self.copy_btn)
        row.addStretch(1)
        root.addLayout(row)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text.setMinimumHeight(180)
        self.text.setAccessibleName("What you'd share")
        self.text.hide()
        root.addWidget(self.text, 1)

        row = QHBoxLayout()
        self.delete_btn = self._button("Delete my logs", self._delete)
        row.addWidget(self.delete_btn)
        self.said = self._note("")
        self.said.setWordWrap(False)
        row.addWidget(self.said, 1)
        root.addLayout(row)
        self._sure = QTimer(self)          # the second click must come soon
        self._sure.setSingleShot(True)
        self._sure.timeout.connect(self._not_sure)
        self.setMinimumWidth(460)
        self.refresh()
        self.resize(self.minimumWidth(), 10)
        self._fit()

    @staticmethod
    def _note(text):
        label = QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet("color: #b4bccb;")
        return label

    @staticmethod
    def _heading(text):
        label = QLabel(text)
        label.setStyleSheet("font-weight: bold;")
        return label

    @staticmethod
    def _button(text, slot):
        btn = QPushButton(text)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setAutoDefault(False)
        btn.setStyleSheet(_BTN)
        btn.clicked.connect(lambda _c=False: slot())
        return btn

    def refresh(self):
        self.activity_cb.blockSignals(True)      # another panel may have changed it
        self.activity_cb.setChecked(lumina_logging.activity())
        self.activity_cb.blockSignals(False)
        self.text.setPlainText(lumina_logging.share_text() or NOTHING)

    def _open_folder(self):
        folder = lumina_logging.log_folder()
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(folder)):
            self.said.setText("Couldn't open it: copy the folder's address instead.")

    def _toggle_text(self):
        self.refresh()
        show = self.text.isHidden()
        self.text.setVisible(show)
        self.see_btn.setText("Hide it" if show else "See what you'd share")
        self._fit()

    def _fit(self):
        """Just tall enough: adjustSize() misjudges the wrapped notes."""
        self.layout().activate()
        self.resize(self.width(), self.layout().totalHeightForWidth(self.width()))

    def _copy(self):
        """Exactly the text "See what you'd share" shows, as a code block."""
        if self.text.isHidden():      # else a line logged since would go unseen
            self.refresh()
        text = self.text.toPlainText()
        if text == NOTHING:
            self.said.setText(NOTHING)
            return
        QApplication.clipboard().setText("```\n" + text + "\n```\n")
        self.said.setText("Copied. Paste it into your GitHub issue.")

    def _delete(self):
        if not self._sure.isActive():
            self.delete_btn.setText("Click again to delete")
            self.said.setText("They can't be brought back.")
            self._sure.start(5000)
            return
        self._sure.stop()
        gone = lumina_logging.delete_logs()
        self.delete_btn.setText("Delete my logs")
        self.said.setText("Deleted." if gone else "Couldn't delete them: the file is in use.")
        self.refresh()

    def _not_sure(self):
        self.delete_btn.setText("Delete my logs")
        self.said.setText("")
