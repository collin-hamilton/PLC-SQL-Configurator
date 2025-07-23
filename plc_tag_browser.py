import tkinter as tk
from tkinter import messagebox, ttk
from pycomm3 import LogixDriver
import pyodbc
import datetime
import json
import os

# store tag definitions from the PLC after browsing
TAG_DEFS = {}
# remember original ordering so we can restore position when tags are removed
TAG_ORDER = {}

CONFIG_FILE = "config.json"


def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                cfg = json.load(f)
            ip = cfg.get("plc_ip", "")
            ip_entry.insert(0, ip)
            for tag in cfg.get("tags", []):
                selected_listbox.insert(tk.END, tag)
        except Exception:
            pass


def save_config():
    cfg = {
        "plc_ip": ip_entry.get().strip(),
        "tags": list(selected_listbox.get(0, tk.END)),
    }
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f)
    except Exception:
        pass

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

    global TAG_DEFS, TAG_ORDER

    try:
        with LogixDriver(plc_ip) as plc:
            tags = plc.get_tag_list('*')

        TAG_DEFS = {t['tag_name']: t for t in tags}
        tag_names = list(TAG_DEFS.keys())
        TAG_ORDER = {name: i for i, name in enumerate(tag_names)}

        available_listbox.delete(0, tk.END)
        selected_listbox.delete(0, tk.END)

        for name in tag_names:
            available_listbox.insert(tk.END, name)

        messagebox.showinfo("Success", f"Fetched {len(tag_names)} tags")
    except Exception as e:
        messagebox.showerror("Connection error", str(e))
    finally:
        browse_btn.config(state="normal")


def import_selected():
    tags = selected_listbox.get(0, tk.END)
    if not tags:
        messagebox.showwarning("No selection", "Select at least one tag")
        return

    plc_ip = ip_entry.get().strip()

    try:
        with LogixDriver(plc_ip) as plc, pyodbc.connect(CONNECTION_STRING) as conn:
            cur = conn.cursor()

            for tag in tags:
                res = plc.read(tag)
                if res is not None and res.value is not None:
                    timestamp = datetime.datetime.now()

                    # Handle structured values like timers by logging each field
                    if isinstance(res.value, dict):
                        for field, val in res.value.items():
                            cur.execute(
                                """
                                INSERT INTO PLCData (Timestamp, TagName, Value)
                                VALUES (?, ?, ?)
                                """,
                                timestamp,
                                f"{tag}.{field}",
                                str(val),
                            )
                    else:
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
root.protocol("WM_DELETE_WINDOW", lambda: (save_config(), root.destroy()))

ip_frame = ttk.Frame(root)
ip_frame.pack(padx=10, pady=5, fill="x")

ip_label = ttk.Label(ip_frame, text="PLC IP:")
ip_label.pack(side="left")

ip_entry = ttk.Entry(ip_frame)
ip_entry.pack(side="left", fill="x", expand=True, padx=5)

browse_btn = ttk.Button(ip_frame, text="Connect & Browse", command=connect_and_browse)
browse_btn.pack(side="left")

list_frame = ttk.Frame(root)
list_frame.pack(padx=10, pady=5, fill="both", expand=True)

# Available tags
left_frame = ttk.Frame(list_frame)
left_frame.pack(side="left", fill="both", expand=True)

ttk.Label(left_frame, text="Available Tags").pack()

avail_scroll = ttk.Scrollbar(left_frame, orient="vertical")
avail_scroll.pack(side="right", fill="y")

available_listbox = tk.Listbox(left_frame, selectmode="extended", yscrollcommand=avail_scroll.set)
available_listbox.pack(side="left", fill="both", expand=True)
avail_scroll.config(command=available_listbox.yview)

# Buttons to move items
mid_frame = ttk.Frame(list_frame)
mid_frame.pack(side="left", padx=5)


