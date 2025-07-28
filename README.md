# MES-Dashboard

Run `runner.py` to start the application. All configuration and runtime controls
are available in a single PySide6 window.

Arrays returned from the PLC are automatically expanded when stored to SQL. Each
element is recorded with the tag name followed by its index in brackets, e.g.
`TagName[0]`.
