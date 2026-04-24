from __future__ import annotations

import ast
import json
import os
from collections.abc import Iterable, Iterator
from datetime import datetime, time as dt_time
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
CONFIG_ENV_VAR = "PLC_SQL_CONFIG"
CONNECTION_STRING_ENV_VAR = "PLC_SQL_CONNECTION_STRING"

DEFAULT_CONFIG_FILE = BASE_DIR / "config.json"
DEFAULT_MACHINES = ("489", "499", "896", "495", "498", "897")
DEFAULT_CONNECTION_STRING = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=USMMFVDI00005\\MES_SERVER_2025;"
    "DATABASE=MES_Master;"
    "Trusted_Connection=yes;"
    "Encrypt=no;"
)

RUN_START = dt_time(6, 30)
RUN_END = dt_time(22, 30)
RUN_DAYS = frozenset(range(6))
IDLE_ROOT_TAG = "Auto898"


def get_config_path(path: str | os.PathLike[str] | None = None) -> Path:
    """Return the config path, honoring explicit and environment overrides."""
    if path is not None:
        return Path(path)
    return Path(os.getenv(CONFIG_ENV_VAR, DEFAULT_CONFIG_FILE))


def get_connection_string() -> str:
    """Return the SQL Server connection string from env or the project default."""
    return os.getenv(CONNECTION_STRING_ENV_VAR, DEFAULT_CONNECTION_STRING)


def _string_list(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    return [str(value) for value in values if str(value).strip()]


def normalize_config(cfg: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize a loaded config into the shape expected by the GUI."""
    cfg = dict(cfg or {})
    machines = _string_list(cfg.get("machines")) or list(DEFAULT_MACHINES)
    machine_tags = cfg.get("machine_tags")
    if not isinstance(machine_tags, dict):
        machine_tags = {}

    normalized_tags: dict[str, list[str]] = {}
    for machine in machines:
        normalized_tags[machine] = _string_list(machine_tags.get(machine))

    for machine, tags in machine_tags.items():
        machine = str(machine)
        if machine not in normalized_tags:
            machines.append(machine)
            normalized_tags[machine] = _string_list(tags)

    cfg["plc_ip"] = str(cfg.get("plc_ip", "")).strip()
    cfg["machines"] = machines
    cfg["machine_tags"] = normalized_tags
    return cfg


def load_config(path: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    """Read the JSON configuration from disk or return normalized defaults."""
    config_path = get_config_path(path)
    if not config_path.exists():
        return normalize_config({})

    try:
        with config_path.open(encoding="utf-8") as handle:
            loaded = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {config_path}") from exc

    if not isinstance(loaded, dict):
        raise ValueError(f"Config file {config_path} must contain a JSON object")
    return normalize_config(loaded)


def save_config(
    cfg: dict[str, Any],
    path: str | os.PathLike[str] | None = None,
) -> None:
    """Atomically write configuration JSON to disk."""
    config_path = get_config_path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = config_path.with_suffix(config_path.suffix + ".tmp")
    with temp_path.open("w", encoding="utf-8") as handle:
        json.dump(normalize_config(cfg), handle, indent=2)
        handle.write("\n")
    temp_path.replace(config_path)


def factory_open(
    now: datetime | None = None,
    *,
    start: dt_time = RUN_START,
    end: dt_time = RUN_END,
    days: Iterable[int] = RUN_DAYS,
) -> bool:
    """Return true when the supplied time falls inside production hours."""
    now = now or datetime.now()
    if now.weekday() not in days:
        return False

    current = now.time()
    if start <= end:
        return start <= current <= end
    return current >= start or current <= end


def flatten_value(base: str, value: Any) -> Iterator[tuple[str, Any]]:
    """Yield flat tag/value pairs for nested structures and arrays."""
    if isinstance(value, dict):
        for field, val in value.items():
            yield from flatten_value(f"{base}.{field}", val)
    elif isinstance(value, (list, tuple)):
        for idx, val in enumerate(value):
            yield from flatten_value(f"{base}[{idx}]", val)
    else:
        yield base, value


def parse_value(raw: str) -> Any:
    """Parse a user-entered scalar/list/dict value, falling back to a string."""
    try:
        return ast.literal_eval(raw)
    except (SyntaxError, ValueError):
        return raw


def idle_tag(subtag: str, root_tag: str = IDLE_ROOT_TAG) -> str:
    """Return the fully qualified idle workflow tag name."""
    return f"{root_tag}.{subtag}"


def result_value(result: Any, operation: str) -> Any:
    """Extract a pycomm3 result value and raise a clear error on failed reads."""
    if isinstance(result, (list, tuple)) and len(result) == 1:
        result = result[0]
    if result is None:
        raise RuntimeError(f"{operation} returned no response")
    error = getattr(result, "error", None)
    if error:
        tag = getattr(result, "tag", "tag")
        raise RuntimeError(f"{operation} failed for {tag}: {error}")
    return getattr(result, "value", None)
