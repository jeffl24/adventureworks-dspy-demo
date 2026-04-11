#!/usr/bin/env python3
"""
Preprocess AdventureWorks OLTP CSVs for PostgreSQL \\copy.

Handles two wire formats present in Microsoft's AdventureWorks-oltp archive:

  1. Pipe format: fields separated by '+|', rows terminated by '&|'.
     Fields may contain literal tabs and newlines that must be quoted.
     A handful of columns contain "<geo>...</geo>" XML values that are
     already quoted — those are preserved.

  2. Plain tab-delimited format: already fine, just normalize line
     endings (\\r\\n -> \\n) and escape the geospatial hex prefix.

Additionally, Address.csv is transcoded from Windows-1252 to UTF-8.

This replaces lorint's `update_csvs.rb`, which silently swallows encoding
errors and misses ~14 pipe-format files in Microsoft's current release.

Usage: python3 preprocess_aw_csvs.py <dir>
"""
from __future__ import annotations

import glob
import os
import sys


def preprocess_pipe_format(raw: str) -> str:
    """
    Convert lorint's '+|' / '&|' row format to tab-delimited.

    Matches Ruby update_csvs.rb's line-by-line logic: accumulate file lines
    into a row buffer until a line (rstripped) ends with '&|', then emit
    the accumulated row. This is necessary because some fields (notably
    binary blobs in Document.csv and Illustration.csv) contain literal tab
    characters and embedded '&|' / '+|' sequences that are NOT row delimiters.
    """
    raw = raw.replace("\r\n", "\n")
    raw = raw.replace("|474946383961", "|\\x474946383961")  # GIF binary marker
    rows_out: list[str] = []
    text = ""
    for line in raw.split("\n"):
        stripped = line.rstrip()
        if stripped.endswith("&|"):
            text += stripped[:-2]
            rows_out.append(_emit_row(text))
            text = ""
        else:
            # Row-internal newline — replace with literal "\n" escape so the
            # field doesn't look like a new output row.
            text += line + "\\n"
    return "\n".join(rows_out) + "\n"


def _emit_row(buf: str) -> str:
    fields = buf.split("+|")
    out: list[str] = []
    for part in fields:
        # SQL Server exports NULL varchars as a single NUL byte. Postgres
        # text columns cannot contain NUL, so translate to empty string.
        part = part.replace("\x00", "")
        part = part.replace('"', '""')
        if len(part) >= 2 and part[0] == "<" and part[-1] == ">":
            out.append('"' + part + '"')
        elif "\t" in part or "\n" in part:
            out.append('"' + part + '"')
        else:
            out.append(part)
    return "\t".join(out)


def preprocess_plain(raw: str) -> str:
    """
    Normalize tab-delimited text: CRLF -> LF, escape geo hex, and
    CSV-quote any field containing a literal '"'.

    Postgres `\\copy ... CSV` treats `"` as the quote char. A `"` appearing
    mid-field in an unquoted row is a parse error (e.g. ProductDescription
    row `2" receiver hitch`). Standard CSV escape: wrap the field in `"..."`
    and double any internal `"` to `""`.
    """
    raw = raw.replace("\r\n", "\n").replace(
        "\tE6100000010C", "\t\\xE6100000010C"
    )
    lines_out: list[str] = []
    for line in raw.split("\n"):
        if '"' not in line:
            lines_out.append(line)
            continue
        fields = line.split("\t")
        fixed = [
            '"' + f.replace('"', '""') + '"' if '"' in f else f
            for f in fields
        ]
        lines_out.append("\t".join(fixed))
    return "\n".join(lines_out)


def detect_and_process(path: str) -> tuple[str, str]:
    """Return (kind, processed_text)."""
    encoding = "latin-1" if path.endswith("Address.csv") else "utf-8"
    with open(path, "r", encoding=encoding, errors="replace") as f:
        raw = f.read()
    if raw.startswith("\ufeff"):
        raw = raw[1:]
    first_line = raw.split("\n", 1)[0]
    if "+|" in first_line:
        return "pipe", preprocess_pipe_format(raw)
    else:
        return "plain", preprocess_plain(raw)


def main() -> int:
    directory = sys.argv[1] if len(sys.argv) > 1 else "."
    files = sorted(glob.glob(os.path.join(directory, "*.csv")))
    counts = {"pipe": 0, "plain": 0}
    for path in files:
        kind, processed = detect_and_process(path)
        counts[kind] += 1
        with open(path, "w", encoding="utf-8", newline="") as out:
            out.write(processed)
        print(f"  [{kind:5}] {os.path.basename(path)}")
    print(
        f"\nDone. {counts['pipe']} pipe-format files converted, "
        f"{counts['plain']} plain files normalized."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
