"""Simple tag browser and editor for Beckhoff PLCs using pyads.

Allows the user to connect to a Beckhoff PLC, browse available symbols and view
or modify their values. The interface is intentionally minimal and mirrors the
style of the other scripts in this repository."""

from __future__ import annotations

import ast
import os
import socket
import sys
from pathlib import Path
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

if sys.platform.startswith("win"):
    deps = Path(__file__).resolve().parent / "dependencies"
    if deps.exists():
        os.add_dll_directory(str(deps))
        # Point the expected TwinCAT directory to our bundled dependencies so
        # ``TcAdsDll.dll`` can initialise its router without a full install.
        os.environ.setdefault("TWINCAT3DIR", str(deps))

import pyads


class TagEditor(QWidget):
    """window used to browse tags on a plc and edit their values."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Beckhoff Tag Browser")

        # ip entry and browse button
        self.ip_edit = QLineEdit()
        self.browse_btn = QPushButton("Browse")
        self.browse_btn.clicked.connect(self.browse_tags)
        ip_row = QHBoxLayout()
        ip_row.addWidget(QLabel("PLC IP or AMS Net ID:"))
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
    def _connect(self) -> pyads.Connection:
        addr = self.ip_edit.text().strip()
        if not addr:
            raise RuntimeError("please enter plc ip or net id")
        parts = addr.split(".")
        if len(parts) == 4:
            ip = addr
            net_id = addr + ".1.1"
        elif len(parts) == 6:
            ip = ".".join(parts[:4])
            net_id = addr
        else:
            raise RuntimeError("enter valid ip or net id")
        # Attempt to ensure a route to the PLC exists. ``add_route_to_plc``
        # requires credentials for the PLC; if they are unavailable or the
        # route already exists we ignore the resulting errors. If the ADS router
        # cannot be started at all we raise a clear message for the user.
        try:
            pyads.open_port()
            try:
                if not sys.platform.startswith("win"):
                    local = pyads.get_local_address()
                    pyads.add_route_to_plc(
                        str(local.netid) if local else "",
                        socket.gethostname(),
                        ip,
                        os.getenv("PYADS_USERNAME", ""),
                        os.getenv("PYADS_PASSWORD", ""),
                    )
            except (pyads.ADSError, OSError, TypeError, RuntimeError):
                pass
        except pyads.ADSError as err:
            raise RuntimeError("failed to open port on local ADS router") from err
        finally:
            try:
                pyads.close_port()
            except pyads.ADSError:
                pass

        # Beckhoff PLCs typically expose the first runtime via ADS port 851.
        # Pass the calculated AMS Net ID, default ADS port, and IP address
        # separately; otherwise the string IP would be interpreted as the
        # integer port and raise ``TypeError: 'str' object cannot be
        # interpreted as an integer``.
        return pyads.Connection(net_id, pyads.PORT_TC3PLC1, ip)

    def browse_tags(self) -> None:
        try:
            with self._connect() as plc:
                symbols = plc.get_symbols()
            self.tag_list.clear()
            for sym in symbols:
                self.tag_list.addItem(sym.name)
        except Exception as e:
            QMessageBox.critical(self, "browse error", str(e))

    def read_value(self) -> None:
        items = self.tag_list.selectedItems()
        if not items:
            return
        tag = items[0].text()
        try:
            with self._connect() as plc:
                sym = plc.get_symbol(tag)
                value = sym.read()
            self.value_edit.setText(str(value))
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
                sym = plc.get_symbol(tag)
                sym.write(val)
            self.read_value()
        except Exception as e:
            QMessageBox.critical(self, "write error", str(e))


if __name__ == "__main__":
    app = QApplication([])
    editor = TagEditor()
    editor.show()
    app.exec()
