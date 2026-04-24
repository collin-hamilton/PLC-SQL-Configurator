from __future__ import annotations

import sys

from PySide6 import QtCore
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pycomm3 import LogixDriver

from plc_sql_core import DEFAULT_MACHINES, load_config, save_config


class FieldDialog(QDialog):
    """Dialog for selecting individual fields from a structured PLC tag."""

    def __init__(self, parent: QWidget, tag: str, fields: list[str]):
        super().__init__(parent)
        self.setWindowTitle(f"Select fields for {tag}")
        self._checks: list[QCheckBox] = []

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Select fields to import from {tag}:"))
        for field in fields:
            checkbox = QCheckBox(field)
            layout.addWidget(checkbox)
            self._checks.append(checkbox)
        layout.addWidget(QLabel("Leave all unchecked to import the entire tag"))

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected(self) -> list[str]:
        return [check.text() for check in self._checks if check.isChecked()]


class TagBrowser(QWidget):
    """Browse PLC tags and save machine-specific monitoring selections."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("PLC Tag Configurator")
        self.cfg = load_config()
        self.tag_defs: dict[str, dict] = {}

        self.ip_edit = QLineEdit(self.cfg.get("plc_ip", ""))
        self.browse_btn = QPushButton("Browse")
        self.browse_btn.clicked.connect(self.browse_tags)

        ip_row = QHBoxLayout()
        ip_row.addWidget(QLabel("PLC IP:"))
        ip_row.addWidget(self.ip_edit)
        ip_row.addWidget(self.browse_btn)

        self.machine_combo = QComboBox()
        for machine in self.cfg.get("machines", DEFAULT_MACHINES):
            self.machine_combo.addItem(str(machine))
        self.machine_combo.currentIndexChanged.connect(self.load_machine_tags)

        self.machine_edit = QLineEdit()
        self.machine_add_btn = QPushButton("Add Machine")
        self.machine_add_btn.clicked.connect(self.add_machine)

        machine_row = QHBoxLayout()
        machine_row.addWidget(QLabel("Machine:"))
        machine_row.addWidget(self.machine_combo)
        machine_row.addWidget(self.machine_edit)
        machine_row.addWidget(self.machine_add_btn)

        self.available_list = QListWidget()
        self.available_list.setSelectionMode(QListWidget.ExtendedSelection)
        self.selected_list = QListWidget()
        self.selected_list.setSelectionMode(QListWidget.ExtendedSelection)

        self.add_btn = QPushButton("->")
        self.add_btn.clicked.connect(self.add_selected)
        self.remove_btn = QPushButton("<-")
        self.remove_btn.clicked.connect(self.remove_selected)

        move_col = QVBoxLayout()
        move_col.addStretch()
        move_col.addWidget(self.add_btn)
        move_col.addWidget(self.remove_btn)
        move_col.addStretch()

        lists_row = QHBoxLayout()
        lists_row.addWidget(self.available_list)
        lists_row.addLayout(move_col)
        lists_row.addWidget(self.selected_list)

        self.save_btn = QPushButton("Save")
        self.save_btn.clicked.connect(self.save_to_cfg)

        layout = QVBoxLayout(self)
        layout.addLayout(ip_row)
        layout.addLayout(machine_row)
        layout.addLayout(lists_row)
        layout.addWidget(self.save_btn)

        self.load_machine_tags()

    def browse_tags(self) -> None:
        plc_ip = self.ip_edit.text().strip()
        if not plc_ip:
            QMessageBox.warning(self, "Missing PLC IP", "Please enter a PLC IP")
            return

        self.browse_btn.setEnabled(False)
        QApplication.processEvents()
        try:
            with LogixDriver(plc_ip) as plc:
                tags = plc.get_tag_list("*")
            self.tag_defs = {tag["tag_name"]: tag for tag in tags}
            self.available_list.clear()
            for name in self.tag_defs:
                self.available_list.addItem(name)
            QMessageBox.information(
                self,
                "Tags loaded",
                f"Fetched {len(self.tag_defs)} tags",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Connection error", str(exc))
        finally:
            self.browse_btn.setEnabled(True)

    def add_selected(self) -> None:
        plc_ip = self.ip_edit.text().strip()
        if not plc_ip:
            QMessageBox.warning(self, "Missing PLC IP", "Please enter a PLC IP")
            return

        selected = [item.text() for item in self.available_list.selectedItems()]
        if not selected:
            return

        machine = self.machine_combo.currentText()
        try:
            with LogixDriver(plc_ip) as plc:
                for tag in selected:
                    fields = self._read_structure_fields(plc, tag)
                    if fields:
                        dialog = FieldDialog(self, tag, fields)
                        if dialog.exec() == QDialog.Accepted:
                            chosen = dialog.selected()
                            if chosen:
                                for field in chosen:
                                    self._add_tag(machine, f"{tag}.{field}")
                                continue
                    self._add_tag(machine, tag)
            self.save_to_cfg()
        except Exception as exc:
            QMessageBox.critical(self, "Read error", str(exc))

    def remove_selected(self) -> None:
        machine = self.machine_combo.currentText()
        tags = self.cfg.setdefault("machine_tags", {}).setdefault(machine, [])
        for item in self.selected_list.selectedItems():
            tag = item.data(QtCore.Qt.UserRole)
            if tag in tags:
                tags.remove(tag)
            self.selected_list.takeItem(self.selected_list.row(item))
        self.save_to_cfg()

    def add_machine(self) -> None:
        machine = self.machine_edit.text().strip()
        if not machine:
            return
        if machine not in self.cfg["machines"]:
            self.cfg["machines"].append(machine)
            self.cfg.setdefault("machine_tags", {})[machine] = []
            self.machine_combo.addItem(machine)
        self.machine_combo.setCurrentText(machine)
        self.machine_edit.clear()
        self.save_to_cfg()

    def load_machine_tags(self) -> None:
        self.selected_list.clear()
        machine = self.machine_combo.currentText()
        for tag in self.cfg.get("machine_tags", {}).get(machine, []):
            item = QListWidgetItem(tag)
            item.setData(QtCore.Qt.UserRole, tag)
            self.selected_list.addItem(item)

    def save_to_cfg(self) -> None:
        self.cfg["plc_ip"] = self.ip_edit.text().strip()
        try:
            save_config(self.cfg)
        except Exception as exc:
            QMessageBox.critical(self, "Save error", str(exc))

    def _add_tag(self, machine: str, tag: str) -> None:
        tags = self.cfg.setdefault("machine_tags", {}).setdefault(machine, [])
        if tag in tags:
            return
        tags.append(tag)
        item = QListWidgetItem(tag)
        item.setData(QtCore.Qt.UserRole, tag)
        self.selected_list.addItem(item)

    @staticmethod
    def _read_structure_fields(plc: LogixDriver, tag: str) -> list[str]:
        try:
            result = plc.read(tag)
        except Exception:
            return []
        value = getattr(result, "value", None)
        if isinstance(value, dict):
            return list(value)
        return []

    def closeEvent(self, event: QtCore.QEvent) -> None:  # pragma: no cover
        self.save_to_cfg()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    browser = TagBrowser()
    browser.show()
    app.exec()
