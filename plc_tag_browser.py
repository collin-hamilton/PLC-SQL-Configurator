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
    for idx in reversed(indices):
        tag = available_listbox.get(idx)
        available_listbox.delete(idx)
        if tag not in selected_listbox.get(0, tk.END):
            selected_listbox.insert(tk.END, tag)


def remove_selected():
    indices = selected_listbox.curselection()
    for idx in reversed(indices):
        tag = selected_listbox.get(idx)
        selected_listbox.delete(idx)
        if tag not in available_listbox.get(0, tk.END):
            available_listbox.insert(tk.END, tag)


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



import_btn = ttk.Button(root, text="Import Selected Tags", command=import_selected)
import_btn.pack(pady=(0, 10))

root.mainloop()
