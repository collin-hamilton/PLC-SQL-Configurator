from pycomm3 import LogixDriver
import pyodbc
import datetime
import time

#PLC config
PLC_IP = '10.1.5.252/0' 
TAGS = ['KCB_Run_Min.ACC', 'Pressed_489.ACC', #cell 1 automation
		'KEB_Presses.ACC', 'KEB_Complete.ACC', 'KEB_Run_Min.ACC', 'KEB_UR5_Running', 'KEB_UR10_Running', 'KEB_UR10_Waiting', 'KEB_Running', #cell 3 automation
		'Assembled_499.ACC', 'Pressed_499.ACC','Completed_499_1.ACC', 'Robots499_Running', 'CCB_Estop_Min.ACC', 'CCB_Estop_Count.ACC', 'BSM_Run_Min.ACC' #cell 4 automation
		]
DELAY_SECONDS = 1

#SQL config using windows auth
conn = pyodbc.connect(
'DRIVER={ODBC Driver 18 for SQL Server};'
'SERVER=USMMFVDI00005\\MES_SERVER_2025;' 
'DATABASE=MES_Master;'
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
							INSERT INTO PLCData (Timestamp, TagName, Value)
							VALUES (?, ?, ?)
						""", timestamp, tag, value)
	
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
