"""plc runner application implemented using pyside6.

this program provides a dashboard for reading tags from a logix plc and
storing them in a sql database. it also allows configuring which machines and
tags are monitored. the interface is built with pyside6."""

from PySide6 import QtCore, QtGui
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QListWidget,
    QListWidgetItem,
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
from datetime import datetime, time as dt_time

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

# path to the json configuration file shared with the browser utility
CONFIG_FILE = "config.json"
# last tag definitions loaded from the plc
TAG_DEFS = {}
# mapping used to keep tags in their original order
TAG_ORDER = {}
# default list of machine numbers shown on first run
DEFAULT_MACHINES = ["489", "499", "896", "495", "498", "897"]
# odbc connection string for the sql server database
CONNECTION_STRING = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=USMMFVDI00005\\MES_SERVER_2025;"
    "DATABASE=MES_Master;"
    "Trusted_Connection=yes;"
    "Encrypt=no;"
)

# ----- runtime schedule -----
# times when data collection should be active
RUN_START = dt_time(6, 30)
RUN_END = dt_time(22, 30)
# monday is 0 and sunday is 6; the factory runs monday through saturday
RUN_DAYS = set(range(6))

# base tag used for the idle logging workflow
IDLE_ROOT_TAG = "Auto898"


def idle_tag(subtag: str) -> str:
    """Return the fully qualified idle tag name."""
    return f"{IDLE_ROOT_TAG}.{subtag}"


def load_config():
    """read configuration values from disk or initialize defaults."""
    cfg = {}
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE) as f:
            cfg = json.load(f)
    cfg.setdefault("plc_ip", "")
    cfg.setdefault("machines", DEFAULT_MACHINES.copy())
    cfg.setdefault("machine_tags", {m: [] for m in cfg["machines"]})
    return cfg


def save_config(cfg: dict) -> None:
    """write the current configuration dictionary to disk."""
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f)
    except Exception:
        pass


def ping(ip):
    """check connectivity to the given ip address using the system ping."""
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


def factory_open(now: datetime | None = None) -> bool:
    """return true when the current time falls inside normal production hours."""
    now = now or datetime.now()
    return (
        now.weekday() in RUN_DAYS
        and RUN_START <= now.time() <= RUN_END
    )


class FieldDialog(QDialog):
    """dialog for choosing fields of a structured tag."""

    def __init__(self, parent: QWidget, tag: str, fields: list[str]):
        super().__init__(parent)
        # store check boxes for each possible field
        self.setWindowTitle(f"Select fields for {tag}")
        self._checks: list[QCheckBox] = []

        layout = QVBoxLayout(self)
        # instructions label shown above the list
        layout.addWidget(QLabel(f"Select fields to import from {tag}:"))
        for field in fields:
            # create a check box for every field name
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
        # return a list of field names that the user chose
        return [c.text() for c in self._checks if c.isChecked()]
