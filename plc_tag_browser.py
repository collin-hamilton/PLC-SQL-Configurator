import tkinter as tk
from tkinter import messagebox, ttk
from pycomm3 import LogixDriver
import pyodbc
import datetime

CONNECTION_STRING = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=USMMFVDI00005\\MES_SERVER_2025;"
    "DATABASE=MES_Master;"
    "Trusted_Connection=yes;"
    "Encrypt=no;"
)


def connect_and_browse():
    plc_ip = ip_entry.get().strip()
    if not plc_ip:
        messagebox.showerror("Error", "Please enter PLC IP")
        return
    browse_btn.config(state="disabled")
    root.update()
    try:
        with LogixDriver(plc_ip) as plc:
            tags = plc.get_tag_list('*')
        tag_names = [t['tag_name'] for t in tags]
        tag_listbox.delete(0, tk.END)
        for name in tag_names:
            tag_listbox.insert(tk.END, name)
        messagebox.showinfo("Success", f"Fetched {len(tag_names)} tags")
    except Exception as e:
        messagebox.showerror("Connection error", str(e))
    finally:
        browse_btn.config(state="normal")


def import_selected():
    selected = tag_listbox.curselection()
    if not selected:
        messagebox.showwarning("No selection", "Select at least one tag")
        return
    plc_ip = ip_entry.get().strip()
    try:
        with LogixDriver(plc_ip) as plc, pyodbc.connect(CONNECTION_STRING) as conn:
            cur = conn.cursor()
            for idx in selected:
                tag = tag_listbox.get(idx)
                res = plc.read(tag)
                if res is not None and res.value is not None:
                    timestamp = datetime.datetime.now()
                    cur.execute(
                        """
                        INSERT INTO PLCData (Timestamp, TagName, Value)
                        VALUES (?, ?, ?)
                        """,
                        timestamp,
                        tag,
                        str(res.value),
                    )
            conn.commit()
        messagebox.showinfo("Import Complete", "Selected tags imported to SQL")
    except Exception as e:
        messagebox.showerror("Import error", str(e))


root = tk.Tk()
root.title("PLC Tag Import Utility")

ip_frame = ttk.Frame(root)
ip_frame.pack(padx=10, pady=5, fill='x')

ip_label = ttk.Label(ip_frame, text="PLC IP:")
ip_label.pack(side='left')

ip_entry = ttk.Entry(ip_frame)
ip_entry.pack(side='left', fill='x', expand=True, padx=(5, 5))

browse_btn = ttk.Button(ip_frame, text="Connect & Browse", command=connect_and_browse)
browse_btn.pack(side='left')

list_frame = ttk.Frame(root)
list_frame.pack(padx=10, pady=5, fill='both', expand=True)

scrollbar = ttk.Scrollbar(list_frame, orient='vertical')
scrollbar.pack(side='right', fill='y')

tag_listbox = tk.Listbox(list_frame, selectmode='extended', yscrollcommand=scrollbar.set)
tag_listbox.pack(side='left', fill='both', expand=True)
scrollbar.config(command=tag_listbox.yview)

import_btn = ttk.Button(root, text="Import Selected Tags", command=import_selected)
import_btn.pack(pady=(0, 10))

root.mainloop()
