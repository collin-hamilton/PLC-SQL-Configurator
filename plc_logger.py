from pycomm3 import LogixDriver
import pyodbc
import datetime
import time

#PLC config
PLC_IP = '160.100.100.100/0' 
TAGS = ['Pressed_499.ACC','BSM_Run_Min.ACC','Pressed_489.ACC','KCB_Run_Min.ACC','KEB_Presses.ACC','KEB_Run_Min.ACC']
MACHINE_ID = 1
DELAY_SECONDS = 1

#SQL config using windows auth
conn = pyodbc.connect(
'DRIVER={ODBC Driver 18 for SQL Server};'
'SERVER=USMMFVDI00005\\MES_SERVER_2025;' 
'DATABASE=PLCDataDB;'
'Trusted_Connection=yes;'
'Encrypt=no;'
)
cursor = conn.cursor()

print("Data logging enabled..... Press Ctrl+C to stop.")

try:
	while True:
		try:
			with LogixDriver(PLC_IP) as plc:
				for tag in TAGS:
					result = plc.read(tag)
					if result is not None and result.value is not None:
						value = str(result.value)
						timestamp = datetime.datetime.now()
						
						cursor.execute("""
							INSERT INTO Tag_Values (Timestamp, TagName, Value, MachineID)
							VALUES (?, ?, ?, ?)
						""", timestamp, tag, value, MACHINE_ID)
	
						print(f"{timestamp} | {tag}: {value}")
					else:
						print(f"Failed to read tag: {tag}")
	
			conn.commit()
			time.sleep(DELAY_SECONDS)
		except Exception as e:
			print(f"[ERROR] PLC Connection Lost: {e}")
			print("Retrying in 1 second...")
			time.sleep(1)
		
except KeyboardInterrupt:
	print("\nLogging stopped successfully.")

finally:
	conn.close()