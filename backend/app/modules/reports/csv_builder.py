import csv
from io import StringIO
from typing import Any


def _sanitize_cell(value: Any) -> Any:
    """Prevent CSV formula injection in spreadsheet tools."""
    if value is None:
        return ""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@"):
        return f"'{value}"
    return value


def build_csv(rows: list[dict[str, Any]], columns: list[str] | None = None) -> str:
    """Convert a list of dicts into a CSV string, always writing the header row."""
    if columns is None:
        columns = list(rows[0].keys()) if rows else []

    buffer = StringIO()
    writer = csv.writer(buffer)
    if columns:
        writer.writerow(columns)
    for row in rows:
        writer.writerow([_sanitize_cell(row.get(col, "")) for col in columns])
    return buffer.getvalue()
