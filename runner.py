"""PLC runner application implemented using PySide6."""

from PySide6 import QtCore, QtGui
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QListWidget,
    QHBoxLayout,
    QVBoxLayout,
    QMessageBox,
    QDialog,
    QCheckBox,
    QDialogButtonBox,
    QComboBox,
    QToolButton,
    QFrame,
)
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime

# hide console window on Windows to avoid stray cmd window
if os.name == "nt":
    try:
        import ctypes

        ctypes.windll.user32.ShowWindow(
            ctypes.windll.kernel32.GetConsoleWindow(),
            0,
        )
    except Exception:
        pass

from pycomm3 import LogixDriver
import pyodbc

CONFIG_FILE = "config.json"
TAG_DEFS = {}
TAG_ORDER = {}
DEFAULT_MACHINES = ["489", "499", "896", "495", "498", "897"]
CONNECTION_STRING = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=USMMFVDI00005\\MES_SERVER_2025;"
    "DATABASE=MES_Master;"
    "Trusted_Connection=yes;"
    "Encrypt=no;"
)


def load_config():
    cfg = {}
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE) as f:
            cfg = json.load(f)
    cfg.setdefault("plc_ip", "")
    cfg.setdefault("machines", DEFAULT_MACHINES.copy())
    cfg.setdefault("machine_tags", {m: [] for m in cfg["machines"]})
    return cfg


def save_config(cfg: dict) -> None:
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f)
    except Exception:
        pass


def ping(ip):
    if not ip:
        return False
    cmd = (
        ["ping", "-c", "1", ip]
        if os.name != "nt"
        else ["ping", "-n", "1", ip]
    )
    kwargs = {}
    if os.name == "nt":
        # prevent a console window from flashing for each ping
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    result = subprocess.run(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **kwargs,
    )
    return result.returncode == 0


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
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected(self) -> list[str]:
        return [c.text() for c in self._checks if c.isChecked()]


