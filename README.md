# MES Dashboard

This project logs PLC data from a Rockwell PLC to a SQL Server database and provides a simple GUI for configuration and control.

## Running

Launch the dashboard with Python:

```bash
python mes_dashboard.py
```

The GUI starts with Run/Stop controls. Use *Reconfigure* to update the PLC IP or tags. Settings are saved in `config.json`.