class MainWindow(QWidget):
    """primary gui window used during runtime."""

    log_signal = QtCore.Signal(str)
    idle_log_signal = QtCore.Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("PLC Dashboard")

        # internal state used during runs
        self.cfg = load_config()
        self.running = False
        self.thread: threading.Thread | None = None
        self.log_lines: list[str] = []
        self.idle_log_lines: list[str] = []
        self.last_closed_log = 0.0
        # route log messages from worker thread back to the gui
        self.log_signal.connect(self._append_log)
        self.idle_log_signal.connect(self._append_idle_log)

        # state used for the idle checker workflow
        self._idle_phase = 0  # current step in the sequence
        self._idle_logged: set[int] = set()  # tracks which "listening" messages were shown
        self._idle_uid = 0
        self._idle_first = ""
        self._idle_last = ""
        self._idle_reason = ""
        self._idle_type = 0

        layout = QVBoxLayout(self)

        # ----- configuration widgets -----
        # row for entering the plc ip and browsing available tags
        ip_row = QHBoxLayout()
        self.ip_edit = QLineEdit()
        self.browse_btn = QPushButton("Browse")
        self.browse_btn.clicked.connect(self.connect_and_browse)
        ip_row.addWidget(QLabel("PLC IP:"))
        ip_row.addWidget(self.ip_edit)
        ip_row.addWidget(self.browse_btn)
        layout.addLayout(ip_row)

        # machine controls column
        self.machine_combo = QComboBox()
        for m in self.cfg.get("machines", DEFAULT_MACHINES):
            self.machine_combo.addItem(str(m))
        self.machine_combo.currentIndexChanged.connect(self.load_machine_tags)

        self.machine_toggle = QToolButton()
        # collapsible section for adding additional machines
        self.machine_toggle.setText("\u25BA Add Machine")
        self.machine_toggle.setCheckable(True)
        self.machine_toggle.setChecked(False)
        self.machine_toggle.clicked.connect(self.toggle_machine_section)
        self.machine_toggle.setToolButtonStyle(QtCore.Qt.ToolButtonTextOnly)

        self.machine_section = QFrame()
        # initially hidden widget containing add-machine controls
        self.machine_section.setVisible(False)
        machine_section_layout = QVBoxLayout(self.machine_section)
        machine_section_layout.addWidget(
            QLabel("Enter a new machine number and press Add")
        )
        machine_edit_row = QHBoxLayout()
        self.machine_edit = QLineEdit()
        self.machine_add_btn = QPushButton("Add")
        # button inserts the new machine number into the combo box
        self.machine_add_btn.clicked.connect(self.add_machine)
        machine_edit_row.addWidget(self.machine_edit)
        machine_edit_row.addWidget(self.machine_add_btn)
        machine_section_layout.addLayout(machine_edit_row)

        machine_col = QVBoxLayout()
        row = QHBoxLayout()
        row.addWidget(QLabel("Machine:"))
        row.addWidget(self.machine_combo)
        machine_col.addLayout(row)
        machine_col.addWidget(self.machine_toggle)
        machine_col.addWidget(self.machine_section)
        machine_col.addStretch()

        # lists used to manage which tags are monitored for each machine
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
        lists_row.addLayout(machine_col)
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

        self.reset_idle_btn = QPushButton("Reset Idle")
        self.reset_idle_btn.clicked.connect(self.reset_idle_logger)
        btn_row.addWidget(self.reset_idle_btn)
        layout.addLayout(btn_row)

        # text box displaying recent log messages
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log)

        # idle-specific log shown beneath the main log
        self.idle_log = QTextEdit()
        self.idle_log.setReadOnly(True)
        self.idle_log.setMaximumHeight(120)
        layout.addWidget(self.idle_log)

        self.status = QLabel()
        layout.addWidget(self.status)

        # periodically refresh plc connection status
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

    def _append_idle_log(self, msg: str) -> None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = f"{timestamp} - {msg}"
        self.idle_log_lines.append(entry)
        if len(self.idle_log_lines) > 500:
            self.idle_log_lines = self.idle_log_lines[-500:]
        self.idle_log.setPlainText("\n".join(self.idle_log_lines) + "\n")
        cursor = self.idle_log.textCursor()
        cursor.movePosition(QtGui.QTextCursor.End)
        self.idle_log.setTextCursor(cursor)

    def idle_log_msg(self, msg: str) -> None:
        self.idle_log_signal.emit(msg)

    # ----- configuration helpers -----
    def load_from_cfg(self) -> None:
        # fill gui fields from configuration on startup
        self.ip_edit.setText(self.cfg.get("plc_ip", ""))
        self.load_machine_tags()

    def save_to_cfg(self) -> None:
        # store current gui state in the config file
        self.cfg["plc_ip"] = self.ip_edit.text().strip()
        save_config(self.cfg)

    def update_status(self):
        # called periodically to show connection state
        ip = self.cfg.get("plc_ip", "")
        status = "Connected" if ping(ip) else "Disconnected"
        self.status.setText(f"PLC IP: {ip}   Status: {status}")

    def connect_and_browse(self) -> None:
        # fetch the list of tags from the plc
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
        # add tags from the available list to the selected list
        indices = self.available_list.selectedIndexes()
        if not indices:
            return
        machine = self.machine_combo.currentText()
        plc_ip = self.ip_edit.text().strip()
        try:
            with LogixDriver(plc_ip) as plc:
                for idx in indices:
                    tag = self.available_list.item(idx.row()).text()
                    fields = None
                    try:
                        res = plc.read(tag)
                        if res is not None and isinstance(res.value, dict):
                            fields = list(res.value.keys())
                    except Exception:
                        fields = None
                    if fields:
                        # ask the user which fields of the structure to track
                        dlg = FieldDialog(self, tag, fields)
                        if dlg.exec() == QDialog.Accepted:
                            chosen = dlg.selected()
                            if chosen:
                                for field in chosen:
                                    entry = f"{tag}.{field}"
                                    if not self._in_selected(entry, machine):
                                        item = QListWidgetItem(
                                            f"{entry} ({machine})"
                                        )
                                        item.setData(
                                            QtCore.Qt.UserRole,
                                            (machine, entry),
                                        )
                                        self.selected_list.addItem(item)
                                        self.cfg.setdefault(
                                            "machine_tags", {}
                                        ).setdefault(machine, []).append(entry)
                                continue
                    if not self._in_selected(tag, machine):
                        # add entire tag if no specific fields selected
                        item = QListWidgetItem(f"{tag} ({machine})")
                        item.setData(QtCore.Qt.UserRole, (machine, tag))
                        self.selected_list.addItem(item)
                        self.cfg.setdefault(
                            "machine_tags", {}
                        ).setdefault(machine, []).append(tag)
            self.save_to_cfg()
        except Exception as e:
            QMessageBox.critical(self, "Read error", str(e))

    def remove_selected(self) -> None:
        # delete entries from the selected list and config
        indices = self.selected_list.selectedIndexes()
        for idx in reversed(indices):
            item = self.selected_list.takeItem(idx.row())
            data = item.data(QtCore.Qt.UserRole)
            if not data:
                continue
            machine, entry = data
            if entry in self.cfg.get("machine_tags", {}).get(machine, []):
                self.cfg["machine_tags"][machine].remove(entry)
        self.save_to_cfg()

    def _in_selected(self, tag: str, machine: str) -> bool:
        for i in range(self.selected_list.count()):
            item = self.selected_list.item(i)
            data = item.data(QtCore.Qt.UserRole)
            if data and data[0] == machine and data[1] == tag:
                return True
        return False

    def _update_available_list(self) -> None:
        """Populate the available tag list with all tags."""
        self.available_list.clear()
        for name in TAG_ORDER:
            self.available_list.addItem(name)

    def toggle_machine_section(self, checked: bool) -> None:
        """Show or hide the add-machine controls."""
        self.machine_section.setVisible(checked)
        arrow = "\u25BC" if checked else "\u25BA"
        self.machine_toggle.setText(f"{arrow} Add Machine")

    def load_machine_tags(self) -> None:
        self.selected_list.clear()
        machine = self.machine_combo.currentText()
        for tag in self.cfg.get("machine_tags", {}).get(machine, []):
            item = QListWidgetItem(f"{tag} ({machine})")
            item.setData(QtCore.Qt.UserRole, (machine, tag))
            self.selected_list.addItem(item)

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
        """yield (tag, value) pairs for nested structures."""
        # dictionaries represent structures; recurse into each field
        if isinstance(value, dict):
            for field, val in value.items():
                yield from self._flatten(f"{base}.{field}", val)
        elif isinstance(value, (list, tuple)):
            # lists and tuples represent arrays
            for idx, val in enumerate(value):
                yield from self._flatten(f"{base}[{idx}]", val)
        else:
            # primitive value
            yield base, value

    def _handle_idle(self, plc: LogixDriver, cur) -> None:
        """Implement the idle checker workflow for IDLE_ROOT_TAG."""
        # Step 1 - wait for Python_Signal.1 to request operator lookup
        if self._idle_phase == 0:
            if 1 not in self._idle_logged:
                self.idle_log_msg(f"Listening for {idle_tag('Python_Signal.1')}")
                self._idle_logged.add(1)
            try:
                res = plc.read(idle_tag("Python_Signal.1"))
            except Exception as e:  # pragma: no cover - network
                self.log_msg(f"Failed reading {idle_tag('Python_Signal.1')}: {e}")
                return
            if res and res.value:
                self._idle_phase = 1

        # Step 2 - wait for Python_Signal.2 then fetch operator info
        elif self._idle_phase == 1:
            if 2 not in self._idle_logged:
                self.idle_log_msg(f"Waiting for {idle_tag('Python_Signal.2')}")
                self._idle_logged.add(2)
            try:
                res2 = plc.read(idle_tag("Python_Signal.2"))
            except Exception as e:  # pragma: no cover - network
                self.log_msg(f"Failed reading {idle_tag('Python_Signal.2')}: {e}")
                return
            if res2 and res2.value:
                try:
                    uid_res = plc.read(idle_tag("Responder_UID"))
                    self._idle_uid = int(uid_res.value) if uid_res and uid_res.value else 0
                    row = cur.execute(
                        "SELECT First, Last, [Employee Type] FROM dbo.Employee_List WHERE UID = ?",
                        self._idle_uid,
                    ).fetchone()
                    if row:
                        self._idle_first, self._idle_last, self._idle_type = row
                    else:
                        self._idle_first = self._idle_last = None
                        self._idle_type = None
                        self.log_msg(
                            f"Employee UID {self._idle_uid} not found in SQL table"
                        )
                        self.idle_log_msg(
                            f"Employee UID {self._idle_uid} not found in SQL table"
                        )
                    plc.write(
                        (idle_tag("Employee_First"), self._idle_first or ""),
                        (idle_tag("Employee_Last"), self._idle_last or ""),
                        (idle_tag("Employee_Type"), int(self._idle_type or 0)),
                    )
                    self.idle_log_msg(
                        f"Sent employee data for UID {self._idle_uid}"
                    )
                except Exception as e:  # pragma: no cover - network
                    self.log_msg(f"Failed processing employee info: {e}")
                    self.idle_log_msg(f"Failed processing employee info: {e}")
                    self._idle_phase = 0
                    self._idle_logged.clear()
                    return
                self._idle_phase = 2

        # Step 3 - wait for acknowledgement from the PLC
        elif self._idle_phase == 2:
            if 6 not in self._idle_logged:
                self.idle_log_msg(f"Waiting for {idle_tag('Python_Signal.6')}")
                self._idle_logged.add(6)
            try:
                res6 = plc.read(idle_tag("Python_Signal.6"))
            except Exception as e:  # pragma: no cover - network
                self.log_msg(f"Failed reading {idle_tag('Python_Signal.6')}: {e}")
                return
            if res6 and res6.value:
                self.idle_log_msg("PLC acknowledged employee data")
                self._idle_phase = 3

        # Step 4 - capture down reason or string when signaled
        elif self._idle_phase == 3:
            if 3 not in self._idle_logged:
                self.idle_log_msg(
                    f"Waiting for down reason/string on {idle_tag('Python_Signal.3')}/{idle_tag('Python_Signal.4')}"
                )
                self._idle_logged.add(3)
            try:
                res3 = plc.read(idle_tag("Python_Signal.3"))
                res4 = plc.read(idle_tag("Python_Signal.4"))
            except Exception as e:  # pragma: no cover - network
                self.log_msg(f"Failed reading down signals: {e}")
                return
            if res3 and res3.value:
                try:
                    r = plc.read(idle_tag("Down_Reason"))
                    self._idle_reason = str(r.value) if r and r.value is not None else ""
                    self.idle_log_msg(f"Captured Down_Reason {self._idle_reason}")
                except Exception as e:  # pragma: no cover - network
                    self.log_msg(f"Failed reading {idle_tag('Down_Reason')}: {e}")
                    self.idle_log_msg(f"Failed reading {idle_tag('Down_Reason')}: {e}")
                self._idle_phase = 4
            elif res4 and res4.value:
                try:
                    r = plc.read(idle_tag("Down_String"))
                    self._idle_reason = str(r.value) if r and r.value is not None else ""
                    self.idle_log_msg(f"Captured Down_String {self._idle_reason}")
                except Exception as e:  # pragma: no cover - network
                    self.log_msg(f"Failed reading {idle_tag('Down_String')}: {e}")
                    self.idle_log_msg(f"Failed reading {idle_tag('Down_String')}: {e}")
                self._idle_phase = 4

        # Step 5 - wait for log trigger and write to SQL
        elif self._idle_phase == 4:
            if 9 not in self._idle_logged:
                self.idle_log_msg(f"Waiting for {idle_tag('Python_Signal.9')}")
                self._idle_logged.add(9)
            try:
                res9 = plc.read(idle_tag("Python_Signal.9"))
            except Exception as e:  # pragma: no cover - network
                self.log_msg(f"Failed reading {idle_tag('Python_Signal.9')}: {e}")
                return
            if res9 and res9.value:
                try:
                    timer = plc.read(idle_tag("Down_Timer"))
                    if timer and timer.value is not None:
                        tval = timer.value
                        if isinstance(tval, dict):
                            # Timer structures may return a dict of fields; prefer ACC
                            tval = tval.get("ACC", next(iter(tval.values()), 0))
                        downtime = int(tval)
                    else:
                        downtime = 0
                    cur.execute(
                        (
                            "INSERT INTO dbo.Operation_Idle_Log (BadgeID, IdleReason, First, Last, Downtime, Timestamp, TagName) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?)"
                        ),
                        self._idle_uid,
                        self._idle_reason,
                        self._idle_first,
                        self._idle_last,
                        downtime,
                        datetime.now(),
                        IDLE_ROOT_TAG,
                    )
                    cur.connection.commit()
                    self.idle_log_msg(
                        f"Logged idle UID={self._idle_uid} reason={self._idle_reason} downtime={downtime}"
                    )
                    plc.write((idle_tag("Python_Signal.5"), 1))
                    self.idle_log_msg(f"Raised {idle_tag('Python_Signal.5')}")
                except Exception as e:  # pragma: no cover - network
                    self.log_msg(f"Failed writing idle log: {e}")
                    self.idle_log_msg(f"Failed writing idle log: {e}")
                self._idle_phase = 0
                self._idle_logged.clear()
                self._idle_uid = 0
                self._idle_first = ""
                self._idle_last = ""
                self._idle_reason = ""
                self._idle_type = 0

    def start(self):
        # spawn the worker thread that polls the plc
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
        # signal the worker thread to stop and update buttons
        self.running = False
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.log_msg("Stopped")

    def reset_idle_logger(self) -> None:
        """Reset the idle logging state and listen for Python_Signal.1 again."""
        self._idle_phase = 0
        self._idle_logged.clear()
        self._idle_uid = 0
        self._idle_first = ""
        self._idle_last = ""
        self._idle_reason = ""
        self._idle_type = 0
        self.idle_log_msg(
            f"Reset idle logger; listening for {idle_tag('Python_Signal.1')}"
        )

    def loop(self):
        # worker thread body: read data and push to sql
        while self.running:
            if not factory_open():
                if time.time() - self.last_closed_log >= 60:
                    self.log_msg("Factory Closed - Production Halted")
                    self.last_closed_log = time.time()
                time.sleep(1)
                continue

            self.last_closed_log = 0.0
            # read each configured tag and push the value to sql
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
                                    # log each successful insert
                                    self.log_msg(
                                        f"Wrote {machine}:{tname} = {val}"
                                    )
                    self._handle_idle(plc, cur)
                    conn.commit()
                self.log_msg("Read and stored tags")
            except Exception as e:
                self.log_msg(f"Error: {e}")
            time.sleep(1)

    def closeEvent(self, event: QtCore.QEvent) -> None:  # pragma: no cover
        # stop the worker thread and save state when window closes
        self.running = False
        if self.thread is not None:
            self.thread.join(timeout=1)
        self.save_to_cfg()
        super().closeEvent(event)


if __name__ == "__main__":
    # entry point when launched directly
    # relaunch using pythonw on windows to avoid a console window
    if os.name == "nt" and not sys.executable.lower().endswith("pythonw.exe"):
        pythonw = sys.executable.replace("python.exe", "pythonw.exe")
        if os.path.exists(pythonw):
            subprocess.Popen([pythonw, os.path.abspath(__file__)])
            sys.exit()

    # start the qt event loop
    qt_app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    qt_app.exec()
