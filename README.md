# MES-Dashboard

This project now uses a C# Windows Forms application as the user interface. The Python code is used purely as the backend service that communicates with the PLC and SQL Server.

## Backend

Run `backend.py` to start the PLC to SQL loop. The configuration is stored in `config.json` and can be edited directly or through the C# frontend.

## Frontend

The `CSharpFrontend` directory contains a simple Windows Forms project. It launches `backend.py`, displays log output, and lets you open the configuration file.
