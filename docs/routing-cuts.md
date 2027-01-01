# Routing cut parameters

`RoutingCutsGenerator.DEFAULT_PARAMETERS` decides how KaHIP splits large walking
areas into routing components. The values were picked by measurement: the cuts
never change which route is found, only how long the search takes.

## What we optimise for

The goal is the lowest average search time on the `standard` benchmark suite
(540 searches), without making the slowest 1% worse.

The search is guided by an estimate of the remaining distance, worked out from
the *sites* of each component: transport ends, banks and the ends of cuts (see
the plugin's
[astar-heuristic.md](https://github.com/Skretzo/shortest-path/blob/master/docs/astar-heuristic.md)).
That pulls the cuts in two directions:

- **Smaller components give a better estimate.** Inside a component the estimate
  ignores walls. Components with at most 256 sites (`ExactWalks.MAX_SITES`) also
  get exact walking distances between their sites; larger ones do not.
- **Every cut adds sites.** Each cut edge can add a site at both ends, which
  makes every search do more preparation.

So a good cut is a narrow one: it makes components smaller while adding few
sites. More components are only better when they come cheaply.

## The values

| Parameter | Value | Why |
|---|---|---|
| Maximum component size | 20,000 tiles | 10,000 and below add too many sites, 40,000 and above leave components too big. With imbalance 80, 30,000 was about 1% faster, which is within the spread between seeds. |
| Minimum child size | 500 tiles | Stops splits that only shave off a sliver. Anything from 100 to 2,500 gave the same number of cuts and components. |
| Maximum separator size | 32 tiles | 16 and below reject useful splits and leave a component of 291,240 tiles. 64 and above accept wide cuts that add too many sites. |
| Imbalance | 80% | Lets KaHIP take a narrow cut even when the two sides differ a lot in size. 95 goes too far and more than doubles the number of cuts. |
| Seed | 42 | Arbitrary. It is fixed so that the output can be reproduced. |
| Mode | `strong` | KaHIP's thorough mode. The cuts are made offline, so quality matters more than time. Other modes have not been compared. |

## Measurements

Each setting was run twice on the `standard` suite on 31 December 2026, changing
one parameter at a time from `20000 500 32 40 42 strong`. Times are in
milliseconds; "slowest 1%" is where the slowest 1% of searches start. Route
costs were identical in every run.

| Setting | Average | Slowest 1% | Sites | Largest component |
|---|---|---|---|---|
| Imbalance 10 | 12.8 | 33 | 10,573 | 222,975 |
| Imbalance 20 | 12.7 | 32 | 10,449 | 222,975 |
| Imbalance 40 (old value) | 12.7 | 32 | 10,513 | 203,648 |
| Imbalance 60 | 12.3 | 31 | 10,653 | 172,080 |
| **Imbalance 80** | **12.1** | **25** | 11,081 | 153,930 |
| Imbalance 95 | 13.0 | 21 | 13,521 | 139,268 |
| Maximum size 5,000 | 15.8 | 34 | 17,093 | 203,648 |
| Maximum size 10,000 | 13.7 | 33 | 12,874 | 203,648 |
| Maximum size 40,000 | 13.1 | 33 | 9,823 | 203,648 |
| Maximum size 80,000 | 14.7 | 35 | 9,312 | 203,648 |
| Separator 8 | 16.8 | 61 | 9,202 | 291,240 |
| Separator 16 | 16.3 | 61 | 9,463 | 291,240 |
| Separator 24 | 12.3 | 32 | 10,057 | 203,648 |
| Separator 64 | 13.0 | 33 | 11,376 | 203,648 |
| Separator 128 | 15.3 | 22 | 14,700 | 19,823 |

The seed alone can move the average by up to 4%, so imbalance was checked with
several seeds:

| Imbalance | Seeds | Average | Slowest 1% |
|---|---|---|---|
| 40 | 7 | 12.2 to 12.8 | 24 to 33 |
| 60 | 4 | 12.2 to 12.4 | 24 to 32 |
| 80 | 5 | 12.0 to 12.2 | 24 to 25 |

At 40, one seed in seven matched imbalance 80. At 80, all five did, so the
result no longer depends on a lucky seed.

With imbalance 80, a maximum separator of 24 was also no different from 32.

These runs used a slightly older collision map than the plugin now ships.
Repeating 40 against 80 on the shipped map gave the same result: 12.6 to 12.1 ms
on average, and 32 to 25 ms for the slowest 1%. See
[Skretzo/shortest-path#1134](https://github.com/Skretzo/shortest-path/pull/1134)
for a map of the components before and after.

## Changing them

Change one value, run `routingCuts` and `routingComponents` (see the
[README](../README.md)), and compare the `standard` suite before and after. Try
several seeds: a gain of a few percent from one seed may be luck.
