# PLC-SQL Configurator Utility

This repository contains a small collection of scripts that work together to
collect tag data from a logix plc and store it in a microsoft sql server
database. the code is intentionally minimal so it can run without extra
infrastructure. the gui portions are built with pyside6. Allen-Bradley PLC
communication uses the `pycomm3` library while Beckhoff support relies on
`pyads`.

## Contents

- `plc_tag_browser.py` - gui tool used to browse all tags on a plc and select
  which ones should be monitored.
- `AB_plc_tag_editor.py` - gui for viewing and writing Allen-Bradley tag values.
- `beckoff_tag_editor.py` - gui for viewing and writing Beckhoff tag values.
- `runner.py` - main dashboard application that connects to the plc at runtime
  and continuously writes tag values to sql server.
- `push_test.py` - simple script for manually reading and writing a single tag;
  useful for verifying connectivity.
- `plc_sql_core.py` - shared configuration, schedule, parsing and result helpers.

## Requirements

- python 3.10 or newer
- pyside6
- pycomm3
- pyads
- pyodbc and a suitable odbc driver for sql server

All dependencies can be installed with:

```sh
pip install -r requirements.txt
```

on windows hosts without a full twincat installation copy `TcAdsDll.dll` into a
`dependencies` folder beside these scripts. the beckhoff tag editor adds this
directory to the dll search path and points `TWINCAT3DIR` there so the bundled
ADS router can start. if the route to the plc has not been configured the editor
will attempt to add one automatically when you connect, using the
`PYADS_USERNAME` and `PYADS_PASSWORD` environment variables if they are set.

## Configuration

By default, the tools read and write `config.json` beside the scripts. Set
`PLC_SQL_CONFIG` to use a different file:

```sh
PLC_SQL_CONFIG=/path/to/config.json python runner.py
```

Set `PLC_SQL_CONNECTION_STRING` in the environment before starting collection.
The dashboard leaves collection disabled until you supply a connection.
Use a server certificate trusted by the workstation and a least-privileged account.
Keep the actual connection string out of source control.

```sh
PLC_SQL_CONNECTION_STRING="DRIVER={ODBC Driver 18 for SQL Server};SERVER=sql.example.com;DATABASE=Example;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=no;" python runner.py
```

## Running The Tag Browser

execute `python plc_tag_browser.py`. the window allows entering the ip address of
the target plc. once connected it will list every tag the controller exposes.
select tags by moving them from the list of available tags to the selected list.
structured tags can be expanded so that only specific fields are tracked. when
you close the dialog the chosen tags and plc ip are saved to `config.json`.

## Running The Tag Editors

execute `python AB_plc_tag_editor.py` for Allen-Bradley controllers or
`python beckoff_tag_editor.py` for Beckhoff controllers. once connected, the
windows list every tag in the controller. selecting a tag reads its current
value into the text box. enter a new value and press the write button to update
the tag on the plc.

## Running The Dashboard

launch `python runner.py`. the dashboard loads the same `config.json` created by
the browser. the window shows the current plc ip and a machine selector. each
machine can have a different set of tags associated with it. once the run button
is pressed a background thread begins polling the plc and writing data to the sql
database defined by `PLC_SQL_CONNECTION_STRING`.

### runtime schedule

the script only records data during normal production hours. the start and end
times as well as active days are defined near the top of `runner.py`. the
`factory_open` function checks the current time against this schedule before any
plc communication occurs.

### data flow

1. the loop inside `runner.py` uses `LogixDriver` to read each configured tag.
2. nested structures and arrays returned from the plc are flattened using the
   `_flatten` helper so every element is stored separately.
3. values are inserted into the `PLCData` table along with a timestamp and the
   machine identifier.
4. log messages describing each write are appended to the on-screen log window.

### configuration file

`config.json` is a simple json document written by both gui tools. it stores the
plc ip address, a list of machine numbers and the tags associated with each
machine. the format resembles the following:

```json
{
    "plc_ip": "10.1.5.252",
    "machines": ["489", "499"],
    "machine_tags": {
        "489": ["tag1", "structure.field"],
        "499": ["other_tag"]
    }
}
```

### idle monitoring

the idle checker follows a fixed sequence driven by the `IDLE_ROOT_TAG`
namespace (default `Auto898`):

1. wait for `{tag}.Python_Signal.1` to request operator information.
2. when `{tag}.Python_Signal.2` goes high, read `{tag}.Responder_UID`, look up
   the employee in `dbo.Employee_List` and write the results to
   `{tag}.Employee_First`, `{tag}.Employee_Last` and `{tag}.Employee_Type`. the
   script then waits for `{tag}.Python_Signal.6` to confirm that the plc accepted
   the data.
3. monitor `{tag}.Python_Signal.3` and `{tag}.Python_Signal.4`. when either bit
   goes high, capture the matching `{tag}.Down_Reason` or `{tag}.Down_String`
   value.
4. once `{tag}.Python_Signal.9` is raised, write the stored uid, names, idle
   reason and the `{tag}.Down_Timer` value (use the timer's `ACC` field if it is
   a `TIMER` structure) to `dbo.Operation_Idle_Log`.
5. after the sql insert completes, raise `{tag}.Python_Signal.5` to signal
   completion.

each of these transitions is noted in the idle log window so the process can be
followed in real time. the previous configurable idle system has been removed;
the workflow always uses the tag names under `IDLE_ROOT_TAG`.

## Testing Connectivity

`push_test.py` demonstrates how to write a value to one tag and read another in
return. Set these environment variables to point it at your hardware before
running the script:

```sh
PLC_TEST_ADDRESS="10.1.5.252/0" \
PLC_TEST_SEND_TAG="SQL_Order" \
PLC_TEST_READ_TAG="Active_Order" \
PLC_TEST_VALUE="1" \
python push_test.py
```

Any errors will be printed to the console.

## Running Tests

The included standard-library tests cover shared helper behavior that does not
require PLC or SQL hardware:

```sh
python -m unittest discover -s tests
```

## Database Schema

for reference the sql table used by `runner.py` is assumed to have at least the
following columns:

```sql
create table PLCData (
    Timestamp datetime2 not null,
    TagName nvarchar(255) not null,
    Value nvarchar(255) not null,
    Machine nvarchar(50) not null
);
```

## Troubleshooting

- ensure the odbc connection string in `runner.py` matches your environment.
- the account running the scripts must have permission to connect to sql server.
- if no tags appear in the browser verify that the plc address is reachable and
  that `pycomm3` can communicate with it.
- logging output in the dashboard should help diagnose most runtime failures.
