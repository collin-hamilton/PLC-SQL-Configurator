import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QCheckBox,
)

from pycomm3 import LogixDriver
import pyodbc

CONFIG_FILE = "config.json"
CONNECTION_STRING = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=USMMFVDI00005\\MES_SERVER_2025;"
    "DATABASE=MES_Master;"
    "Trusted_Connection=yes;"
    "Encrypt=no;"
)

def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {"plc_ip": "", "tags": []}

def save_config(cfg):
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f)

def ping(ip):
    if not ip:
        return False
    cmd = ["ping", "-c", "1", ip] if os.name != "nt" else ["ping", "-n", "1", ip]
    result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return result.returncode == 0

class FieldDialog(QDialog):
    def __init__(self, tag, fields, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Select fields for {tag}")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Select fields to import from {tag}:"))
        self.checkboxes = []
        for field in fields:
            cb = QCheckBox(field)
            layout.addWidget(cb)
            self.checkboxes.append(cb)
        layout.addWidget(QLabel("Leave all unchecked to import the entire tag"))
        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def selected_fields(self):
        return [c.text() for c in self.checkboxes if c.isChecked()]

class ConfigDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configure PLC")
        self.tag_defs = {}
        self.tag_order = {}

        layout = QVBoxLayout(self)
        ip_layout = QHBoxLayout()
        ip_layout.addWidget(QLabel("PLC IP:"))
        self.ip_edit = QLineEdit()
        ip_layout.addWidget(self.ip_edit, 1)
        self.browse_btn = QPushButton("Connect & Browse")
        self.browse_btn.clicked.connect(self.connect_and_browse)
        ip_layout.addWidget(self.browse_btn)
        layout.addLayout(ip_layout)

        list_layout = QHBoxLayout()
        self.available_list = QListWidget()
        list_layout.addWidget(self.available_list, 1)
        btn_layout = QVBoxLayout()
        self.add_btn = QPushButton("->")
        self.add_btn.clicked.connect(self.add_selected)
        btn_layout.addWidget(self.add_btn)
        self.remove_btn = QPushButton("<-")
        self.remove_btn.clicked.connect(self.remove_selected)
        btn_layout.addWidget(self.remove_btn)
        btn_layout.addStretch()
        list_layout.addLayout(btn_layout)
        self.selected_list = QListWidget()
        list_layout.addWidget(self.selected_list, 1)
        layout.addLayout(list_layout)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.apply_and_close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.load_config()

    def load_config(self):
        cfg = load_config()
        self.ip_edit.setText(cfg.get("plc_ip", ""))
        self.selected_list.addItems(cfg.get("tags", []))

    def apply_and_close(self):
        cfg = {
            "plc_ip": self.ip_edit.text().strip(),
            "tags": [self.selected_list.item(i).text() for i in range(self.selected_list.count())],
        }
        save_config(cfg)
        self.accept()

    def connect_and_browse(self):
        plc_ip = self.ip_edit.text().strip()
        if not plc_ip:
            QMessageBox.critical(self, "Error", "Please enter PLC IP")
            return
        self.browse_btn.setEnabled(False)
        QApplication.processEvents()
        try:
            with LogixDriver(plc_ip) as plc:
                tags = plc.get_tag_list('*')
            self.tag_defs = {t['tag_name']: t for t in tags}
            tag_names = list(self.tag_defs.keys())
            self.tag_order = {name: i for i, name in enumerate(tag_names)}
            prev_sel = [self.selected_list.item(i).text() for i in range(self.selected_list.count())]
            self.available_list.clear()
            self.selected_list.clear()
            bases_selected = {s.split('.')[0] for s in prev_sel if s.split('.')[0] in tag_names}
            for name in tag_names:
                if name not in bases_selected:
                    self.available_list.addItem(name)
            for tag in prev_sel:
                if tag.split('.')[0] in tag_names:
                    self.selected_list.addItem(tag)
            QMessageBox.information(self, "Success", f"Fetched {len(tag_names)} tags")
        except Exception as e:
            QMessageBox.critical(self, "Connection error", str(e))
        finally:
            self.browse_btn.setEnabled(True)

    def _reinsert_available(self, tag):
        if tag not in self.tag_order:
            self.available_list.addItem(tag)
            return
        items = [self.available_list.item(i).text() for i in range(self.available_list.count())]
        insert_pos = len(items)
        for i, it in enumerate(items):
            if self.tag_order.get(it, float('inf')) > self.tag_order[tag]:
                insert_pos = i
                break
        self.available_list.insertItem(insert_pos, tag)

    def add_selected(self):
        items = self.available_list.selectedItems()
        if not items:
            return
        plc_ip = self.ip_edit.text().strip()
        try:
            with LogixDriver(plc_ip) as plc:
                for item in items:
                    tag = item.text()
                    row = self.available_list.row(item)
                    self.available_list.takeItem(row)
                    fields = None
                    try:
                        res = plc.read(tag)
                        if res is not None and isinstance(res.value, dict):
                            fields = list(res.value.keys())
                    except Exception:
                        fields = None
                    if fields:
                        dlg = FieldDialog(tag, fields, self)
                        if dlg.exec_():
                            chosen = dlg.selected_fields()
                            if chosen:
                                for field in chosen:
                                    entry = f"{tag}.{field}"
                                    if not self._is_selected(entry):
                                        self.selected_list.addItem(entry)
                                continue
                    if not self._is_selected(tag):
                        self.selected_list.addItem(tag)
        except Exception as e:
            QMessageBox.critical(self, "Read error", str(e))

    def _is_selected(self, entry):
        for i in range(self.selected_list.count()):
            if self.selected_list.item(i).text() == entry:
                return True
        return False

    def remove_selected(self):
        items = self.selected_list.selectedItems()
        for item in items:
            text = item.text()
            row = self.selected_list.row(item)
            self.selected_list.takeItem(row)
            base = text.split('.')[0]
            still = any(
                self.selected_list.item(i).text() == base or self.selected_list.item(i).text().startswith(f"{base}.")
                for i in range(self.selected_list.count())
            )
            if not still:
                self._reinsert_available(base)

class RunnerWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PLC Runner")
        self.cfg = load_config()
        self.running = False
        self.thread = None
        self.log_lines = []

        layout = QVBoxLayout(self)
        btn_layout = QHBoxLayout()
        self.run_btn = QPushButton("Run")
        self.run_btn.clicked.connect(self.start)
        btn_layout.addWidget(self.run_btn)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.clicked.connect(self.stop)
        self.stop_btn.setEnabled(False)
        btn_layout.addWidget(self.stop_btn)
        self.cfg_btn = QPushButton("Reconfigure")
        self.cfg_btn.clicked.connect(self.reconfigure)
        btn_layout.addWidget(self.cfg_btn)
        layout.addLayout(btn_layout)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log)

        self.status = QLabel()
        layout.addWidget(self.status)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_status)
        self.timer.start(5000)
        self.update_status()

    def log_msg(self, msg):
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = f"{ts} - {msg}"
        self.log_lines.append(entry)
        if len(self.log_lines) > 500:
            self.log_lines = self.log_lines[-500:]
        self.log.setPlainText("\n".join(self.log_lines))
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def update_status(self):
        ip = self.cfg.get("plc_ip", "")
        status = "Connected" if ping(ip) else "Disconnected"
        self.status.setText(f"PLC IP: {ip}   Status: {status}")

    def start(self):
        if self.running:
            return
        if not self.cfg.get("tags"):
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

    def reconfigure(self):
        self.stop()
        dlg = ConfigDialog(self)
        dlg.exec_()
        self.cfg = load_config()
        self.update_status()
        self.log_msg("Configuration reloaded")

    def loop(self):
        while self.running:
            ip = self.cfg.get("plc_ip")
            tags = self.cfg.get("tags", [])
            try:
                with LogixDriver(ip) as plc, pyodbc.connect(CONNECTION_STRING) as conn:
                    cur = conn.cursor()
                    for tag in tags:
                        try:
                            res = plc.read(tag)
                        except Exception as e:
                            self.log_msg(f"Failed reading {tag}: {e}")
                            continue
                        if res is not None and res.value is not None:
                            ts = datetime.now()
                            if isinstance(res.value, dict):
                                for field, val in res.value.items():
                                    cur.execute(
                                        "INSERT INTO PLCData (Timestamp, TagName, Value) VALUES (?, ?, ?)",
                                        ts,
                                        f"{tag}.{field}",
                                        str(val),
                                    )
                                    self.log_msg(f"Wrote {tag}.{field} = {val}")
                            else:
                                cur.execute(
                                    "INSERT INTO PLCData (Timestamp, TagName, Value) VALUES (?, ?, ?)",
                                    ts,
                                    tag,
                                    str(res.value),
                                )
                                self.log_msg(f"Wrote {tag} = {res.value}")
                    conn.commit()
                self.log_msg("Read and stored tags")
            except Exception as e:
                self.log_msg(f"Error: {e}")
            time.sleep(1)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    cfg = load_config()
    if not cfg.get("plc_ip") or not cfg.get("tags"):
        dlg = ConfigDialog()
        dlg.exec_()
    win = RunnerWindow()
    win.show()
    sys.exit(app.exec())
