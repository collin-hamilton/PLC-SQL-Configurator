"""PLC Tag selection utility using PySide6.

This is a simplified reimplementation of the original Tkinter based tool.
It allows the user to connect to a PLC, browse tags and select which ones
should be stored in the configuration file.
"""

from __future__ import annotations

import json
import os

from PySide6 import QtCore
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
    QDialog,
    QCheckBox,
    QDialogButtonBox,
)

from pycomm3 import LogixDriver

CONFIG_FILE = "config.json"
TAG_DEFS = {}
TAG_ORDER = {}


def load_config() -> dict:
    """Load existing configuration if available."""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_config(cfg: dict) -> None:
    """Persist configuration to disk."""
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f)
    except Exception:
        pass


class FieldDialog(QDialog):
    """Dialog for selecting fields of a structured tag."""

    def __init__(self, parent: QWidget, tag: str, fields: list[str]):
        super().__init__(parent)
        self.setWindowTitle(f"Select fields for {tag}")
        self._checks: list[QCheckBox] = []

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Select fields to import from {tag}:"))
        for field in fields:
            cb = QCheckBox(field)
            layout.addWidget(cb)
            self._checks.append(cb)
        layout.addWidget(
            QLabel("Leave all unchecked to import the entire tag")
        )
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected(self) -> list[str]:
        return [c.text() for c in self._checks if c.isChecked()]


class Browser(QWidget):
    """Main application window."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("PLC Tag Import Utility")

        self.ip_edit = QLineEdit()
        self.browse_btn = QPushButton("Connect & Browse")
        self.browse_btn.clicked.connect(self.connect_and_browse)

        ip_row = QHBoxLayout()
        ip_row.addWidget(QLabel("PLC IP:"))
        ip_row.addWidget(self.ip_edit)
        ip_row.addWidget(self.browse_btn)

        self.available_list = QListWidget()
        self.selected_list = QListWidget()

        self.add_btn = QPushButton("->")
        self.add_btn.clicked.connect(self.add_selected)
        self.remove_btn = QPushButton("<-")
        self.remove_btn.clicked.connect(self.remove_selected)
        mid_col = QVBoxLayout()
        mid_col.addWidget(self.add_btn)
        mid_col.addWidget(self.remove_btn)
        lists_row = QHBoxLayout()
        lists_row.addWidget(self.available_list)
        lists_row.addLayout(mid_col)
        lists_row.addWidget(self.selected_list)

        self.apply_btn = QPushButton("Apply and Close")
        self.apply_btn.clicked.connect(self.apply_and_close)

        layout = QVBoxLayout(self)
        layout.addLayout(ip_row)
        layout.addLayout(lists_row)
        layout.addWidget(self.apply_btn)

        self.cfg = load_config()
        self.load_from_cfg()

    # ----- utility methods -----
    def load_from_cfg(self) -> None:
        self.ip_edit.setText(self.cfg.get("plc_ip", ""))
        for tag in self.cfg.get("tags", []):
            self.selected_list.addItem(tag)

    def save_to_cfg(self) -> None:
        self.cfg = {
            "plc_ip": self.ip_edit.text().strip(),
            "tags": [self.selected_list.item(i).text() for i in range(self.selected_list.count())],
        }
        save_config(self.cfg)

    # ----- slots -----
    def connect_and_browse(self) -> None:
        plc_ip = self.ip_edit.text().strip()
        if not plc_ip:
            QMessageBox.critical(self, "Error", "Please enter PLC IP")
            return

        self.browse_btn.setEnabled(False)
        QApplication.processEvents()

        global TAG_DEFS, TAG_ORDER
        try:
            with LogixDriver(plc_ip) as plc:
                tags = plc.get_tag_list("*")
            TAG_DEFS = {t["tag_name"]: t for t in tags}
            tag_names = list(TAG_DEFS.keys())
            TAG_ORDER = {name: i for i, name in enumerate(tag_names)}

            previous = [self.selected_list.item(i).text() for i in range(self.selected_list.count())]
            self.available_list.clear()
            self.selected_list.clear()

            bases_selected = {p.split(".")[0] for p in previous if p.split(".")[0] in tag_names}
            for name in tag_names:
                if name not in bases_selected:
                    self.available_list.addItem(name)
            for tag in previous:
                if tag.split(".")[0] in tag_names:
                    self.selected_list.addItem(tag)
            QMessageBox.information(self, "Success", f"Fetched {len(tag_names)} tags")
        except Exception as e:  # pragma: no cover - interactive feedback
            QMessageBox.critical(self, "Connection error", str(e))
        finally:
            self.browse_btn.setEnabled(True)

    def add_selected(self) -> None:
        indices = self.available_list.selectedIndexes()
        if not indices:
            return
        plc_ip = self.ip_edit.text().strip()
        try:
            with LogixDriver(plc_ip) as plc:
                for idx in reversed(indices):
                    item = self.available_list.takeItem(idx.row())
                    tag = item.text()
                    fields = None
                    try:
                        res = plc.read(tag)
                        if res is not None and isinstance(res.value, dict):
                            fields = list(res.value.keys())
                    except Exception:
                        fields = None
                    if fields:
                        dlg = FieldDialog(self, tag, fields)
                        if dlg.exec() == QDialog.Accepted:
                            chosen = dlg.selected()
                            if chosen:
                                for field in chosen:
                                    entry = f"{tag}.{field}"
                                    if not self._in_selected(entry):
                                        self.selected_list.addItem(entry)
                                continue
                    if not self._in_selected(tag):
                        self.selected_list.addItem(tag)
        except Exception as e:
            QMessageBox.critical(self, "Read error", str(e))

    def remove_selected(self) -> None:
        indices = self.selected_list.selectedIndexes()
        for idx in reversed(indices):
            entry = self.selected_list.takeItem(idx.row()).text()
            base = entry.split(".")[0]
            remaining = [self.selected_list.item(i).text() for i in range(self.selected_list.count())]
            if not any(item == base or item.startswith(f"{base}.") for item in remaining):
                self._reinsert_available(base)

    def apply_and_close(self) -> None:
        self.save_to_cfg()
        self.close()

    # ----- helpers -----
    def _in_selected(self, tag: str) -> bool:
        return any(self.selected_list.item(i).text() == tag for i in range(self.selected_list.count()))

    def _reinsert_available(self, tag: str) -> None:
        try:
            target_idx = TAG_ORDER[tag]
        except KeyError:
            self.available_list.addItem(tag)
            return
        items = [self.available_list.item(i).text() for i in range(self.available_list.count())]
        insert_pos = len(items)
        for i, it in enumerate(items):
            if TAG_ORDER.get(it, float("inf")) > target_idx:
                insert_pos = i
                break
        self.available_list.insertItem(insert_pos, tag)

    def closeEvent(self, event: QtCore.QEvent) -> None:  # pragma: no cover - GUI
        self.save_to_cfg()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication([])
    browser = Browser()
    browser.show()
    app.exec()
