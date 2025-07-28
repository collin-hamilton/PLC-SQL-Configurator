"""PLC runner application implemented using PySide6."""

from PySide6 import QtCore, QtGui
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QPushButton,
    QLabel,
    QTextEdit,
    QHBoxLayout,
    QVBoxLayout,
    QMessageBox,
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

        ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
    except Exception:
        pass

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


def ping(ip):
    if not ip:
        return False
    cmd = ["ping", "-c", "1", ip] if os.name != "nt" else ["ping", "-n", "1", ip]
    result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return result.returncode == 0


class RunnerApp(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("PLC Runner")

        self.cfg = load_config()
        self.running = False
        self.thread: threading.Thread | None = None
        self.log_lines: list[str] = []

        layout = QVBoxLayout(self)

        btn_row = QHBoxLayout()
        self.run_btn = QPushButton("Run")
        self.run_btn.clicked.connect(self.start)
        btn_row.addWidget(self.run_btn)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop)
        btn_row.addWidget(self.stop_btn)

        self.cfg_btn = QPushButton("Reconfigure")
        self.cfg_btn.clicked.connect(self.reconfigure)
        btn_row.addWidget(self.cfg_btn)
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

    def log_msg(self, msg):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = f"{timestamp} - {msg}"
        self.log_lines.append(entry)
        if len(self.log_lines) > 500:
            self.log_lines = self.log_lines[-500:]
        self.log.setPlainText("\n".join(self.log_lines) + "\n")
        cursor = self.log.textCursor()
        cursor.movePosition(QtGui.QTextCursor.End)
        self.log.setTextCursor(cursor)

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
        # hide main window while configuration utility is open
        self.hide()
        subprocess.run([
            sys.executable,
            os.path.join(os.path.dirname(__file__), "plc_tag_browser.py"),
        ])
        self.show()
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
    # Relaunch using pythonw on Windows to avoid a console window
    if os.name == "nt" and not sys.executable.lower().endswith("pythonw.exe"):
        pythonw = sys.executable.replace("python.exe", "pythonw.exe")
        if os.path.exists(pythonw):
            subprocess.Popen([pythonw, os.path.abspath(__file__)])
            sys.exit()

    cfg = load_config()
    if not cfg.get("plc_ip") or not cfg.get("tags"):
        subprocess.run([
            sys.executable,
            os.path.join(os.path.dirname(__file__), "plc_tag_browser.py"),
        ])
    qt_app = QApplication(sys.argv)
    window = RunnerApp()
    window.show()
    qt_app.exec()
