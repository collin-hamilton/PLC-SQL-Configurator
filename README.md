# plc-sql configurator utility

this repository contains a small collection of scripts that work together to
collect tag data from a logix plc and store it in a microsoft sql server
database. the code is intentionally minimal so it can run without extra
infrastructure. the gui portions are built with pyside6. Allen-Bradley PLC
communication uses the `pycomm3` library while Beckhoff support relies on
`pyads`.

## contents

- `plc_tag_browser.py` - gui tool used to browse all tags on a plc and select
  which ones should be monitored.
- `AB_plc_tag_editor.py` - gui for viewing and writing Allen-Bradley tag values.
- `beckoff_tag_editor.py` - gui for viewing and writing Beckhoff tag values.
- `runner.py` - main dashboard application that connects to the plc at runtime
  and continuously writes tag values to sql server.
- `push_test.py` - simple script for manually reading and writing a single tag;
  useful for verifying connectivity.

## requirements

- python 3.10 or newer
- pyside6
- pycomm3
- pyads
- pyodbc and a suitable odbc driver for sql server

all dependencies can be installed using `pip install -r requirements.txt` if a
requirements file is provided. otherwise each package may be installed
individually.

on windows hosts without a full twincat installation copy `TcAdsDll.dll` into a
`dependencies` folder beside these scripts. the beckhoff tag editor adds this
directory to the dll search path and points `TWINCAT3DIR` there so the bundled
ADS router can start. if the route to the plc has not been configured the editor
will attempt to add one automatically when you connect, using the
`PYADS_USERNAME` and `PYADS_PASSWORD` environment variables if they are set.
automatic route creation is not supported on windows, so routes must be
configured using the twincat router service beforehand.

## running the tag browser

execute `python plc_tag_browser.py`. the window allows entering the ip address of
the target plc. once connected it will list every tag the controller exposes.
select tags by moving them from the list of available tags to the selected list.
structured tags can be expanded so that only specific fields are tracked. when
you close the dialog the chosen tags and plc ip are saved to `config.json`.

## running the tag editors

execute `python AB_plc_tag_editor.py` for Allen-Bradley controllers or
`python beckoff_tag_editor.py` for Beckhoff controllers. once connected, the
windows list every tag in the controller. selecting a tag reads its current
value into the text box. enter a new value and press the write button to update
the tag on the plc.

## running the dashboard

launch `python runner.py`. the dashboard loads the same `config.json` created by
the browser. the window shows the current plc ip and a machine selector. each
machine can have a different set of tags associated with it. once the run button
is pressed a background thread begins polling the plc and writing data to the sql
database defined by `CONNECTION_STRING` inside `runner.py`.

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

the dashboard can optionally watch sets of tags for inactivity on multiple
machines. each configured machine lists tags to watch, a flag tag that is set
true when those tags stay unchanged for five minutes, and a reason tag for
operators to enter the idle code. after the flag is set, the script waits for
`Active_BadgeID` to change and for the reason tag to become nonzero. the badge
id, reason and idle duration in minutes are then written to the
`Operation_Idle_Log` table and the flag tag is reset to false. configure the
feature by adding an `idle_configs` mapping to `config.json`:

```json
{
    "idle_configs": {
        "489": {
            "watch_tags": ["tag_a", "tag_b"],
            "flag_tag": "Idle_Flag_489",
            "reason_tag": "Idle_Reason_489"
        },
        "499": {
            "watch_tags": ["other_tag"],
            "flag_tag": "Idle_Flag_499",
            "reason_tag": "Idle_Reason_499"
        }
    }
}
```

`Active_BadgeID` is read automatically and does not need to be configured. an
additional log pane beneath the main log shows the loaded idle configuration for
each machine at startup and reports each idle-related read and write.

## testing connectivity

`push_test.py` demonstrates how to write a value to one tag and read another in
return. adjust the constants at the top of the file to point at your hardware
before running the script. any errors will be printed to the console.

## database schema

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

## troubleshooting

- ensure the odbc connection string in `runner.py` matches your environment.
- the account running the scripts must have permission to connect to sql server.
- if no tags appear in the browser verify that the plc address is reachable and
  that `pycomm3` can communicate with it.
- logging output in the dashboard should help diagnose most runtime failures.
