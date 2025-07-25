import json
import os
import threading
import time
from datetime import datetime

from flask import Flask, redirect, render_template_string, request, url_for
from pycomm3 import LogixDriver
import pyodbc
import subprocess

CONFIG_FILE = "config.json"
CONNECTION_STRING = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=USMMFVDI00005\\MES_SERVER_2025;"
    "DATABASE=MES_Master;"
    "Trusted_Connection=yes;"
    "Encrypt=no;"
)

app = Flask(__name__)

running = False
thread = None
log_lines = []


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


def log_msg(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    entry = f"{timestamp} - {msg}"
    log_lines.append(entry)
    if len(log_lines) > 500:
        del log_lines[:-500]


def loop():
    global running
    cfg = load_config()
    while running:
        ip = cfg.get("plc_ip")
        tags = cfg.get("tags", [])
        try:
            with LogixDriver(ip) as plc, pyodbc.connect(CONNECTION_STRING) as conn:
                cur = conn.cursor()
                for tag in tags:
                    try:
                        res = plc.read(tag)
                    except Exception as e:
                        log_msg(f"Failed reading {tag}: {e}")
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
                                log_msg(f"Wrote {tag}.{field} = {val}")
                        else:
                            cur.execute(
                                "INSERT INTO PLCData (Timestamp, TagName, Value) VALUES (?, ?, ?)",
                                ts,
                                tag,
                                str(res.value),
                            )
                            log_msg(f"Wrote {tag} = {res.value}")
                conn.commit()
            log_msg("Read and stored tags")
        except Exception as e:
            log_msg(f"Error: {e}")
        time.sleep(1)
        cfg = load_config()  # reload config each loop in case of changes


@app.route("/")
def index():
    cfg = load_config()
    ip = cfg.get("plc_ip", "")
    status = "Connected" if ping(ip) else "Disconnected"
    log_text = "\n".join(log_lines)
    return render_template_string(
        """<h1>PLC Runner</h1>
        <p>PLC IP: {{ip}} - Status: {{status}}</p>
        <p>Running: {{running}}</p>
        <a href='{{url_for('start')}}'>Start</a> | <a href='{{url_for('stop')}}'>Stop</a> | <a href='{{url_for('configure')}}'>Configure</a>
        <pre>{{log}}</pre>
        """,
        ip=ip,
        status=status,
        running=running,
        log=log_text,
    )


@app.route("/configure", methods=["GET", "POST"])
def configure():
    cfg = load_config()
    if request.method == "POST":
        ip = request.form.get("plc_ip", "").strip()
        tags_text = request.form.get("tags", "")
        tags = [t.strip() for t in tags_text.splitlines() if t.strip()]
        cfg = {"plc_ip": ip, "tags": tags}
        save_config(cfg)
        return redirect(url_for("index"))
    tags_text = "\n".join(cfg.get("tags", []))
    return render_template_string(
        """<h1>Configure PLC</h1>
        <form method='post'>
            PLC IP: <input name='plc_ip' value='{{ip}}'><br>
            Tags:<br>
            <textarea name='tags' rows='10' cols='40'>{{tags}}</textarea><br>
            <input type='submit' value='Save'>
        </form>
        <a href='{{url_for('index')}}'>Back</a>
        """,
        ip=cfg.get("plc_ip", ""),
        tags=tags_text,
    )


@app.route("/start")
def start():
    global running, thread
    if not running:
        running = True
        thread = threading.Thread(target=loop, daemon=True)
        thread.start()
        log_msg("Started")
    return redirect(url_for("index"))


@app.route("/stop")
def stop():
    global running
    running = False
    log_msg("Stopped")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run()
