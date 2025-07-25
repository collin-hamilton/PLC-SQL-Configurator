# MES-Dashboard

This version replaces the previous Python GUI with a Windows Forms application.

* `backend.py` implements the PLC and database logic in Python.
* `CSharpGui` contains a simple C# Windows Forms interface used to configure the
  PLC connection and control the background process.

Build the C# project with the .NET SDK (`dotnet build`) and run the generated
executable. The GUI will call `backend.py` for PLC operations.
