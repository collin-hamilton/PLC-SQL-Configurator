import argparse
import json
import os
import time
from datetime import datetime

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


def list_tags(ip):
    with LogixDriver(ip) as plc:
        tags = plc.get_tag_list("*")
    print(json.dumps([t["tag_name"] for t in tags]))


def run_loop(ip, tags):
    while True:
        try:
            with LogixDriver(ip) as plc, pyodbc.connect(CONNECTION_STRING) as conn:
                cur = conn.cursor()
                for tag in tags:
                    try:
                        res = plc.read(tag)
                    except Exception as e:
                        print(f"Failed reading {tag}: {e}")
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
                                print(f"Logged {tag}.{field}={val}")
                        else:
                            cur.execute(
                                "INSERT INTO PLCData (Timestamp, TagName, Value) VALUES (?, ?, ?)",
                                ts,
                                tag,
                                str(res.value),
                            )
                            print(f"Logged {tag}={res.value}")
                conn.commit()
        except Exception as e:
            print(f"Error: {e}")
        time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description="PLC backend")
    parser.add_argument("command", choices=["list-tags", "run"], help="Command to execute")
    parser.add_argument("--ip", help="PLC IP address")
    args = parser.parse_args()

    if args.command == "list-tags":
        if not args.ip:
            parser.error("--ip required for list-tags")
        list_tags(args.ip)
    elif args.command == "run":
        cfg = load_config()
        ip = cfg.get("plc_ip")
        tags = cfg.get("tags", [])
        if not ip or not tags:
            print("No configuration found. Please configure first.")
            return
        run_loop(ip, tags)


if __name__ == "__main__":
    main()
