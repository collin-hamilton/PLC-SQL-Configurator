# MES-Dashboard

This project now uses a C# Windows Forms application as the user interface. The Python code is used purely as the backend service that communicates with the PLC and SQL Server.

## Backend

Run `backend.py` to start the PLC to SQL loop. The configuration is stored in
`config.json` and can be edited directly or via the configuration wizard.

## Frontend

The `CSharpFrontend` directory contains a simple Windows Forms project. It
launches `backend.py`, displays log output, and provides access to the Python
configuration wizard (`plc_tag_browser.py`) for selecting PLC tags. If launching
the wizard fails, the configuration file will be opened directly.
