import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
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


class RunnerApp:
    def __init__(self, master):
        self.master = master
        self.master.title("PLC Runner")
        self.master.protocol("WM_DELETE_WINDOW", self.on_close)

        self.cfg = load_config()
        self.running = False
        self.thread = None
        self.log_lines = []

        btn_frame = ttk.Frame(master)
        btn_frame.pack(padx=10, pady=5, fill="x")

        self.run_btn = ttk.Button(btn_frame, text="Run", command=self.start)
        self.run_btn.pack(side="left")

        self.stop_btn = ttk.Button(btn_frame, text="Stop", command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", padx=5)

        self.cfg_btn = ttk.Button(btn_frame, text="Reconfigure", command=self.reconfigure)
        self.cfg_btn.pack(side="left")

        self.log = scrolledtext.ScrolledText(master, height=15, state="disabled")
        self.log.pack(padx=10, pady=5, fill="both", expand=True)

        self.status = ttk.Label(master, anchor="w")
        self.status.pack(fill="x")
        self.update_status()

    def on_close(self):
        self.stop()
        self.master.destroy()

    def log_msg(self, msg):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = f"{timestamp} - {msg}"
        self.log_lines.append(entry)
        if len(self.log_lines) > 500:
            self.log_lines = self.log_lines[-500:]
        self.log.config(state="normal")
        self.log.delete(1.0, tk.END)
        self.log.insert(tk.END, "\n".join(self.log_lines) + "\n")
        self.log.config(state="disabled")
        self.log.see(tk.END)

    def update_status(self):
        ip = self.cfg.get("plc_ip", "")
        status = "Connected" if ping(ip) else "Disconnected"
        self.status.config(text=f"PLC IP: {ip}   Status: {status}")
        self.master.after(5000, self.update_status)

    def start(self):
        if self.running:
            return
        if not self.cfg.get("tags"):
            messagebox.showwarning("No tags", "Configure tags first")
            return
        self.running = True
        self.run_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()
        self.log_msg("Started")

    def stop(self):
        self.running = False
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1)
        self.run_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.log_msg("Stopped")

    def reconfigure(self):
        self.stop()

        def _run_config():
            subprocess.run([
                sys.executable,
                os.path.join(os.path.dirname(__file__), "plc_tag_browser.py"),
            ])
            self.master.after(0, _finish)

        def _finish():
            self.master.deiconify()
            self.cfg = load_config()
            self.update_status()
            self.log_msg("Configuration reloaded")

        # hide main window while configuration utility is open
        self.master.withdraw()
        threading.Thread(target=_run_config, daemon=True).start()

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
    root = tk.Tk()
    app = RunnerApp(root)
    root.mainloop()
