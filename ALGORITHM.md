# Algorithms

An elevator simulation needs two algorithms, which make different decisions at different times:

| | Car controller | Dispatcher |
|---|---|---|
| Question | **Where does this car go next?** | **Which car gets this passenger?** |
| When | Every tick, for every car | Once, when a request arrives |
| Sees | One car: its riders and the passengers assigned to it | Every car's position, direction and planned stops |
| Code | `elevator_sim/controllers/` | `elevator_sim/dispatchers/` |

The dispatcher decides *who* each car serves; the controller decides *in what order*.

## Car controller: LOOK

> Keep going in the current direction while there are stops ahead, then turn around.

A car's targets are its riders' destinations (drop-offs) and the floors where its assigned passengers wait (pickups).
Each tick the controller picks the car's next stop:

1. **No targets:** idle where it is.
2. **Idle car with targets:** head toward the nearest target. If a pickup is on this floor, take that passenger's direction.
3. **Work ahead in the current direction:** go to the nearest drop-off ahead, or the nearest pickup ahead going the
   same way. Passengers going the other way are not picked up on this sweep.
4. **Only opposite-direction pickups ahead:** go to the farthest of them and turn around there, so the car picks
   them up on its way back.
5. **Nothing ahead at all:** reverse and repeat steps 3 and 4.

A full car ignores pickups, so it never stops for someone it can't take. The car then moves one floor toward the chosen
stop, or opens its doors if it is already there.

**Why LOOK:**
- **No starvation.** A car never turns while it has stops ahead, so (seats permitting) every target is reached
  within about two sweeps of the building.
- **Matches the direction rule.** A passenger boards only a car heading their way, and LOOK serves stops in sweeps.
- **Predictable.** Stop order depends only on the car's current state, so the dispatcher can simulate it exactly.
- Unlike SCAN, it turns at the last stop instead of running to the end floor.

## Dispatch algorithm

In Destination Dispatch the passenger enters both floors at the lobby panel and is told which car to take, right
away and for good. So the dispatcher's whole job is one decision per request: **which car?** Every dispatcher here
uses LOOK as the car controller.

**Goal:** minimize passengers' total time (wait + ride), averaged over everyone, while serving every request and
respecting capacity and direction. The p95 and worst waits are tracked so nobody falls far behind.

### Chosen algorithm: Least Overall Trip Time

> Give the passenger to the car where adding them costs **everyone** the least trip time.

At every request, do the following for every car, assuming no new requests arrive (no peeking into the future):

1. Project the trip time of everyone on that car (riding or waiting for it) **without** the new passenger.
2. Project the trip time of everyone on that car **with** the new passenger.
3. Cost = total projected trip time in (2) − total in (1). That is the new passenger's own trip time plus the extra time
   their stops add for everyone else on that car.

Pick the car with the lowest cost. *Ties go to the lowest car id*.

The cost is the extra trip time one more passenger adds, which is why it is also called **marginal cost**.

**Capacity check**: 
Before scoring, the dispatcher rules out the cars that can't seat the new passenger. It adds the passenger's pickup and drop-off to the car's planned stops and tracks who boards and gets off at each stop. The car qualifies if there is a seat for the passenger on every leg of their ride, counting seats already promised to others.

**How passenger trip times are projected at request**:
- Walk through the car's planned stops incrementally in the order the controller (LOOK) would serve them counting
one tick per floor and one tick per stop.
- Note when each person boards and gets off to get their projected trip times.

**Computational Complexity:** 
- O(C·k²) per request: C cars, k people on one car's list.
- k is bounded by car capacity and current traffic, so k² stays small and a decision takes about a millisecond.

**Fairness knob**:
(Default 0). Minimizing the average can leave one person waiting a long time if
that saves everyone else more. The knob guards against this: each person costs T + w·T² instead of T (T = time from
request to getting off), so a tick added to an already long trip costs more.

### The other dispatchers

Each step adds one thing the one before it ignores:

| Dispatcher | Picks the car with the lowest… | What it ignores |
|---|---|---|
| `round_robin` | turn in the rotation (cars take turns) | everything about where cars are |
| `nearest_car` | floors to reach you along its route | stops it makes on the way, where other waiting riders go |
| `shortest_eta` | time until you board, from the car's planned stops | how long your ride is |
| `shortest_etd` | time until you get off | the delay you cause to others |
| `least_overall_time` | your time to get off + the delay you add to others | (chosen) |


## Benchmark

Every dispatcher runs on the same randomly generated traffic in one building: 20 floors, 4 cars, 8 people per car.

**Traffic patterns:**

- **Uniform:** people travel between any two floors.
- **Morning rush:** 85% of trips start at the lobby.
- **Evening rush:** 85% of trips end at the lobby.

**Traffic levels**, applied to each pattern: light / medium / heavy, on average 0.2 / 0.5 / 0.8 new requests per tick,
arriving at random for 600 ticks.

Each combination runs with 30 random seeds. For a given seed every dispatcher gets exactly the same requests, so any
difference comes from the dispatcher alone. A smaller second run tries Least overall time algorithm with different fairness
weights (see "Fairness knob" above).

**Average wait at heavy traffic (ticks):**

| Pattern | round robin | nearest car | shortest ETA | shortest ETD | least overall time |
|---|---|---|---|---|---|
| uniform | 24.5 | 12.3 | 15.4 | 16.1 | **10.4** |
| morning rush | 28.1 | 19.5 | 19.0 | 18.5 | **17.7** |
| evening rush | 27.4 | 15.2 | 16.7 | 15.4 | **11.1** |

**Findings**

- **Least overall time wins everywhere.** It had the lowest average wait for every pattern and traffic level, and the
  shortest long waits too: in a typical run 95% of passengers waited at most 25.6 ticks, against 37.8 for nearest
  car (uniform, heavy).
- **The morning rush flattens the differences.** When almost everyone boards at the lobby, every car runs the same
  loop and there is little to choose. The evening rush is the same traffic reversed, and there the gap is large
  (11.1 vs 15.2 or more): pickups are spread over many floors, so which car stops where matters.
  `scenario2_morning_rush.csv` and `scenario3_evening_rush.csv` show this on a small scale.
- **A smarter estimate can still lose.** At heavy traffic, shortest ETA and ETD trail nearest car (uniform, evening).
  They send each caller to the car that serves them soonest, so one car well-placed for a new passenger piles up stops and delays its other 
  riders. Least overall time counts that delay.
- **The fairness weight barely changes anything.** Raising it from 0 to 5 moved heavy-traffic waits by about a tick.
  Long waits come from the order a car serves its stops and from later requests adding stops ahead, not from
  which car passenger were given.

**View the report:** open [`report/charts.html`](report/charts.html) in a browser.
**Re-run it:** `python3 -m elevator_sim.sweep` (writes `report/data/`; same seeds give the same numbers).
