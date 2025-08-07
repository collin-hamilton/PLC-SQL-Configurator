"""Simple tag browser and editor for Allen-Bradley Logix PLCs.

Allows the user to connect to a Logix PLC, browse available tags and view or
modify their values. The interface is intentionally minimal and mirrors the
style of the other scripts in this repository."""

from __future__ import annotations

import ast
from typing import Any

from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QLineEdit,
    QPushButton,
    QListWidget,
    QVBoxLayout,
    QHBoxLayout,
    QMessageBox,
)

from pycomm3 import LogixDriver


class TagEditor(QWidget):
    """window used to browse tags on a plc and edit their values."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("AB PLC Tag Browser")

        # ip entry and browse button
        self.ip_edit = QLineEdit()
        self.browse_btn = QPushButton("Browse")
        self.browse_btn.clicked.connect(self.browse_tags)
        ip_row = QHBoxLayout()
        ip_row.addWidget(QLabel("PLC IP:"))
        ip_row.addWidget(self.ip_edit)
        ip_row.addWidget(self.browse_btn)

        # list of tag names
        self.tag_list = QListWidget()
        self.tag_list.itemSelectionChanged.connect(self.read_value)

        # value entry with read and write buttons
        self.value_edit = QLineEdit()
        self.read_btn = QPushButton("Read")
        self.read_btn.clicked.connect(self.read_value)
        self.write_btn = QPushButton("Write")
        self.write_btn.clicked.connect(self.write_value)
        val_row = QHBoxLayout()
        val_row.addWidget(self.value_edit)
        val_row.addWidget(self.read_btn)
        val_row.addWidget(self.write_btn)

        layout = QVBoxLayout(self)
        layout.addLayout(ip_row)
        layout.addWidget(self.tag_list)
        layout.addLayout(val_row)

    # ----- plc helpers -----
    def _connect(self) -> LogixDriver:
        plc_ip = self.ip_edit.text().strip()
        if not plc_ip:
            raise RuntimeError("please enter plc ip")
        return LogixDriver(plc_ip)

    def browse_tags(self) -> None:
        try:
            with self._connect() as plc:
                tags = plc.get_tag_list("*")
            self.tag_list.clear()
            for tag in tags:
                self.tag_list.addItem(tag["tag_name"])
        except Exception as e:
            QMessageBox.critical(self, "browse error", str(e))

    def read_value(self) -> None:
        items = self.tag_list.selectedItems()
        if not items:
            return
        tag = items[0].text()
        try:
            with self._connect() as plc:
                res = plc.read(tag)
            if res is None:
                raise RuntimeError("no response")
            self.value_edit.setText(str(res.value))
        except Exception as e:
            QMessageBox.critical(self, "read error", str(e))

    def write_value(self) -> None:
        items = self.tag_list.selectedItems()
        if not items:
            return
        tag = items[0].text()
        raw = self.value_edit.text()
        try:
            val: Any
            try:
                val = ast.literal_eval(raw)
            except Exception:
                val = raw
            with self._connect() as plc:
                plc.write(tag, val)
            self.read_value()
        except Exception as e:
            QMessageBox.critical(self, "write error", str(e))


if __name__ == "__main__":
    app = QApplication([])
    editor = TagEditor()
    editor.show()
    app.exec()
