"""Provider credentials belong to the current Windows user, never in the repository."""
from __future__ import annotations

import ctypes
import os
import sys

import pywintypes
import win32cred
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from prontus.windows_shell import LOGO

PROVIDERS = {"Gemini": "GEMINI_API_KEY", "OpenAI": "OPENAI_API_KEY"}


def read(provider):
    try:
        data = win32cred.CredRead("Prontus/" + provider, win32cred.CRED_TYPE_GENERIC)
        return data["CredentialBlob"].decode("utf-16-le")
    except pywintypes.error as exc:
        if exc.winerror != 1168:
            raise
    return os.environ.get(PROVIDERS.get(provider, provider.upper() + "_API_KEY"), "").strip()


def save(provider, key):
    if not key:
        try:
            win32cred.CredDelete("Prontus/" + provider, win32cred.CRED_TYPE_GENERIC)
        except pywintypes.error as exc:
            if exc.winerror != 1168:
                raise
        return
    win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": "Prontus/" + provider,
                         "UserName": provider, "CredentialBlob": key,
                         "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE}, 0)


class Keys(QDialog):
    def __init__(self, parent=None, testing=False):
        super().__init__(parent)
        self.setWindowTitle("Prontus • AI providers")
        self.setWindowIcon(QIcon(str(LOGO)))
        self.setFixedWidth(485)
        self.setStyleSheet("""
            QDialog {background:#f4f8f7}
            QLabel,QCheckBox {color:#173c39; font:14px 'Segoe UI'}
            QLineEdit {border:1px solid #accac3;border-radius:8px;padding:11px;background:white;color:#17443d}
            QLineEdit:focus {border:2px solid #00786b}
            QPushButton {background:#00695f;color:white;padding:9px 20px;border-radius:8px}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 22, 25, 22)
        layout.setSpacing(12)
        heading = QLabel("Connect your AI providers")
        heading.setStyleSheet("font:600 22px 'Segoe UI';color:#0b3938")
        layout.addWidget(heading)
        info = QLabel("Keys are saved in Windows Credential Manager for you. Blank fields keep existing keys.")
        info.setWordWrap(True)
        layout.addWidget(info)
        self.fields = {}
        for provider in PROVIDERS:
            field = QLineEdit()
            field.setAccessibleName(provider + " API key")
            field.setEchoMode(QLineEdit.Password)
            field.setContextMenuPolicy(Qt.NoContextMenu)
            field.setPlaceholderText("Configured • Paste to replace" if read(provider) else "Paste API key")
            layout.addWidget(QLabel(provider + " API key"))
            layout.addWidget(field)
            clear = QCheckBox("Remove saved " + provider + " key")
            clear.setVisible(bool(read(provider)))
            clear.toggled.connect(field.setDisabled)
            layout.addWidget(clear)
            self.fields[provider] = field, clear
        self.test = QCheckBox("Allow one synthetic test per configured provider")
        self.test.setVisible(testing)
        layout.addWidget(self.test)
        note = QLabel("Tests send a generated image and question only. Charges may apply. No desktop or mic data.")
        note.setWordWrap(True)
        note.setVisible(testing)
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), 0x11)

    def accept(self):
        try:
            for provider, (field, clear) in self.fields.items():
                key = field.text().strip()
                if clear.isChecked():
                    save(provider, "")
                elif key:
                    if not key.isascii() or not key.isprintable() or " " in key or not 15 <= len(key) <= 1000:
                        QMessageBox.warning(self, "Check key", f"Enter a valid {provider} key without spaces.")
                        return
                    save(provider, key)
                field.clear()
        except (TypeError, pywintypes.error):
            QMessageBox.warning(self, "Could not save", "Windows Credential Manager could not save this key.")
            return
        super().accept()


if __name__ == "__main__":
    app = QApplication([])
    dialog = Keys(testing="--test" in sys.argv)
    dialog.setWindowFlag(Qt.WindowStaysOnTopHint)
    if dialog.exec() == QDialog.Accepted:
        print("Synthetic test authorized" if dialog.test.isChecked() else "Saved without test permission", flush=True)
    else:
        print("Cancelled", flush=True)
