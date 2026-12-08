"""Requests in and out of files: read and parse CSV, generate random scenarios, write CSV.

The format is CSV rows of `time,id,source,dest` (header optional, blank lines and # comments ignored).
Random scenarios are seeded, so the same seed always gives the same requests.
Checking requests against a building (floors in range, no duplicates, ...) happens in the simulation's feed,
so it applies however the requests were made.
"""

from __future__ import annotations

import csv
import hashlib
import io
import random
import re
from pathlib import Path

from .model import Request

# ---- reading ----------------------------------------------------------------------------------------------------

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


_SETTING = re.compile(r"--(floors|cars|capacity|start-floor)\s+(\d+)")


def read_settings(path: str | Path) -> dict[str, int]:
    """Building settings a scenario names in its comments, e.g. `# Run with --floors 10 --cars 3`.
    The CLI and the web app use them as defaults, so a scenario runs as intended with no extra flags."""
    comments = (line for line in Path(path).read_text().splitlines() if line.lstrip().startswith("#"))
    return {k.replace("-", "_"): int(v) for line in comments for k, v in _SETTING.findall(line)}


def max_floor(reqs: list[Request]) -> int:
    return max((max(r.source, r.dest) for r in reqs), default=2)


def _is_int(s: str) -> bool:
    try:
        int(s.strip())
        return True
    except ValueError:
        return False


# ---- generating and writing -------------------------------------------------------------------------------------

def random_requests(n: int, floors: int, horizon: int, seed: int = 0) -> list[Request]:
    """n passengers with uniformly random source, destination and request time in [0, horizon]."""
    if floors < 2:
        raise ValueError("need at least 2 floors")
    rng = random.Random(seed)
    reqs = []
    for i in range(n):
        s = rng.randint(1, floors)
        d = rng.randint(1, floors - 1)
        d = d if d < s else d + 1               # any floor except s
        reqs.append(Request(rng.randint(0, max(0, horizon)), f"p{i + 1}", s, d))
    reqs.sort(key=lambda r: r.time)
    return reqs


def scenario_id(reqs: list[Request], prefix: str) -> str:
    """A name for requests that have no file name: prefix + 4 digits taken from the requests themselves
    (e.g. rnd0427). The same requests always get the same name, so runs of one scenario line up for comparison."""
    digest = hashlib.sha256(to_csv(reqs).encode()).hexdigest()
    return f"{prefix}{int(digest, 16) % 10_000:04d}"


def to_csv(reqs: list[Request]) -> str:
    lines = ["time,id,source,dest"] + [f"{r.time},{r.id},{r.source},{r.dest}" for r in reqs]
    return "\n".join(lines) + "\n"
