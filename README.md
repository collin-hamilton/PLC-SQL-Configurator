# MES Dashboard (Rewrite)

This is a simplified rewrite of the original MES Dashboard.

The backend remains in Python and is responsible for reading PLC tags and storing them in SQL Server. The new frontend is written in C# (WinForms) and communicates with the Python backend process.

## Backend

Run `python backend.py` to start the backend loop. It reads configuration from `config.json`:

```json
{
  "plc_ip": "10.1.2.3",
  "tags": ["Tag1", "Tag2"]
}
```

The backend also supports `python backend.py list-tags <ip>` which prints available tag names in JSON.

## Frontend

The C# frontend project is in `MESDashboard.csproj` and consists of `Program.cs` and `MainForm.cs`. Build using the .NET SDK (`dotnet build`). When running, it starts the backend process, displays logs, and allows tag configuration and browsing.

