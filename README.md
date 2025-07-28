# MES-Dashboard

This project now uses a C# Windows Forms application as the user interface. The Python code is used purely as the backend service that communicates with the PLC and SQL Server.

## Backend

Run `backend.py` to start the PLC to SQL loop. The configuration is stored in
`config.json` and can be edited directly or via the configuration wizard.

## Frontend

The `CSharpFrontend` directory contains a Windows Forms application. When
started it launches `backend.py` to handle PLC communication, displays log
output and connection status, and provides a built-in configuration wizard for
selecting PLC tags. All settings are stored in `config.json`.

## Building the frontend

Install the .NET 6 SDK (or newer). From the `CSharpFrontend` directory run:

```
dotnet run
```

You can also open `MESDashboardFrontend.csproj` in Visual Studio. Do not run the
`*.cs` files with Python—they are C# source files, not scripts.

Ensure that Python 3 is available on your PATH so the frontend can launch
`backend.py` and `tag_cli.py`. Both scripts are copied to the build output
directory automatically when the project is built.
