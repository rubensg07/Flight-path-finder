# ✈️ Flight Path Finder

[![Docs](https://github.com/rubensg07/Flight-path-finder/actions/workflows/docs.yml/badge.svg)](https://github.com/rubensg07/Flight-path-finder/actions/workflows/docs.yml)

**📖 Documentation:** https://rubensg07.github.io/Flight-path-finder/

Flight Path Finder models the world's airline network as a graph and finds the
shortest route between any two airports. It compares **Dijkstra's algorithm**
with **A\* search** to show how much less work A\* does when it is guided by a
good heuristic.

> CSCI 310 (Data Structures & Algorithms) final project by Ruben Sanchez Gutierrez.

## The problem

- **Nodes:** 3,257 airports that have at least one scheduled route
- **Edges:** 37,041 directed nonstop routes (routes flown by several airlines count once)
- **Weights:** great-circle distance in km, computed with the haversine formula

Both algorithms find the same shortest route. A\* uses the straight-line
distance to the destination as a heuristic. That distance can never be longer
than any real route, so A\* still finds the optimal path while exploring far
fewer airports. Breadth first search (BFS) finds the route with the fewest
flights, and among the routes with that many flights it picks the shortest one.

## Algorithms

All data structures and searches are written from scratch following
[Problem Solving with Algorithms and Data Structures using Python](https://runestone.academy/ns/books/published/pythonds/index.html):

| Piece | Book section | Notes |
| ----- | ------------ | ----- |
| `Vertex`, `Graph` | 8.6 | plus the `dist`, `pred`, `color` fields from 8.9 |
| `PriorityQueue` (binary heap) | 7.10, 8.20 | with `decreaseKey`, using a position dictionary |
| `Queue` | 4.12 | |
| `dijkstra` | 8.20 | stops early once the destination is final |
| `bfs` | 8.9 | the start is colored gray; optional tie-break by distance |
| `astar` | not in the book | Dijkstra with priority = distance so far + great-circle distance to the destination |
| `traverse` | 8.9 | returns the path instead of printing it |

**Fewest flights, then shortest.** The book's BFS keeps the first route it
finds to each airport. With `shortestTies=True`, when an airport that is
already discovered one level further down is reached again from another
airport on the current level, its predecessor is replaced if that route is
shorter. The queue removes a whole level before the next one starts, so the
predecessor is final by the time an airport leaves the queue.

## Example output

```
$ python src/flight_path_finder.py MAD HNL
Loaded 3,257 airports and 37,041 routes

Dijkstra: MAD -> HNL
  MAD  Adolfo Suárez Madrid–Barajas Airport (Madrid, Spain)
     |  1,215 km
  BRS  Bristol Airport (Bristol, United Kingdom)
     |  1,817 km
  KEF  Keflavik International Airport (Keflavik, Iceland)
     |  4,922 km
  YEG  Edmonton International Airport (Edmonton, Canada)
     |  809 km
  YVR  Vancouver International Airport (Vancouver, Canada)
     |  4,354 km
  HNL  Daniel K Inouye International Airport (Honolulu, United States)
  Total: 13,117 km | 5 legs | airports expanded: 2,896 | 44.4 ms

BFS (fewest flights): MAD -> HNL
  MAD  Adolfo Suárez Madrid–Barajas Airport (Madrid, Spain)
     |  9,387 km
  LAX  Los Angeles International Airport (Los Angeles, United States)
     |  4,108 km
  HNL  Daniel K Inouye International Airport (Honolulu, United States)
  Total: 13,495 km | 2 legs | airports expanded: 400 | 6.9 ms

  Algorithm                 Distance  Legs   Airports expanded        Time
  Dijkstra                 13,117 km     5         2,896 (89%)     44.4 ms
  A*                       13,117 km     5             88 (3%)      2.9 ms
  BFS (fewest flights)     13,495 km     2           400 (12%)      6.9 ms
```

Dijkstra minimizes total distance only, so it takes 5 flights to save
378 km. BFS finds a 2-flight route through Los Angeles. A\* finds the same
route as Dijkstra but expands 88 airports instead of 2,896.

## Results

### Dijkstra vs A\* on 100 random routes

```
$ python src/flight_path_finder.py --compare 100 --charts images
Dijkstra vs A* on 100 random routes (3,257 airports in the graph)

                                Dijkstra        A*
  Airports expanded (mean)         1,739       258
  Airports expanded (median)       1,740       122
  Time in ms (mean)                 20.9       4.7
  Time in ms (median)               22.0       2.8

  Same shortest distance: 100/100 routes
  A* expanded 86.5% fewer airports on average (best 99.8%, worst 48.0%)
```

A\* always found the same shortest distance as Dijkstra while expanding
86.5% fewer airports on average. Times change from run to run, but A\* is
about four to five times faster.

![Airports expanded by Dijkstra and A* on each of the 100 routes](images/expanded_per_route.png)

![Airports expanded compared with route length](images/expanded_vs_length.png)

Dijkstra expands every airport closer to the start than the destination, so
the longer the route, the more of the world it searches. A\* stays close to
the line toward the destination; it expands the most airports when the best
route has to detour away from that line.

### Demo routes

| Route | Algorithm | Distance | Flights | Airports expanded |
| ----- | --------- | -------: | ------: | ----------------: |
| JFK -> SIN | Dijkstra | 15,469 km | 2 | 2,992 (92%) |
| | A\* | 15,469 km | 2 | 35 (1%) |
| | BFS (fewest flights) | 15,469 km | 2 | 291 (9%) |
| LAX -> SYD | Dijkstra | 12,061 km | 1 | 2,323 (71%) |
| | A\* | 12,061 km | 1 | 2 (0%) |
| | BFS (fewest flights) | 12,061 km | 1 | 64 (2%) |
| DTW -> NRT | Dijkstra | 10,272 km | 1 | 2,004 (62%) |
| | A\* | 10,272 km | 1 | 2 (0%) |
| | BFS (fewest flights) | 10,272 km | 1 | 100 (3%) |
| MAD -> HNL | Dijkstra | 13,117 km | 5 | 2,896 (89%) |
| | A\* | 13,117 km | 5 | 88 (3%) |
| | BFS (fewest flights) | 13,495 km | 2 | 400 (12%) |

Before the tie-break was added, BFS returned JFK -> AUH -> SIN (16,917 km)
and MAD -> DFW -> HNL (14,055 km). It now returns the shortest of the
fewest-flights routes: JFK -> PEK -> SIN and MAD -> LAX -> HNL.

### Maps

Orange dots are the airports each search expanded; gray dots are all other
airports. Maps for every demo route are in [`images/`](images).

**JFK -> SIN**

![Dijkstra, A* and BFS searches from JFK to SIN](images/JFK-SIN.png)

**MAD -> HNL**

![Dijkstra, A* and BFS searches from MAD to HNL](images/MAD-HNL.png)

### Verification

Dijkstra, A\* and BFS were checked against `networkx` on random airport pairs
that have a route: every Dijkstra and A\* distance matched the true shortest
distance, and every BFS route had the minimum number of flights and the
shortest distance among those routes. The doctests in the source cover the
graph, priority queue, queue and all three searches:

```bash
python -m doctest src/flight_path_finder.py
```

## Data

[OpenFlights](https://openflights.org/data.html): `airports.dat` and `routes.dat`.
The files are downloaded automatically into `data/` the first time the
program runs. The route data dates from 2014, so some routes no longer exist.

## Tech stack

| Purpose        | Library                         |
| -------------- | ------------------------------- |
| Data loading   | Python `csv`, `urllib`          |
| Graph & search | `Vertex`, `Graph`, `PriorityQueue`, `Queue`, `dijkstra`, `bfs` and `astar` written from scratch following [Problem Solving with Algorithms and Data Structures using Python](https://runestone.academy/ns/books/published/pythonds/index.html) (sections 4.12, 7.10, 8.6, 8.9, 8.20) |
| Verification   | `networkx`                      |
| Maps & charts  | `matplotlib`                    |
| Documentation  | Sphinx, published to GitHub Pages |

## Getting started

```bash
uv venv .venv --python 3.12
source .venv/Scripts/activate   # Windows Git Bash; use .venv\Scripts\activate in PowerShell
uv pip install sphinx matplotlib
python src/flight_path_finder.py           # demo routes
python src/flight_path_finder.py JFK SIN   # any two IATA airport codes
```

Options:

| Option | What it does |
| ------ | ------------ |
| `--compare N` | compare Dijkstra and A\* on N random routes |
| `--charts DIR` | save the comparison charts to DIR (uses 100 routes if `--compare` is not given) |
| `--map FILE` | save a map of the Dijkstra, A\* and BFS searches for the route |
| `--maps-dir DIR` | save a map for every route shown, e.g. `DIR/JFK-SIN.png` |
| `--data-dir DIR` | folder for the OpenFlights files |

The images in this README were made with:

```bash
python src/flight_path_finder.py --compare 100 --charts images --maps-dir images
```

`matplotlib` is only needed for `--charts`, `--map` and `--maps-dir`.

Build the docs locally:

```bash
cd docs
sphinx-build -M html . _build
```

## Roadmap

- [x] Project setup, Sphinx docs, automatic GitHub Pages deployment
- [x] **Progress report 1:** load OpenFlights data into the graph, Dijkstra, text output
- [x] **Progress report 2:** A\* and BFS, comparison over 100 random airport pairs, first map
- [x] **Final:** charts of airports expanded, maps with the BFS route for every demo route, fewest-flights search picks the shortest route, results in this README

## How AI was used

This project used [Claude] for:

- Brainstorming project ideas and choosing a repository name
- Find the data for the flights
- Structure the README.md
- Committing and pushing to Github



