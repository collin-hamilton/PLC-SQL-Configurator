# PLC-SQL Configurator Utility

Run `runner.py` to start the application. All configuration and runtime controls
are available in a single PySide6 window.

Arrays and nested structures returned from the PLC are automatically expanded
when stored to SQL. Each element or field is recorded using bracket or dot
notation. For example `TagName[0]` for the first array element or
`TagName.Field` for a structure member.
