# Elevator Sim

A discrete-time simulation of a Destination Dispatch elevator system.

> Work in progress. The full README (assumptions, trade-offs, time spent, what I'd improve) comes at the end.

## Run it

Requires [uv](https://docs.astral.sh/uv/) (or any Python 3.11+).

```bash
uv sync
uv run python -m elevator_sim run scenarios/spec_example.csv
```

Options: `--floors`, `--cars`, `--capacity`, `--stop-ticks`, `--start-floor`, `--out`, `-v` (print every event live).
Each run writes a folder under `runs/` with `positions.csv` (the required position log), `car_states.csv`,
`events.log`, `summary.txt` / `summary.json` and `trace.json`.

## Tests

```bash
uv run pytest
```
