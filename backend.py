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


def main_loop():
    cfg = load_config()
    ip = cfg.get("plc_ip")
    tags = cfg.get("tags", [])
    if not ip or not tags:
        print("Configuration missing PLC IP or tags")
        return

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
        except Exception as e:
            print(f"Error: {e}")
        time.sleep(1)


if __name__ == "__main__":
    main_loop()
