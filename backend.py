import json
import os
import sys
import time
from datetime import datetime
from typing import List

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

def list_tags(ip: str):
    try:
        with LogixDriver(ip) as plc:
            tags = plc.get_tag_list('*')
        names = [t['tag_name'] for t in tags]
        print(json.dumps(names))
    except Exception as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)


def run_loop():
    cfg = load_config()
    ip = cfg.get("plc_ip")
    tags: List[str] = cfg.get("tags", [])
    if not ip or not tags:
        print("No PLC configured")
        return
    print(f"Starting backend with PLC {ip} and {len(tags)} tags")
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
                                print(f"Wrote {tag}.{field} = {val}")
                        else:
                            cur.execute(
                                "INSERT INTO PLCData (Timestamp, TagName, Value) VALUES (?, ?, ?)",
                                ts,
                                tag,
                                str(res.value),
                            )
                            print(f"Wrote {tag} = {res.value}")
                conn.commit()
                print("Cycle complete")
        except Exception as e:
            print(f"Error: {e}")
        time.sleep(1)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "list-tags" and len(sys.argv) > 2:
        list_tags(sys.argv[2])
    else:
        run_loop()


if __name__ == "__main__":
    main()
