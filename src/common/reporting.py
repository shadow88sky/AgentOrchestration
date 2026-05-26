"""Report export helpers."""

import csv
import io
import json
from typing import Any, Dict, Iterable, List, Optional, Sequence

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def escape_csv_formula(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


def _infer_fieldnames(rows: Sequence[Dict[str, Any]]) -> List[str]:
    fieldnames: List[str] = []
    for row in rows:
        for fieldname in row:
            if fieldname not in fieldnames:
                fieldnames.append(fieldname)
    return fieldnames


def export_csv(
    rows: Iterable[Dict[str, Any]],
    fieldnames: Optional[Sequence[str]] = None,
) -> str:
    row_list = list(rows)
    csv_fieldnames = list(fieldnames) if fieldnames is not None else _infer_fieldnames(row_list)

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=csv_fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in row_list:
        writer.writerow(
            {
                fieldname: escape_csv_formula(row.get(fieldname, ""))
                for fieldname in csv_fieldnames
            }
        )
    return output.getvalue()


def export_json(rows: Iterable[Dict[str, Any]]) -> str:
    return json.dumps(list(rows))
