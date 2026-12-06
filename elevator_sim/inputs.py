"""Reading requests: CSV rows of `time,id,source,dest` (header optional, blank lines and # comments ignored)."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from .model import Request


def read_requests(path: str | Path) -> list[Request]:
    return parse_requests(Path(path).read_text())


def parse_requests(text: str) -> list[Request]:
    rows = [r for r in csv.reader(io.StringIO(text)) if r and any(c.strip() for c in r)]
    rows = [r for r in rows if not r[0].strip().startswith("#")]
    if rows and not _is_int(rows[0][0]):
        rows = rows[1:]                       # header
    reqs = []
    for i, row in enumerate(rows, start=1):
        cells = [c.strip() for c in row]
        if len(cells) != 4:
            raise ValueError(f"row {i}: expected 4 fields time,id,source,dest; got {row}")
        time, pid, source, dest = cells
        try:
            reqs.append(Request(time=int(time), id=pid, source=int(source), dest=int(dest)))
        except ValueError:
            raise ValueError(f"row {i}: time, source and dest must be integers; got {row}") from None
    return reqs


def max_floor(reqs: list[Request]) -> int:
    return max((max(r.source, r.dest) for r in reqs), default=2)


def _is_int(s: str) -> bool:
    try:
        int(s.strip())
        return True
    except ValueError:
        return False