class MainWindow(QWidget):
    log_signal = QtCore.Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("PLC Dashboard")

        self.cfg = load_config()
        self.running = False
        self.thread: threading.Thread | None = None
        self.log_lines: list[str] = []
        self.log_signal.connect(self._append_log)

        layout = QVBoxLayout(self)

        # ----- configuration widgets -----
        ip_row = QHBoxLayout()
        self.ip_edit = QLineEdit()
        self.browse_btn = QPushButton("Browse")
        self.browse_btn.clicked.connect(self.connect_and_browse)
        ip_row.addWidget(QLabel("PLC IP:"))
        ip_row.addWidget(self.ip_edit)
        ip_row.addWidget(self.browse_btn)
        layout.addLayout(ip_row)

        machine_row = QHBoxLayout()
        machine_row.addWidget(QLabel("Machine:"))
        self.machine_combo = QComboBox()
        for m in self.cfg.get("machines", DEFAULT_MACHINES):
            self.machine_combo.addItem(str(m))
        self.machine_combo.currentIndexChanged.connect(self.load_machine_tags)
        machine_row.addWidget(self.machine_combo)
        layout.addLayout(machine_row)

        # collapsible add machine controls
        self.machine_toggle = QToolButton()
        self.machine_toggle.setText("Add Machine")
        self.machine_toggle.setCheckable(True)
        self.machine_toggle.setChecked(False)
        self.machine_toggle.setArrowType(QtCore.Qt.RightArrow)
        self.machine_toggle.clicked.connect(
            lambda checked: self.toggle_machine_section(checked)
        )
        layout.addWidget(self.machine_toggle)

        self.machine_section = QFrame()
        self.machine_section.setVisible(False)
        machine_edit_row = QHBoxLayout(self.machine_section)
        self.machine_edit = QLineEdit()
        self.machine_add_btn = QPushButton("Add")
        self.machine_add_btn.clicked.connect(self.add_machine)
        machine_edit_row.addWidget(self.machine_edit)
        machine_edit_row.addWidget(self.machine_add_btn)
        layout.addWidget(self.machine_section)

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
        layout.addLayout(lists_row)

        # ----- run control widgets -----
        btn_row = QHBoxLayout()
        self.run_btn = QPushButton("Run")
        self.run_btn.clicked.connect(self.start)
        btn_row.addWidget(self.run_btn)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop)
        btn_row.addWidget(self.stop_btn)
        layout.addLayout(btn_row)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log)

        self.status = QLabel()
        layout.addWidget(self.status)

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.update_status)
        self.timer.start(5000)
        self.update_status()

        self.load_from_cfg()

    def _append_log(self, msg: str) -> None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = f"{timestamp} - {msg}"
        self.log_lines.append(entry)
        if len(self.log_lines) > 500:
            self.log_lines = self.log_lines[-500:]
        self.log.setPlainText("\n".join(self.log_lines) + "\n")
        cursor = self.log.textCursor()
        cursor.movePosition(QtGui.QTextCursor.End)
        self.log.setTextCursor(cursor)

    def log_msg(self, msg: str) -> None:
        self.log_signal.emit(msg)

    # ----- configuration helpers -----
    def load_from_cfg(self) -> None:
        self.ip_edit.setText(self.cfg.get("plc_ip", ""))
        self.load_machine_tags()

    def save_to_cfg(self) -> None:
        self.cfg["plc_ip"] = self.ip_edit.text().strip()
        save_config(self.cfg)

    def update_status(self):
        ip = self.cfg.get("plc_ip", "")
        status = "Connected" if ping(ip) else "Disconnected"
        self.status.setText(f"PLC IP: {ip}   Status: {status}")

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
            self._update_available_list()
            self.load_machine_tags()
            QMessageBox.information(
                self,
                "Success",
                f"Fetched {len(tag_names)} tags",
            )
        except Exception as e:
            QMessageBox.critical(self, "Connection error", str(e))
        finally:
            self.browse_btn.setEnabled(True)

    def add_selected(self) -> None:
        indices = self.available_list.selectedIndexes()
        if not indices:
            return
        machine = self.machine_combo.currentText()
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
                                        (
                                            self.cfg
                                            .setdefault("machine_tags", {})
                                            .setdefault(machine, [])
                                            .append(entry)
                                        )
                                continue
                    if not self._in_selected(tag):
                        self.selected_list.addItem(tag)
                        (
                            self.cfg
                            .setdefault("machine_tags", {})
                            .setdefault(machine, [])
                            .append(tag)
                        )
            self.save_to_cfg()
            self._update_available_list()
        except Exception as e:
            QMessageBox.critical(self, "Read error", str(e))

    def remove_selected(self) -> None:
        indices = self.selected_list.selectedIndexes()
        machine = self.machine_combo.currentText()
        for idx in reversed(indices):
            entry = self.selected_list.takeItem(idx.row()).text()
            base = entry.split(".")[0]
            if entry in self.cfg.get("machine_tags", {}).get(machine, []):
                self.cfg["machine_tags"][machine].remove(entry)
            used = False
            for m, tags in self.cfg.get("machine_tags", {}).items():
                if any(t == base or t.startswith(f"{base}.") for t in tags):
                    used = True
                    break
            if not used:
                self._reinsert_available(base)
        self.save_to_cfg()
        self._update_available_list()

    def _in_selected(self, tag: str) -> bool:
        return any(
            self.selected_list.item(i).text() == tag
            for i in range(self.selected_list.count())
        )

    def _reinsert_available(self, tag: str) -> None:
        try:
            target_idx = TAG_ORDER[tag]
        except KeyError:
            self.available_list.addItem(tag)
            return
        items = [
            self.available_list.item(i).text()
            for i in range(self.available_list.count())
        ]
        insert_pos = len(items)
        for i, it in enumerate(items):
            if TAG_ORDER.get(it, float("inf")) > target_idx:
                insert_pos = i
                break
        self.available_list.insertItem(insert_pos, tag)

    def _update_available_list(self) -> None:
        assigned = {
            t.split(".")[0]
            for tags in self.cfg.get("machine_tags", {}).values()
            for t in tags
        }
        self.available_list.clear()
        for name in TAG_ORDER:
            if name not in assigned:
                self.available_list.addItem(name)

    def toggle_machine_section(self, checked: bool) -> None:
        """Show or hide the add-machine controls."""
        self.machine_section.setVisible(checked)
        arrow = QtCore.Qt.DownArrow if checked else QtCore.Qt.RightArrow
        self.machine_toggle.setArrowType(arrow)

    def load_machine_tags(self) -> None:
        self.selected_list.clear()
        machine = self.machine_combo.currentText()
        for tag in self.cfg.get("machine_tags", {}).get(machine, []):
            self.selected_list.addItem(tag)

    def add_machine(self) -> None:
        machine = self.machine_edit.text().strip()
        if not machine:
            return
        if machine not in self.cfg.get("machines", []):
            self.cfg["machines"].append(machine)
            self.cfg.setdefault("machine_tags", {})[machine] = []
            self.machine_combo.addItem(machine)
        self.machine_combo.setCurrentText(machine)
        self.machine_edit.clear()
        self.save_to_cfg()

    def _flatten(self, base: str, value):
        """Yield (tag, value) pairs for nested structures."""
        if isinstance(value, dict):
            for field, val in value.items():
                yield from self._flatten(f"{base}.{field}", val)
        elif isinstance(value, (list, tuple)):
            for idx, val in enumerate(value):
                yield from self._flatten(f"{base}[{idx}]", val)
        else:
            yield base, value

    def start(self):
        if self.running:
            return
        self.save_to_cfg()
        machine_tags = self.cfg.get("machine_tags", {})
        if not any(machine_tags.values()):
            QMessageBox.warning(self, "No tags", "Configure tags first")
            return
        self.running = True
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()
        self.log_msg("Started")

    def stop(self):
        self.running = False
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.log_msg("Stopped")

    def loop(self):
        while self.running:
            ip = self.cfg.get("plc_ip")
            machine_tags = self.cfg.get("machine_tags", {})
            try:
                with LogixDriver(ip) as plc, pyodbc.connect(
                    CONNECTION_STRING
                ) as conn:
                    cur = conn.cursor()
                    for machine, tags in machine_tags.items():
                        for tag in tags:
                            try:
                                res = plc.read(tag)
                            except Exception as e:
                                self.log_msg(f"Failed reading {tag}: {e}")
                                continue

                            if res is not None and res.value is not None:
                                ts = datetime.now()
                                for tname, val in self._flatten(
                                    tag,
                                    res.value,
                                ):
                                    cur.execute(
                                        (
                                            "INSERT INTO PLCData (Timestamp, "
                                            "TagName, Value, Machine) "
                                            "VALUES (?, ?, ?, ?)"
                                        ),
                                        ts,
                                        tname,
                                        str(val),
                                        machine,
                                    )
                                    self.log_msg(
                                        f"Wrote {machine}:{tname} = {val}"
                                    )
                    conn.commit()
                self.log_msg("Read and stored tags")
            except Exception as e:
                self.log_msg(f"Error: {e}")
            time.sleep(1)

    def closeEvent(self, event: QtCore.QEvent) -> None:  # pragma: no cover
        self.running = False
        if self.thread is not None:
            self.thread.join(timeout=1)
        self.save_to_cfg()
        super().closeEvent(event)


if __name__ == "__main__":
    # Relaunch using pythonw on Windows to avoid a console window
    if os.name == "nt" and not sys.executable.lower().endswith("pythonw.exe"):
        pythonw = sys.executable.replace("python.exe", "pythonw.exe")
        if os.path.exists(pythonw):
            subprocess.Popen([pythonw, os.path.abspath(__file__)])
            sys.exit()

    qt_app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    qt_app.exec()