def add_selected():
    indices = available_listbox.curselection()
    if not indices:
        return

    plc_ip = ip_entry.get().strip()

    try:
        with LogixDriver(plc_ip) as plc:
            for idx in reversed(indices):
                tag = available_listbox.get(idx)
                available_listbox.delete(idx)

                # check if tag is a structured value to allow field selection
                fields = None
                try:
                    res = plc.read(tag)
                    if res is not None and isinstance(res.value, dict):
                        fields = list(res.value.keys())
                except Exception:
                    # ignore read errors and just add whole tag
                    fields = None

                if fields:
                    chosen = _select_fields_dialog(tag, fields)
                    if chosen:
                        for field in chosen:
                            entry = f"{tag}.{field}"
                            if entry not in selected_listbox.get(0, tk.END):
                                selected_listbox.insert(tk.END, entry)
                        continue

                if tag not in selected_listbox.get(0, tk.END):
                    selected_listbox.insert(tk.END, tag)
    except Exception as e:
        messagebox.showerror("Read error", str(e))


def _select_fields_dialog(tag, fields):
    """Prompt the user to choose fields from a structured tag."""
    win = tk.Toplevel(root)
    win.title(f"Select fields for {tag}")

    ttk.Label(win, text=f"Select fields to import from {tag}:").pack(anchor="w", padx=10, pady=(10, 0))

    vars_ = {}
    for field in fields:
        var = tk.BooleanVar(value=False)
        ttk.Checkbutton(win, text=field, variable=var).pack(anchor="w", padx=10)
        vars_[field] = var

    ttk.Label(win, text="Leave all unchecked to import the entire tag").pack(anchor="w", padx=10, pady=(5, 0))

    result = []

    def _ok():
        for f, v in vars_.items():
            if v.get():
                result.append(f)
        win.destroy()

    ttk.Button(win, text="OK", command=_ok).pack(pady=10)

    win.grab_set()
    root.wait_window(win)
    return result


def _reinsert_available(tag):
    """Insert tag back into available_listbox at its original position."""
    try:
        target_idx = TAG_ORDER[tag]
    except KeyError:
        available_listbox.insert(tk.END, tag)
        return

    items = available_listbox.get(0, tk.END)
    insert_pos = len(items)
    for i, it in enumerate(items):
        if TAG_ORDER.get(it, float('inf')) > target_idx:
            insert_pos = i
            break
    available_listbox.insert(insert_pos, tag)


def remove_selected():
    indices = selected_listbox.curselection()
    for idx in reversed(indices):
        entry = selected_listbox.get(idx)
        selected_listbox.delete(idx)

        base = entry.split(".")[0]
        remaining = selected_listbox.get(0, tk.END)
        still_selected = any(
            item == base or item.startswith(f"{base}.") for item in remaining
        )
        if not still_selected and base not in available_listbox.get(0, tk.END):
            _reinsert_available(base)


add_btn = ttk.Button(mid_frame, text="->", command=add_selected)
add_btn.pack(pady=2)

remove_btn = ttk.Button(mid_frame, text="<-", command=remove_selected)
remove_btn.pack(pady=2)

# Selected tags
right_frame = ttk.Frame(list_frame)
right_frame.pack(side="left", fill="both", expand=True)

ttk.Label(right_frame, text="Selected Tags").pack()

sel_scroll = ttk.Scrollbar(right_frame, orient="vertical")
sel_scroll.pack(side="right", fill="y")

selected_listbox = tk.Listbox(right_frame, selectmode="extended", yscrollcommand=sel_scroll.set)
selected_listbox.pack(side="left", fill="both", expand=True)
sel_scroll.config(command=selected_listbox.yview)

save_btn = ttk.Button(root, text="Save Config", command=save_config)
save_btn.pack(pady=(0, 5))



import_btn = ttk.Button(root, text="Import Selected Tags", command=import_selected)
import_btn.pack(pady=(0, 10))

load_config()

root.mainloop()
