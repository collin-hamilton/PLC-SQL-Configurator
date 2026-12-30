from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from dataclasses import dataclass
from datetime import datetime, time

from plc_sql_core import (
    DEFAULT_MACHINES,
    factory_open,
    get_connection_string,
    flatten_value,
    load_config,
    normalize_config,
    parse_value,
    result_value,
    save_config,
)


@dataclass
class FakeResult:
    tag: str
    value: object = None
    error: str | None = None


class CoreTests(unittest.TestCase):
    def test_connection_requires_explicit_configuration(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(get_connection_string(), "")
            os.environ["PLC_SQL_CONNECTION_STRING"] = "DSN=ConfiguredSource;"
            self.assertEqual(get_connection_string(), "DSN=ConfiguredSource;")

    def test_normalize_config_adds_missing_machine_tag_lists(self) -> None:
        cfg = normalize_config({
            "machines": ["489", 499],
            "machine_tags": {"489": ["A"]},
        })

        self.assertEqual(cfg["machines"], ["489", "499"])
        self.assertEqual(cfg["machine_tags"], {"489": ["A"], "499": []})

    def test_normalize_config_preserves_tag_only_machines(self) -> None:
        cfg = normalize_config({"machine_tags": {"777": ["Tag"]}})

        self.assertIn("777", cfg["machines"])
        self.assertEqual(cfg["machine_tags"]["777"], ["Tag"])

    def test_load_config_returns_defaults_for_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            cfg = load_config(Path(directory) / "missing.json")

        self.assertEqual(cfg["plc_ip"], "")
        self.assertEqual(cfg["machines"], list(DEFAULT_MACHINES))
        self.assertEqual(set(cfg["machine_tags"]), set(DEFAULT_MACHINES))

    def test_save_config_round_trips_normalized_json(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "config.json"
        save_config({"plc_ip": " 10.1.1.5 ", "machines": ["1"]}, path)

        self.assertEqual(
            load_config(path),
            {
                "plc_ip": "10.1.1.5",
                "machines": ["1"],
                "machine_tags": {"1": []},
            },
        )

    def test_factory_open_handles_regular_and_overnight_windows(self) -> None:
        monday_noon = datetime(2026, 4, 20, 12, 0)
        sunday_noon = datetime(2026, 4, 26, 12, 0)
        monday_late = datetime(2026, 4, 20, 23, 0)

        self.assertTrue(factory_open(monday_noon))
        self.assertFalse(factory_open(sunday_noon))
        self.assertTrue(factory_open(monday_late, start=time(22), end=time(6)))

    def test_flatten_value_expands_structures_and_arrays(self) -> None:
        value = {"Timer": {"ACC": 12}, "Parts": [1, {"Count": 2}]}

        self.assertEqual(
            list(flatten_value("Machine", value)),
            [
                ("Machine.Timer.ACC", 12),
                ("Machine.Parts[0]", 1),
                ("Machine.Parts[1].Count", 2),
            ],
        )

    def test_parse_value(self) -> None:
        cases = [
            ("1", 1),
            ("3.5", 3.5),
            ("True", True),
            ("['A', 2]", ["A", 2]),
            ("plain text", "plain text"),
        ]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(parse_value(raw), expected)

    def test_result_value_returns_value(self) -> None:
        self.assertEqual(result_value(FakeResult("Tag", 42), "read"), 42)

    def test_result_value_unwraps_single_result_list(self) -> None:
        self.assertEqual(result_value([FakeResult("Tag", "ok")], "write"), "ok")

    def test_result_value_raises_for_errors(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "write failed for BadTag"):
            result_value(FakeResult("BadTag", error="bad type"), "write")


if __name__ == "__main__":
    unittest.main()
