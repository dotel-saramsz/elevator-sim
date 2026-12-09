# Elevator Sim

A discrete-time simulation of a multi-car **Destination Dispatch** elevator system in Python. Passengers enter their
destination when they call, the system assigns them a car on the spot, and the simulation ticks one floor at a time.

**Dispatcher chosen: least overall time** (a.k.a. marginal cost). For each new passenger it steps through each
car's planned stops with and without that passenger, works out everyone's trip times, then picks the car where
adding them costs everyone the least time in total. It had the lowest average wait in every traffic pattern
tested, for about 1 ms of compute per request (O(C·k²) for C cars and k people on one car's list). Details, the
other four dispatchers and the benchmark are in [ALGORITHM.md](ALGORITHM.md).

## Run it

Python 3.11+. The simulator itself has no dependencies.

```bash
python3 -m elevator_sim run scenarios/scenario3_evening_rush.csv
python3 -m elevator_sim run scenarios/scenario3_evening_rush.csv --dispatcher nearest_car    # compare
```

Each run prints a summary and writes `runs/<scenario>_<dispatcher>_e<cars>_c<capacity>/`:

| File | What's in it |
|---|---|
| `positions.csv` | Every car's floor at every tick from t=0 (the required log) |
| `summary.txt`, `summary.json` | Min / avg / p95 / max of wait and total time, each car's riders and % of time busy, plus observations |
| `passengers.csv` | One row per passenger: asked, boarded, got off, wait, total |
| `passenger_events.log`, `car_states.csv`, `trace.json` | Event log, per-car actions, full trace for the web player |

Options: `--floors`, `--cars`, `--capacity`, `--start-floor`, `--dispatcher`, `--fairness`, `-v` (print events live).
A scenario file can set the building in a comment (`# Run with --floors 10 --cars 3`); flags override it.
Input is CSV rows of `time,id,source,dest` (header and `#` comments optional).
`python3 -m elevator_sim random --n 50 --floors 20 --seed 1 > my.csv` makes a random one.

**Web app** (watch a run tick by tick: play, pause, step, scrub, follow a passenger):

```bash
uv run --extra web python -m web        # or: pip install fastapi uvicorn && python3 -m web
```

Then open http://127.0.0.1:8000, pick a scenario, and press **Run simulation**.

**Tests:** `uv run pytest`

![Web app: four cars mid-run, with waiting passengers, planned stops and this tick's events](docs/web-app.png)

## Demo scenarios

| File | Shows |
|---|---|
| `scenario1_selfish_vs_social.csv` | 3 riders. Each smarter dispatcher fixes the one before it: average wait 8.7 → 7.3 → 5.7 |
| `scenario2_morning_rush.csv` | 18 riders, mostly lobby → up. The dispatchers barely differ (3.6 to 4.2) |
| `scenario3_evening_rush.csv` | The same riders with every trip reversed. Now least overall time halves the wait (3.5 vs 6.3+) |

## Benchmark

All five dispatchers run on the same random traffic in a 20-floor building with 4 cars of 8: uniform, morning rush
and evening rush patterns, each at light, medium and heavy load, 30 seeds per combination (every dispatcher sees
identical requests for a given seed). Least overall time had the lowest average wait in every case. At heavy load:

| Pattern | round robin | nearest car | shortest ETA | shortest ETD | least overall time |
|---|---|---|---|---|---|
| uniform | 24.5 | 12.3 | 15.4 | 16.1 | **10.4** |
| morning rush | 28.1 | 19.5 | 19.0 | 18.5 | **17.7** |
| evening rush | 27.4 | 15.2 | 16.7 | 15.4 | **11.1** |

Full findings are in [ALGORITHM.md](ALGORITHM.md#benchmark).

Charts: open `report/charts.html` in a browser (works offline). `python3 -m elevator_sim.sweep` regenerates its data
(1,800 runs, about a minute).

**Presentation:** [`docs/deck.html`](docs/deck.html) is the slide deck (one file, works offline; arrow keys or the
‹ › buttons, `f` for full screen). It has live charts and a replay of the demo scenario under three dispatchers.
[`docs/deck.pdf`](docs/deck.pdf) is the same deck as a PDF, with the replay's final state and the heavy-traffic charts.

## How it's built

```
tick t:  1. ASSIGN   new requests (only those due at t) -> Dispatcher picks a car -> assignment is final
         2. OPERATE  each car: Controller decides (move / stop / idle) -> mechanics carries it out
         3. PUBLISH  the tick's record -> position log, events, web player
```

Algorithms decide; `mechanics.py` is the only code that moves cars or people, so every algorithm obeys the same rules
(one floor per tick, capacity, direction logic).

Both kinds of algorithm are swappable strategies, picked by name:

- **Dispatcher** (`elevator_sim/dispatchers/`): which car gets a new passenger. The base class runs the common steps
  (capacity check: skip cars with no seat for you on every leg of your ride, scoring: score each car with lowest score winning); an algorithm only overrides `score(car, passenger)`. Five are included: round robin, nearest car,
  shortest ETA, shortest ETD, least overall time.
- **Car controller** (`elevator_sim/controllers/`): where a car goes next or what action it must take. An algorithm only overrides
  `next_stop(car)`; the per-tick action is derived from it. The controller algorithm included is LOOK (keep going while there are stops
  ahead, then turn around).

To add one, subclass, decorate with `@register_dispatcher` / `@register_controller`, and import it in the package's
`__init__.py`. It then appears in `--dispatcher` / `--controller` and the web dropdowns. The CLI, web app and
benchmark all build simulations through one factory, so they run identical engines and write the same files.

**Capacity check** (`dispatchers/capacity.py`). Before scoring, every dispatcher rules out the cars that can't seat
the new passenger. It adds the passenger's pickup and drop-off to the car's planned stops and tracks who boards and
gets off at each stop. The car qualifies if there is a seat for the passenger on every leg of their ride,
counting seats already promised to others.

## Assumptions and simplifications

- Floors are numbered 1..n and every car starts idle at floor 1.
- One tick moves a car one floor. A stop (doors open: people get off, then on) takes exactly one tick.
- Wait = request until boarding. Total = request until getting off. Both are stamped when the doors open.
- Within a tick: new requests are assigned first, then cars act. A passenger can board in the tick they ask if their
  car is already there.
- The simulation never sees a request before its time (requests are handed out one tick at a time).
- Destination Dispatch: the car assignment is final, and each request is one person (no tailgating), so capacity is
  an exact headcount.
- Direction logic: a passenger boards only a car heading their way. A car that's full doesn't stop for pickups; anyone
  who doesn't fit waits for the car's next pass.
- If every car is fully booked, the passenger still gets a car (the best-scoring one) and boards on a later pass,
  once a seat is free. They're counted as "overflowed" in the summary.
- An idle car stays where it is (no parking strategy).
- Invalid input (unknown floor, same source and destination, duplicate id, negative time) is rejected with a clear
  error. A run that never finishes stops at a tick limit with an error, so starvation can't hide.

## Trade-offs

- **Everyone's time over the new passenger's.** Least overall time picks the car that's best for everyone on it, not
  just for the new passenger, so it sometimes gives you a slower car to avoid delaying people already riding or
  waiting. The average goes down, but a single rider can do worse than a selfish choice would give them.
  `scenarios/scenario1_selfish_vs_social.csv` shows this: two riders arrive 1–2 ticks later so a third arrives
  8 ticks sooner.
- **Compute for shorter waits.** Least overall time steps through each car's planned stops twice per request (with
  and without the passenger): O(C·k²) against O(C·k) for nearest car. k, the people on one car's list, is bounded by
  car size and traffic, so it stays around a millisecond per decision, far below anything a passenger notices, in
  exchange for clearly shorter waits.
- **Average over worst case.** The objective is the average total time. Optimizing an average can leave a few people
  waiting long, so p95 and max are tracked as guardrails.
- **Deterministic tie-breaks.** Ties go to the lowest car id, so every run is reproducible. The cost: in light
  traffic, when cars often tie, E1 does more of the work than the others.

## What I'd improve with more time

- **Parking Strategy.** Send idle cars to where the next calls are likely (the lobby in the morning, spread across the
  building otherwise) instead of leaving them where they stopped. Most callers find a car closer by; the few calling
  from elsewhere find it farther away.
- **Zoning.** Split the floors into bands and give each car a band. An efficiency gain: each trip makes fewer stops,
  so cars get back to the lobby sooner and move more people per hour in rush hours. The cost is flexibility: when one
  band is busy and another quiet, the busy band's riders wait longer.
- **Express cars** that skip floors, and realistic door and acceleration times.
- **Optimality gap.** Compare against the offline optimum: the best possible assignment, computed with every request
  known in advance. A live building can never know that, but it can be computed for small cases, and the gap shows
  how much better any online algorithm could still get.

## Time spent

About 3 days, 5 to 6 hours a day.
