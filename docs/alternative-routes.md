# Evaluating alternative routes

The plugin offers up to two other ways to make a trip. `alternativesReport` finds them for every trip
of a suite, and `scripts/alternatives_score.py` scores them, so a change to how they are chosen can be
judged on thousands of trips instead of a few.

```bash
./gradlew alternativesReport -PshortestPathDir=<plugin> -PalternativesOut=build/before.jsonl
# change the plugin
./gradlew alternativesReport -PshortestPathDir=<plugin> -PalternativesOut=build/after.jsonl
python3 scripts/alternatives_score.py build/after.jsonl --before build/before.jsonl --list changed
```

The default is the canonical suite's `standard` tier (540 trips, about 20 seconds). Use
`-PalternativesTier=full,sailing` for all 3,203 trips, with `-PalternativesThreads=20` on a machine
with the cores for it. Times are only comparable between runs with `-PalternativesThreads=1`.

## What is scored

| Score | Meaning |
|---|---|
| choice | Trips offered at least one alternative |
| missed | Trips with room for another alternative where a good one exists |
| beaten | Trips whose quickest alternative is slower than another good way |
| pointless | Alternatives slower than a route using no journeys but their own |
| same name | Alternatives that read the same as another route of the trip |

More choice is only better while the other four stay low. `--list <score>` prints the trips behind a
score, `--by category` or `--by profile` splits the scores.

"Another way" comes from `OtherWayOracle`, which asks the same search different questions: the best
route avoiding each place the fastest route travels to, then all of them, then everything offered. A
good one costs at most 25% or 20 ticks more than the fastest; the scorer keeps that limit itself, so
changing the plugin's limit does not change what it is judged against.

## What it does not cover

- Trips that start or end at sea have their routes recorded, but not judged as missed, beaten or pointless.
- The oracle tries a fixed set of questions, so `missed` and `beaten` are lower bounds.
- It uses the plugin's own search and its idea of a journey, so it cannot find faults in those.
- Whether a player would want a route is not scored; read some with `--list`.
