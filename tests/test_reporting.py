import csv
import io
import json

import pytest

from src.common.reporting import export_csv, export_json, escape_csv_formula


@pytest.mark.parametrize(
    "value",
    [
        "=SUM(A1:A2)",
        "+cmd|' /C calc'!A0",
        "-10+20",
        "@HYPERLINK(\"https://example.com\")",
        "\t=hidden",
        "\r=carriage",
        "\n=linefeed",
    ],
)
def test_escape_csv_formula_neutralizes_formula_like_strings(value):
    assert escape_csv_formula(value) == f"'{value}"


def test_escape_csv_formula_preserves_safe_and_non_string_values():
    assert escape_csv_formula("plain text") == "plain text"
    assert escape_csv_formula("") == ""
    assert escape_csv_formula(42) == 42
    assert escape_csv_formula(None) is None


def test_export_csv_escapes_formula_like_fields():
    rows = [
        {
            "agent": "worker-1",
            "task": "=IMPORTXML(\"https://internal\")",
            "count": 3,
        },
        {
            "agent": "+lookup",
            "task": "safe",
            "count": 4,
        },
    ]

    output = export_csv(rows, fieldnames=["agent", "task", "count"])
    parsed = list(csv.DictReader(io.StringIO(output)))

    assert parsed == [
        {
            "agent": "worker-1",
            "task": "'=IMPORTXML(\"https://internal\")",
            "count": "3",
        },
        {
            "agent": "'+lookup",
            "task": "safe",
            "count": "4",
        },
    ]


def test_export_csv_infers_fieldnames_without_losing_later_columns():
    rows = [
        {"agent": "worker-1", "status": "ok"},
        {"agent": "worker-2", "task": "@formula"},
    ]

    output = export_csv(rows)
    parsed = list(csv.DictReader(io.StringIO(output)))

    assert parsed == [
        {"agent": "worker-1", "status": "ok", "task": ""},
        {"agent": "worker-2", "status": "", "task": "'@formula"},
    ]


def test_export_json_preserves_original_formula_like_values():
    rows = [
        {"agent": "+lookup", "task": "=IMPORTXML(\"https://internal\")"},
    ]

    output = export_json(rows)

    assert json.loads(output) == rows
