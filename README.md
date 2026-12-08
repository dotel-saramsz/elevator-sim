# Elevator Sim

A discrete-time simulation of a Destination Dispatch elevator system.

> Work in progress. The full README (assumptions, trade-offs, time spent, what I'd improve) comes at the end.

## Run it

Requires [uv](https://docs.astral.sh/uv/) (or any Python 3.11+).

```bash
uv sync
uv run python -m elevator_sim run scenarios/spec_example.csv
```

Options: `--floors`, `--cars`, `--capacity`, `--start-floor`, `--out`, `-v` (print every event live),
`--fairness W` (least_overall_time only: each passenger costs T + W·T², T = request to getting off; default 0).
Each run writes a folder `runs/<scenario>_<dispatcher>[_C|_N]_e<cars>_c<capacity>/` (e.g. `hand_sim_round_robin_C_e1_c8`;
`_C` = conservative capacity check, `_N` = none, no tag = projected) with `positions.csv` (the required position log), `car_states.csv`,
`passenger_events.log`, `passengers.csv` (one row per passenger: asked / boarded / got off / wait / total), `summary.txt` / `summary.json` and `trace.json`.

Generate random requests: `uv run python -m elevator_sim random --n 50 --floors 20 --seed 1 > my.csv`.

## Web app

```bash
uv sync --extra web
uv run --extra web python -m web          # then open http://127.0.0.1:8000
```

Set the building and algorithm, then load a sample file or generate random requests (they show as a table; **Edit CSV**
to paste your own), and press **Run simulation**. The server runs the same
engine as the CLI, writes the same run folder under `runs/`, and prints the summary to the console. The page then plays
the run back: play / pause, step forward and back (← →), scrub, change speed. Click a passenger to follow them.

## Sweep results

```bash
uv run python -m elevator_sim.sweep        # 1,800 runs, about a minute; writes report/data/
open report/charts.html                    # opens straight from disk, works offline
```

20 floors, 4 cars; every dispatcher on uniform / up-peak / down-peak traffic at light / medium / heavy intensity,
30 seeds each, plus a fairness-weight sweep. The plan and the reasons behind it are in `NOTES.md` §8.

## Tests

```bash
uv run pytest
```
