import tkinter as tk
from tkinter import ttk, messagebox
import json
import os
import threading
import time
import datetime
import subprocess
from collections import deque

from pycomm3 import LogixDriver
import pyodbc

CONFIG_FILE = 'config.json'
LOG_LIMIT = 500
CONNECTION_STRING = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=USMMFVDI00005\\MES_SERVER_2025;"
    "DATABASE=MES_Master;"
    "Trusted_Connection=yes;"
    "Encrypt=no;"
)


def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    return {}


def save_config(cfg):
    with open(CONFIG_FILE, 'w') as f:
        json.dump(cfg, f)


def ping(ip):
    try:
        result = subprocess.run(
            ['ping', '-c', '1', '-W', '1', ip],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return result.returncode == 0
    except Exception:
        return False


class LoggerThread(threading.Thread):
    def __init__(self, ip, tags, log_callback, stop_event):
        super().__init__(daemon=True)
        self.ip = ip
        self.tags = tags
        self.log_callback = log_callback
        self.stop_event = stop_event

    def run(self):
        try:
            conn = pyodbc.connect(CONNECTION_STRING)
            cursor = conn.cursor()
        except Exception as e:
            self.log_callback(f"[ERROR] SQL connection failed: {e}")
            return

        self.log_callback("Logger started")
        while not self.stop_event.is_set():
            try:
                with LogixDriver(self.ip) as plc:
                    for tag in self.tags:
                        res = plc.read(tag)
                        if res is not None and res.value is not None:
                            ts = datetime.datetime.now()
                            val = res.value
                            if isinstance(val, dict):
                                for field, value in val.items():
                                    cursor.execute(
                                        "INSERT INTO PLCData (Timestamp, TagName, Value) VALUES (?, ?, ?)",
                                        ts,
                                        f"{tag}.{field}",
                                        str(value),
                                    )
                            else:
                                cursor.execute(
                                    "INSERT INTO PLCData (Timestamp, TagName, Value) VALUES (?, ?, ?)",
                                    ts,
                                    tag,
                                    str(val),
                                )
                            self.log_callback(f"{ts} | {tag}: {val}")
                    conn.commit()
            except Exception as e:
                self.log_callback(f"[ERROR] PLC read failed: {e}")
            time.sleep(1)

        conn.close()
        self.log_callback("Logger stopped")


class ConfigWizard:
    def __init__(self, master, ip='', selected=None):
        self.master = master
        self.result = None
        self.top = tk.Toplevel(master)
        self.top.title("PLC Configuration")

        self.ip_entry = ttk.Entry(self.top)
        self.ip_entry.insert(0, ip)

        ip_frame = ttk.Frame(self.top)
        ip_frame.pack(padx=10, pady=5, fill='x')
        ttk.Label(ip_frame, text='PLC IP:').pack(side='left')
        self.ip_entry.pack(in_=ip_frame, side='left', fill='x', expand=True, padx=5)
        self.browse_btn = ttk.Button(ip_frame, text='Connect & Browse', command=self.connect_and_browse)
        self.browse_btn.pack(side='left')

        list_frame = ttk.Frame(self.top)
        list_frame.pack(padx=10, pady=5, fill='both', expand=True)
        left = ttk.Frame(list_frame)
        left.pack(side='left', fill='both', expand=True)
        ttk.Label(left, text='Available Tags').pack()
        self.avail_scroll = ttk.Scrollbar(left, orient='vertical')
        self.avail_scroll.pack(side='right', fill='y')
        self.available_listbox = tk.Listbox(left, selectmode='extended', yscrollcommand=self.avail_scroll.set)
        self.available_listbox.pack(side='left', fill='both', expand=True)
        self.avail_scroll.config(command=self.available_listbox.yview)

        mid = ttk.Frame(list_frame)
        mid.pack(side='left', padx=5)
        ttk.Button(mid, text='->', command=self.add_selected).pack(pady=2)
        ttk.Button(mid, text='<-', command=self.remove_selected).pack(pady=2)

        right = ttk.Frame(list_frame)
        right.pack(side='left', fill='both', expand=True)
        ttk.Label(right, text='Selected Tags').pack()
        self.sel_scroll = ttk.Scrollbar(right, orient='vertical')
        self.sel_scroll.pack(side='right', fill='y')
        self.selected_listbox = tk.Listbox(right, selectmode='extended', yscrollcommand=self.sel_scroll.set)
        self.selected_listbox.pack(side='left', fill='both', expand=True)
        self.sel_scroll.config(command=self.selected_listbox.yview)

        btn_frame = ttk.Frame(self.top)
        btn_frame.pack(pady=5)
        ttk.Button(btn_frame, text='Save', command=self.save).pack()

        if selected:
            for tag in selected:
                self.selected_listbox.insert(tk.END, tag)

    def connect_and_browse(self):
        ip = self.ip_entry.get().strip()
        if not ip:
            messagebox.showerror('Error', 'Please enter PLC IP')
            return
        self.browse_btn.config(state='disabled')
        self.top.update()
        try:
            with LogixDriver(ip) as plc:
                tags = plc.get_tag_list('*')
            self.available_listbox.delete(0, tk.END)
            for t in tags:
                self.available_listbox.insert(tk.END, t['tag_name'])
            messagebox.showinfo('Success', f'Fetched {len(tags)} tags')
        except Exception as e:
            messagebox.showerror('Connection error', str(e))
        finally:
            self.browse_btn.config(state='normal')

    def add_selected(self):
        indices = list(self.available_listbox.curselection())
        for idx in reversed(indices):
            tag = self.available_listbox.get(idx)
            self.available_listbox.delete(idx)
            if tag not in self.selected_listbox.get(0, tk.END):
                self.selected_listbox.insert(tk.END, tag)

    def remove_selected(self):
        for idx in reversed(self.selected_listbox.curselection()):
            tag = self.selected_listbox.get(idx)
            self.selected_listbox.delete(idx)
            if tag not in self.available_listbox.get(0, tk.END):
                self.available_listbox.insert(tk.END, tag)

    def save(self):
        ip = self.ip_entry.get().strip()
        tags = self.selected_listbox.get(0, tk.END)
        if not ip or not tags:
            messagebox.showerror('Error', 'IP and at least one tag required')
            return
        self.result = (ip, list(tags))
        self.top.destroy()

    def show(self):
        self.top.grab_set()
        self.master.wait_window(self.top)
        return self.result


class RunWindow:
    def __init__(self, master):
        self.master = master
        master.title('PLC Logger')
        self.log_messages = deque(maxlen=LOG_LIMIT)
        self.thread = None
        self.stop_event = None

        self.text = tk.Text(master, state='disabled', height=20)
        self.scroll = ttk.Scrollbar(master, command=self.text.yview)
        self.text.configure(yscrollcommand=self.scroll.set)
        self.text.pack(side='left', fill='both', expand=True)
        self.scroll.pack(side='right', fill='y')

        btn_frame = ttk.Frame(master)
        btn_frame.pack(fill='x')
        self.run_btn = ttk.Button(btn_frame, text='Run', command=self.start_logging)
        self.run_btn.pack(side='left', padx=5, pady=5)
        self.stop_btn = ttk.Button(btn_frame, text='Stop', command=self.stop_logging, state='disabled')
        self.stop_btn.pack(side='left', padx=5, pady=5)
        self.reconf_btn = ttk.Button(btn_frame, text='Reconfigure', command=self.reconfigure)
        self.reconf_btn.pack(side='left', padx=5, pady=5)

        self.status_var = tk.StringVar()
        self.status = ttk.Label(master, textvariable=self.status_var, anchor='w')
        self.status.pack(fill='x')

        self.config = load_config()
        if not self.config:
            self.reconfigure()
        self.update_status()

    def append_log(self, msg):
        self.log_messages.append(msg)
        self.text.config(state='normal')
        self.text.delete('1.0', tk.END)
        for m in self.log_messages:
            self.text.insert(tk.END, m + '\n')
        self.text.config(state='disabled')
        self.text.yview_moveto(1)

    def start_logging(self):
        if not self.config.get('ip') or not self.config.get('tags'):
            messagebox.showerror('Error', 'No configuration set')
            return
        if self.thread and self.thread.is_alive():
            return
        self.stop_event = threading.Event()
        self.thread = LoggerThread(self.config['ip'], self.config['tags'], self.append_log, self.stop_event)
        self.thread.start()
        self.run_btn.config(state='disabled')
        self.stop_btn.config(state='normal')

    def stop_logging(self):
        if self.thread and self.thread.is_alive():
            self.stop_event.set()
            self.thread.join()
        self.run_btn.config(state='normal')
        self.stop_btn.config(state='disabled')

    def reconfigure(self):
        if self.thread and self.thread.is_alive():
            self.stop_logging()
        wiz = ConfigWizard(self.master, self.config.get('ip', ''), self.config.get('tags', []))
        res = wiz.show()
        if res:
            ip, tags = res
            self.config = {'ip': ip, 'tags': tags}
            save_config(self.config)
            self.update_status()

    def update_status(self):
        ip = self.config.get('ip', 'N/A')
        status = 'Disconnected'
        if ip and ping(ip):
            status = 'Connected'
        self.status_var.set(f'PLC IP: {ip} - {status}')
        self.master.after(5000, self.update_status)


def main():
    root = tk.Tk()
    app = RunWindow(root)
    root.mainloop()


if __name__ == '__main__':
    main()
