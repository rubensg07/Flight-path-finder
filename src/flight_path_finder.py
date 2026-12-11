"""
flight_path_finder.py
====================================
Finds shortest flight routes between airports around the world, compares
how much work Dijkstra's algorithm and A* search do on a real network, and
finds the route with the fewest flights with breadth first search.

Airports are the vertices of a weighted, directed graph and airline routes are
the edges. Edge weights are great-circle distances in kilometers computed with
the haversine formula. The same formula is used as the A* heuristic, since the
straight-line distance over the Earth's surface can never be longer than any
real route.

The graph, binary heap, priority queue, queue, Dijkstra and breadth first
search code follow the designs in *Problem Solving with Algorithms and Data
Structures using Python* by Miller and Ranum
(https://runestone.academy/ns/books/published/pythonds/index.html): the
``Vertex`` and ``Graph`` classes from section 8.6, the queue from section
4.12, the binary heap from section 7.10, breadth first search from section
8.9 and Dijkstra's algorithm from section 8.20. A* is not in the book; it is
built from the book's Dijkstra and priority queue.

Data comes from the OpenFlights airports and routes datasets
(https://openflights.org/data.html). The files are downloaded automatically
into a ``data`` folder the first time the program runs.

Run from the command line::

    python src/flight_path_finder.py JFK SIN
    python src/flight_path_finder.py          # runs a few demo routes
    python src/flight_path_finder.py --compare 100 --charts images --maps-dir images

| Author: Ruben Sanchez Gutierrez
| Date: 2026 December 10
"""

import argparse
import csv
import math
import os
import random
import statistics
import sys
import time
import urllib.request
from dataclasses import dataclass, field

EARTH_RADIUS_KM = 6371.0
"""float: Mean radius of the Earth in kilometers."""

OPENFLIGHTS_URL = 'https://raw.githubusercontent.com/jpatokal/openflights/master/data/'
"""str: Base URL the OpenFlights data files are downloaded from."""

DATA_FILES = ('airports.dat', 'routes.dat')
"""tuple of str: OpenFlights files the program needs."""

DEFAULT_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data')
"""str: Folder the data files are stored in (``data/`` at the repository root)."""

DEMO_ROUTES = [('JFK', 'SIN'), ('LAX', 'SYD'), ('DTW', 'NRT'), ('MAD', 'HNL')]
"""list of tuple: Airport pairs used when the program is run with no arguments."""


def haversine(lat1, lon1, lat2, lon2):
    """
    Great-circle distance between two points on the Earth.

    Parameters
    ----------
    lat1 : float
        Latitude of the first point in degrees
    lon1 : float
        Longitude of the first point in degrees
    lat2 : float
        Latitude of the second point in degrees
    lon2 : float
        Longitude of the second point in degrees

    Returns
    -------
    float
        Distance between the two points in kilometers

    Examples
    --------
    >>> round(haversine(40.6413, -73.7781, 51.4700, -0.4543))
    5540
    """
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2)
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def download_data(data_dir=DEFAULT_DATA_DIR):
    """
    Download the OpenFlights data files if they are not already present.

    Parameters
    ----------
    data_dir : str, optional
        Folder to store the files in. Created if it does not exist.

    Returns
    -------
    list of str
        Paths to the downloaded (or already present) files, in the same
        order as :data:`DATA_FILES`
    """
    os.makedirs(data_dir, exist_ok=True)
    paths = []
    for name in DATA_FILES:
        path = os.path.join(data_dir, name)
        if not os.path.exists(path):
            print(f'Downloading {name} from OpenFlights...')
            urllib.request.urlretrieve(OPENFLIGHTS_URL + name, path)
        paths.append(path)
    return paths


# ---------------------------------------------------------------------------
# Graph ADT (book section 8.6), with the extra vertex fields from section 8.9
# ---------------------------------------------------------------------------

class Vertex:
    """
    A vertex in an adjacency-list graph (book section 8.6, Listing 1).

    Besides the book's ``id`` and ``connectedTo``, each vertex has the
    ``dist``, ``pred`` and ``color`` fields that the book's extended Vertex
    uses for breadth first search and Dijkstra's algorithm (sections 8.9 and
    8.20), and an optional ``data`` field to hold airport information.

    Parameters
    ----------
    key : hashable
        Identifier for the vertex, for example an airport code
    data : object, optional
        Extra information to store with the vertex

    Attributes
    ----------
    id : hashable
        Identifier for the vertex
    connectedTo : dict
        Maps each neighboring Vertex to the weight of the edge to it
    dist : float
        Distance from the start vertex found by the last search
    pred : Vertex or None
        Previous vertex on the best path found by the last search
    color : str
        ``'white'``, ``'gray'`` or ``'black'``, used by breadth first search
    data : object
        Extra information stored with the vertex

    Examples
    --------
    >>> a, b = Vertex('A'), Vertex('B')
    >>> a.addNeighbor(b, 7)
    >>> [v.getId() for v in a.getConnections()], a.getWeight(b)
    (['B'], 7)
    """

    def __init__(self, key, data=None):
        """
        Initialize a vertex with no neighbors.

        Parameters
        ----------
        key : hashable
            Identifier for the vertex
        data : object, optional
            Extra information to store with the vertex
        """
        self.id = key
        self.connectedTo = {}
        self.data = data
        self.dist = sys.maxsize
        self.pred = None
        self.color = 'white'

    def addNeighbor(self, nbr, weight=0):
        """
        Add a directed edge from this vertex to ``nbr``.

        Parameters
        ----------
        nbr : Vertex
            Vertex the edge goes to
        weight : float, optional
            Weight of the edge

        Returns
        -------
        None
        """
        self.connectedTo[nbr] = weight

    def __str__(self):
        """
        Text showing the vertex and its neighbors.

        Returns
        -------
        str
            For example ``'A connectedTo: ['B']'``
        """
        return str(self.id) + ' connectedTo: ' + str([x.id for x in self.connectedTo])

    def getConnections(self):
        """
        Vertices this vertex has an edge to.

        Returns
        -------
        dict_keys
            The neighboring Vertex objects
        """
        return self.connectedTo.keys()

    def getId(self):
        """
        Identifier of this vertex.

        Returns
        -------
        hashable
            The key the vertex was created with
        """
        return self.id

    def getWeight(self, nbr):
        """
        Weight of the edge from this vertex to ``nbr``.

        Parameters
        ----------
        nbr : Vertex
            A neighboring vertex

        Returns
        -------
        float
            Weight of the edge
        """
        return self.connectedTo[nbr]

    def setDistance(self, d):
        """
        Set the distance from the start vertex.

        Parameters
        ----------
        d : float
            New distance

        Returns
        -------
        None
        """
        self.dist = d

    def getDistance(self):
        """
        Distance from the start vertex.

        Returns
        -------
        float
            Distance found by the last search, or ``sys.maxsize`` if the
            vertex was not reached
        """
        return self.dist

    def setPred(self, p):
        """
        Set the previous vertex on the best path.

        Parameters
        ----------
        p : Vertex or None
            Predecessor vertex

        Returns
        -------
        None
        """
        self.pred = p

    def getPred(self):
        """
        Previous vertex on the best path.

        Returns
        -------
        Vertex or None
            Predecessor vertex, or None for the start vertex
        """
        return self.pred

    def setColor(self, color):
        """
        Set the search color.

        Parameters
        ----------
        color : str
            ``'white'``, ``'gray'`` or ``'black'``

        Returns
        -------
        None
        """
        self.color = color

    def getColor(self):
        """
        Search color of the vertex.

        Returns
        -------
        str
            ``'white'``, ``'gray'`` or ``'black'``
        """
        return self.color


class Graph:
    """
    Adjacency-list graph (book section 8.6, Listing 2).

    Parameters
    ----------
    None

    Attributes
    ----------
    vertList : dict
        Maps each vertex key to its Vertex object
    numVertices : int
        Number of vertices in the graph

    Examples
    --------
    >>> g = Graph()
    >>> g.addEdge(0, 1, 5)
    >>> g.addEdge(0, 5, 2)
    >>> g.numVertices, sorted(g.getVertices())
    (3, [0, 1, 5])
    >>> 1 in g, 7 in g
    (True, False)
    """

    def __init__(self):
        """
        Initialize an empty graph.
        """
        self.vertList = {}
        self.numVertices = 0

    def addVertex(self, key, data=None):
        """
        Add a vertex to the graph.

        Parameters
        ----------
        key : hashable
            Identifier for the new vertex
        data : object, optional
            Extra information to store with the vertex

        Returns
        -------
        Vertex
            The new vertex
        """
        self.numVertices = self.numVertices + 1
        newVertex = Vertex(key, data)
        self.vertList[key] = newVertex
        return newVertex

    def getVertex(self, n):
        """
        Look up a vertex by key.

        Parameters
        ----------
        n : hashable
            Key of the vertex

        Returns
        -------
        Vertex or None
            The vertex, or None if it is not in the graph
        """
        if n in self.vertList:
            return self.vertList[n]
        else:
            return None

    def __contains__(self, n):
        """
        Support ``key in graph``.

        Parameters
        ----------
        n : hashable
            Key of a vertex

        Returns
        -------
        bool
            True if the graph has a vertex with that key
        """
        return n in self.vertList

    def addEdge(self, f, t, weight=0):
        """
        Add a directed edge, creating either vertex if needed.

        Parameters
        ----------
        f : hashable
            Key of the vertex the edge starts at
        t : hashable
            Key of the vertex the edge ends at
        weight : float, optional
            Weight of the edge

        Returns
        -------
        None
        """
        if f not in self.vertList:
            self.addVertex(f)
        if t not in self.vertList:
            self.addVertex(t)
        self.vertList[f].addNeighbor(self.vertList[t], weight)

    def getVertices(self):
        """
        Keys of all vertices in the graph.

        Returns
        -------
        dict_keys
            The vertex keys
        """
        return self.vertList.keys()

    def __iter__(self):
        """
        Iterate over the Vertex objects in the graph.

        Returns
        -------
        iterator
            Iterator over the Vertex objects
        """
        return iter(self.vertList.values())


# ---------------------------------------------------------------------------
# Binary heap and priority queue (book section 7.10, and the PriorityQueue
# with decreaseKey described in section 8.20)
# ---------------------------------------------------------------------------

class PriorityQueue:
    """
    Min priority queue of ``(priority, vertex)`` pairs with ``decreaseKey``.

    This is the binary heap from book section 7.10 (``heapList`` with an
    unused 0 at index 0, ``percUp``, ``percDown``, ``minChild``,
    ``buildHeap``, ``delMin``), changed as section 8.20 describes for
    Dijkstra's algorithm: it stores ``(priority, vertex)`` tuples, compares
    only the priorities, and adds ``decreaseKey``.

    The book does not print ``decreaseKey``. To find a vertex's place in the
    heap quickly, this version also keeps a ``position`` dictionary that is
    updated on every swap, so ``decreaseKey`` runs in O(log n) instead of
    searching the whole list.

    Parameters
    ----------
    None

    Attributes
    ----------
    heapList : list
        The heap. Index 0 holds an unused placeholder.
    currentSize : int
        Number of items in the heap
    position : dict
        Maps each vertex to its index in ``heapList``

    Examples
    --------
    >>> pq = PriorityQueue()
    >>> pq.buildHeap([(9, 'a'), (6, 'b'), (5, 'c'), (2, 'd'), (3, 'e')])
    >>> pq.decreaseKey('a', 1)
    >>> [pq.delMin() for _ in range(5)]
    ['a', 'd', 'e', 'c', 'b']
    >>> pq.isEmpty()
    True
    """

    def __init__(self):
        """
        Initialize an empty priority queue.
        """
        self.heapList = [(0, None)]
        self.currentSize = 0
        self.position = {}

    def _swap(self, i, j):
        """
        Swap two heap entries and update their positions.

        Parameters
        ----------
        i : int
            Index of the first entry
        j : int
            Index of the second entry

        Returns
        -------
        None
        """
        self.heapList[i], self.heapList[j] = self.heapList[j], self.heapList[i]
        self.position[self.heapList[i][1]] = i
        self.position[self.heapList[j][1]] = j

    def buildHeap(self, alist):
        """
        Build the heap from a list of ``(priority, vertex)`` pairs in O(n).

        Parameters
        ----------
        alist : list of tuple
            ``(priority, vertex)`` pairs

        Returns
        -------
        None
        """
        self.currentSize = len(alist)
        self.heapList = [(0, None)] + alist[:]
        self.position = {item[1]: idx for idx, item in enumerate(self.heapList) if idx > 0}
        i = len(alist) // 2
        while i > 0:
            self.percDown(i)
            i = i - 1

    def percDown(self, i):
        """
        Move the entry at index ``i`` down until the heap order holds.

        Parameters
        ----------
        i : int
            Index of the entry to move

        Returns
        -------
        None
        """
        while (i * 2) <= self.currentSize:
            mc = self.minChild(i)
            if self.heapList[i][0] > self.heapList[mc][0]:
                self._swap(i, mc)
            i = mc

    def minChild(self, i):
        """
        Index of the child of ``i`` with the smaller priority.

        Parameters
        ----------
        i : int
            Index of a parent entry

        Returns
        -------
        int
            Index of the smaller child
        """
        if i * 2 + 1 > self.currentSize:
            return i * 2
        else:
            if self.heapList[i * 2][0] < self.heapList[i * 2 + 1][0]:
                return i * 2
            else:
                return i * 2 + 1

    def percUp(self, i):
        """
        Move the entry at index ``i`` up until the heap order holds.

        Parameters
        ----------
        i : int
            Index of the entry to move

        Returns
        -------
        None
        """
        while i // 2 > 0:
            if self.heapList[i][0] < self.heapList[i // 2][0]:
                self._swap(i, i // 2)
            i = i // 2

    def add(self, k):
        """
        Insert a ``(priority, vertex)`` pair.

        Parameters
        ----------
        k : tuple
            ``(priority, vertex)`` pair

        Returns
        -------
        None
        """
        self.heapList.append(k)
        self.currentSize = self.currentSize + 1
        self.position[k[1]] = self.currentSize
        self.percUp(self.currentSize)

    def delMin(self):
        """
        Remove and return the vertex with the smallest priority.

        Returns
        -------
        object
            The vertex part of the smallest ``(priority, vertex)`` pair
        """
        retval = self.heapList[1][1]
        self._swap(1, self.currentSize)
        self.currentSize = self.currentSize - 1
        self.heapList.pop()
        del self.position[retval]
        self.percDown(1)
        return retval

    def isEmpty(self):
        """
        Whether the queue is empty.

        Returns
        -------
        bool
            True if there are no items left
        """
        return self.currentSize == 0

    def decreaseKey(self, val, amt):
        """
        Lower the priority of a vertex already in the queue.

        Parameters
        ----------
        val : object
            The vertex whose priority changes
        amt : float
            Its new, smaller priority

        Returns
        -------
        None
        """
        i = self.position[val]
        self.heapList[i] = (amt, val)
        self.percUp(i)

    def __contains__(self, vtx):
        """
        Support ``vertex in queue``.

        Parameters
        ----------
        vtx : object
            A vertex

        Returns
        -------
        bool
            True if the vertex is still in the queue
        """
        return vtx in self.position


# ---------------------------------------------------------------------------
# Search results and algorithms
# ---------------------------------------------------------------------------

@dataclass
class RouteResult:
    """
    Result of a shortest-path search.

    Parameters
    ----------
    algorithm : str
        Name of the algorithm that produced the result
    path : list of str
        Airport codes from source to destination. Empty if no route exists.
    distance_km : float
        Total length of the route in kilometers (``math.inf`` if no route)
    explored : list of str
        Airport codes the search expanded (removed from its queue), in order
    seconds : float
        Wall-clock time the search took
    """
    algorithm: str
    path: list = field(default_factory=list)
    distance_km: float = math.inf
    explored: list = field(default_factory=list)
    seconds: float = 0.0

    @property
    def nodes_expanded(self):
        """
        Number of airports the search expanded.

        Returns
        -------
        int
            ``len(explored)``
        """
        return len(self.explored)

    @property
    def legs(self):
        """
        Number of flights in the route.

        Returns
        -------
        int
            ``len(path) - 1``, or 0 if there is no route
        """
        return max(len(self.path) - 1, 0)

    @property
    def found(self):
        """
        Whether a route was found.

        Returns
        -------
        bool
            True if the path is not empty
        """
        return bool(self.path)


def dijkstra(aGraph, start, end=None):
    """
    Dijkstra's shortest-path algorithm (book section 8.20, Listing 1).

    Every vertex starts with distance ``sys.maxsize`` and is put into the
    priority queue with ``buildHeap``. Each step removes the closest vertex
    with ``delMin`` and relaxes its edges, lowering a neighbor's distance
    with ``setDistance``, ``setPred`` and ``decreaseKey`` when a shorter
    path is found.

    Two small additions to the book's version: distances, predecessors and
    colors are reset first so the graph can be searched many times, and if
    ``end`` is given the search stops once ``end`` is removed from the
    queue, because its distance is final at that point.

    Parameters
    ----------
    aGraph : Graph
        Graph to search. Edge weights must not be negative.
    start : Vertex
        Vertex to start from
    end : Vertex, optional
        Stop early once this vertex's distance is final

    Returns
    -------
    list of Vertex
        Vertices removed from the priority queue (expanded), in order

    Examples
    --------
    >>> g = Graph()
    >>> for f, t, w in [('u', 'v', 2), ('u', 'w', 5), ('u', 'x', 1), ('x', 'w', 3),
    ...                 ('x', 'y', 1), ('y', 'w', 1), ('y', 'z', 1), ('w', 'z', 5)]:
    ...     g.addEdge(f, t, w)
    >>> expanded = dijkstra(g, g.getVertex('u'))
    >>> {v.getId(): v.getDistance() for v in g}
    {'u': 0, 'v': 2, 'w': 3, 'x': 1, 'y': 2, 'z': 3}
    >>> [v.getId() for v in traverse(g.getVertex('z'))]
    ['u', 'x', 'y', 'z']
    """
    resetVertices(aGraph)
    pq = PriorityQueue()
    start.setDistance(0)
    pq.buildHeap([(v.getDistance(), v) for v in aGraph])
    expanded = []
    while not pq.isEmpty():
        currentVert = pq.delMin()
        if currentVert.getDistance() == sys.maxsize:
            break  # everything left in the queue is unreachable
        expanded.append(currentVert)
        currentVert.setColor('black')
        if currentVert is end:
            break
        for nextVert in currentVert.getConnections():
            newDist = currentVert.getDistance() + currentVert.getWeight(nextVert)
            if newDist < nextVert.getDistance():
                nextVert.setDistance(newDist)
                nextVert.setPred(currentVert)
                pq.decreaseKey(nextVert, newDist)
    return expanded


def resetVertices(aGraph):
    """
    Prepare every vertex for a new search.

    Sets each distance to ``sys.maxsize``, each predecessor to None and each
    color to ``'white'``, the starting state the book's searches assume.

    Parameters
    ----------
    aGraph : Graph
        Graph whose vertices are reset

    Returns
    -------
    None
    """
    for v in aGraph:
        v.setDistance(sys.maxsize)
        v.setPred(None)
        v.setColor('white')


class Queue:
    """
    First-in, first-out queue (book section 4.12, "Implementing a Queue in
    Python").

    The rear of the queue is position 0 of the list, so ``enqueue`` inserts
    at the front of the list and ``dequeue`` pops from the end, as in the
    book.

    Parameters
    ----------
    None

    Attributes
    ----------
    items : list
        Items in the queue; the item at the end of the list leaves first

    Examples
    --------
    >>> q = Queue()
    >>> q.enqueue('a')
    >>> q.enqueue('b')
    >>> q.dequeue(), q.size(), q.isEmpty()
    ('a', 1, False)
    """

    def __init__(self):
        """
        Initialize an empty queue.
        """
        self.items = []

    def isEmpty(self):
        """
        Whether the queue is empty.

        Returns
        -------
        bool
            True if there are no items
        """
        return self.items == []

    def enqueue(self, item):
        """
        Add an item to the rear of the queue.

        Parameters
        ----------
        item : object
            Item to add

        Returns
        -------
        None
        """
        self.items.insert(0, item)

    def dequeue(self):
        """
        Remove and return the item at the front of the queue.

        Returns
        -------
        object
            The item that has been in the queue the longest
        """
        return self.items.pop()

    def size(self):
        """
        Number of items in the queue.

        Returns
        -------
        int
            Count of items
        """
        return len(self.items)


def bfs(g, start, end=None, shortestTies=False):
    """
    Breadth first search (book section 8.9, Listing 2).

    Finds the path with the fewest edges, ignoring weights. Vertices start
    white, turn gray when discovered and black when fully explored; each
    discovered vertex gets its distance (number of edges from ``start``)
    and predecessor set and is added to a :class:`Queue`.

    Additions to the book's version: vertices are reset first, ``start`` is
    colored gray before the loop (as the book's text describes), and if
    ``end`` is given the search stops once ``end`` is removed from the queue.

    With ``shortestTies=True`` the search also picks, among all paths with
    the fewest edges, the one with the smallest total weight. The book's
    BFS keeps the first predecessor it finds. Here, when a gray vertex
    one level further down is reached again from another vertex on the
    current level, its predecessor is replaced if that path is shorter.
    Because the queue removes a whole level before the next one, every
    vertex's predecessor is final by the time it is removed from the queue.

    Parameters
    ----------
    g : Graph
        Graph to search
    start : Vertex
        Vertex to start from
    end : Vertex, optional
        Stop early once this vertex is removed from the queue
    shortestTies : bool, optional
        Break ties between fewest-edge paths by total edge weight

    Returns
    -------
    list of Vertex
        Vertices removed from the queue (expanded), in order

    Examples
    --------
    >>> g = Graph()
    >>> for f, t in [('fool', 'pool'), ('fool', 'foil'), ('pool', 'poll'),
    ...              ('foil', 'fail'), ('poll', 'pall'), ('fail', 'pall')]:
    ...     g.addEdge(f, t)
    >>> expanded = bfs(g, g.getVertex('fool'))
    >>> g.getVertex('pall').getDistance()
    3
    >>> [v.getId() for v in traverse(g.getVertex('pall'))]
    ['fool', 'pool', 'poll', 'pall']

    Both routes to ``'pall'`` have 3 edges; with ``shortestTies`` the
    lighter one through ``'foil'`` is chosen:

    >>> g = Graph()
    >>> for f, t, w in [('fool', 'pool', 5), ('fool', 'foil', 1), ('pool', 'poll', 5),
    ...                 ('foil', 'fail', 1), ('poll', 'pall', 5), ('fail', 'pall', 1)]:
    ...     g.addEdge(f, t, w)
    >>> expanded = bfs(g, g.getVertex('fool'), shortestTies=True)
    >>> [v.getId() for v in traverse(g.getVertex('pall'))]
    ['fool', 'foil', 'fail', 'pall']
    """
    resetVertices(g)
    start.setDistance(0)
    start.setPred(None)
    start.setColor('gray')
    vertQueue = Queue()
    vertQueue.enqueue(start)
    weight = {start: 0}  # total edge weight of the path found to each vertex
    expanded = []
    while vertQueue.size() > 0:
        currentVert = vertQueue.dequeue()
        expanded.append(currentVert)
        if currentVert is end:
            break
        for nbr in currentVert.getConnections():
            newWeight = weight[currentVert] + currentVert.getWeight(nbr)
            if nbr.getColor() == 'white':
                nbr.setColor('gray')
                nbr.setDistance(currentVert.getDistance() + 1)
                nbr.setPred(currentVert)
                weight[nbr] = newWeight
                vertQueue.enqueue(nbr)
            elif (shortestTies and nbr.getColor() == 'gray'
                  and nbr.getDistance() == currentVert.getDistance() + 1
                  and newWeight < weight[nbr]):
                nbr.setPred(currentVert)
                weight[nbr] = newWeight
        currentVert.setColor('black')
    return expanded


def astar(aGraph, start, end, heuristic):
    """
    A* search: Dijkstra's algorithm guided toward ``end`` by a heuristic.

    A* is not in the book. This version is built from the book's Dijkstra
    and :class:`PriorityQueue`. The only change in idea is the priority:
    instead of the distance from ``start`` (g), a vertex is ordered by
    g + h, where h is the heuristic's estimate of the distance left to
    ``end``. Vertices pulled toward the destination are expanded first, so
    far fewer vertices are expanded before ``end`` is reached.

    Unlike the book's Dijkstra, the queue starts with only ``start``;
    vertices are added with ``add`` when first discovered (colored gray)
    and updated with ``decreaseKey`` if a shorter path is found later.

    The answer is guaranteed to be shortest when the heuristic is
    *consistent*: h(u) <= weight(u, v) + h(v) for every edge, and h(end) = 0.
    The great-circle distance to the destination is consistent for this
    graph because every edge weight is itself a great-circle distance
    (triangle inequality on a sphere). With a consistent heuristic, a
    vertex's distance is final once it is expanded (colored black).

    Parameters
    ----------
    aGraph : Graph
        Graph to search. Edge weights must not be negative.
    start : Vertex
        Vertex to start from
    end : Vertex
        Vertex to find a path to
    heuristic : callable
        Function taking a Vertex and returning an estimate of its distance
        to ``end`` that never overestimates

    Returns
    -------
    list of Vertex
        Vertices removed from the priority queue (expanded), in order

    Examples
    --------
    With a heuristic of 0 everywhere, A* behaves exactly like Dijkstra:

    >>> g = Graph()
    >>> for f, t, w in [('u', 'v', 2), ('u', 'w', 5), ('u', 'x', 1), ('x', 'w', 3),
    ...                 ('x', 'y', 1), ('y', 'w', 1), ('y', 'z', 1), ('w', 'z', 5)]:
    ...     g.addEdge(f, t, w)
    >>> expanded = astar(g, g.getVertex('u'), g.getVertex('z'), lambda v: 0)
    >>> g.getVertex('z').getDistance(), [v.getId() for v in traverse(g.getVertex('z'))]
    (3, ['u', 'x', 'y', 'z'])
    """
    resetVertices(aGraph)
    pq = PriorityQueue()
    start.setDistance(0)
    start.setColor('gray')
    pq.add((heuristic(start), start))
    expanded = []
    while not pq.isEmpty():
        currentVert = pq.delMin()
        expanded.append(currentVert)
        currentVert.setColor('black')
        if currentVert is end:
            break
        for nextVert in currentVert.getConnections():
            if nextVert.getColor() == 'black':
                continue  # distance already final
            newDist = currentVert.getDistance() + currentVert.getWeight(nextVert)
            if newDist < nextVert.getDistance():
                nextVert.setDistance(newDist)
                nextVert.setPred(currentVert)
                priority = newDist + heuristic(nextVert)
                if nextVert in pq:
                    pq.decreaseKey(nextVert, priority)
                else:
                    nextVert.setColor('gray')
                    pq.add((priority, nextVert))
    return expanded


def traverse(y):
    """
    Follow predecessor links back to the start (book section 8.9, Listing 3).

    The book's version prints each vertex; this one returns them in order
    from the start vertex to ``y``.

    Parameters
    ----------
    y : Vertex
        Last vertex of the path

    Returns
    -------
    list of Vertex
        Vertices from the start of the search to ``y``
    """
    path = [y]
    x = y
    while x.getPred():
        x = x.getPred()
        path.append(x)
    path.reverse()
    return path


# ---------------------------------------------------------------------------
# Flight network
# ---------------------------------------------------------------------------

@dataclass
class Airport:
    """
    Information stored in each airport vertex's ``data`` field.

    Parameters
    ----------
    name : str
        Full airport name
    city : str
        City the airport serves
    country : str
        Country the airport is in
    lat : float
        Latitude in degrees
    lon : float
        Longitude in degrees
    """
    name: str
    city: str
    country: str
    lat: float
    lon: float


class FlightGraph(Graph):
    """
    Graph of airports (vertices) and nonstop routes (edges).

    Vertex keys are IATA airport codes, each vertex's ``data`` is an
    :class:`Airport`, and edge weights are great-circle distances in km.

    Parameters
    ----------
    None

    Attributes
    ----------
    vertList : dict
        Maps each airport code to its Vertex
    numVertices : int
        Number of airports in the graph

    Examples
    --------
    >>> g = FlightGraph()
    >>> g.addAirport('JFK', 'John F Kennedy Intl', 'New York', 'United States', 40.6413, -73.7781)
    >>> g.addAirport('LHR', 'Heathrow', 'London', 'United Kingdom', 51.4700, -0.4543)
    >>> g.addRoute('JFK', 'LHR')
    >>> jfk, lhr = g.getVertex('JFK'), g.getVertex('LHR')
    >>> round(jfk.getWeight(lhr))
    5540
    """

    def addAirport(self, code, name, city, country, lat, lon):
        """
        Add an airport vertex.

        Parameters
        ----------
        code : str
            IATA airport code, for example ``'JFK'``
        name : str
            Full airport name
        city : str
            City the airport serves
        country : str
            Country the airport is in
        lat : float
            Latitude in degrees
        lon : float
            Longitude in degrees

        Returns
        -------
        None
        """
        self.addVertex(code, Airport(name, city, country, lat, lon))

    def addRoute(self, src, dst):
        """
        Add a directed route weighted by great-circle distance.

        Both airports must already have been added with
        :meth:`addAirport`. Adding the same route twice (for example,
        flown by two airlines) keeps a single edge.

        Parameters
        ----------
        src : str
            Code of the departure airport
        dst : str
            Code of the arrival airport

        Returns
        -------
        None

        Raises
        ------
        KeyError
            If either airport is not in the graph
        """
        a = self.vertList[src].data
        b = self.vertList[dst].data
        self.addEdge(src, dst, haversine(a.lat, a.lon, b.lat, b.lon))

    def numRoutes(self):
        """
        Number of routes (edges) in the graph.

        Returns
        -------
        int
            Count of directed routes
        """
        return sum(len(v.connectedTo) for v in self)

    def loadAirports(self, path):
        """
        Load airports from an OpenFlights ``airports.dat`` file.

        Airports without an IATA code (``\\N`` in the file) are skipped,
        since routes refer to airports by IATA code.

        Parameters
        ----------
        path : str
            Path to ``airports.dat``

        Returns
        -------
        int
            Number of airports added
        """
        added = 0
        with open(path, encoding='utf-8') as f:
            for row in csv.reader(f):
                # Columns: id, name, city, country, IATA, ICAO, lat, lon, ...
                code = row[4]
                if len(code) != 3 or code == '\\N':
                    continue
                self.addAirport(code, row[1], row[2], row[3], float(row[6]), float(row[7]))
                added += 1
        return added

    def loadRoutes(self, path):
        """
        Load routes from an OpenFlights ``routes.dat`` file.

        Only nonstop routes (0 stops) between airports already in the graph
        are added. Call :meth:`loadAirports` first.

        Parameters
        ----------
        path : str
            Path to ``routes.dat``

        Returns
        -------
        int
            Number of route rows used (before duplicate routes are merged)
        """
        used = 0
        with open(path, encoding='utf-8') as f:
            for row in csv.reader(f):
                # Columns: airline, airline id, src, src id, dst, dst id,
                #          codeshare, stops, equipment
                src, dst, stops = row[2], row[4], row[7]
                if stops != '0' or src == dst or src not in self or dst not in self:
                    continue
                self.addRoute(src, dst)
                used += 1
        return used

    def removeUnservedAirports(self):
        """
        Remove airports that have no routes in or out.

        Many airports in the OpenFlights list (small airfields, closed
        airports) have no scheduled routes. They can never be part of a
        route, so removing them makes the graph smaller.

        Returns
        -------
        int
            Number of airports removed

        Examples
        --------
        >>> g = FlightGraph()
        >>> for code in 'ABC':
        ...     g.addAirport(code, code, code, 'X', 0, 0)
        >>> g.addRoute('A', 'B')
        >>> g.removeUnservedAirports()
        1
        >>> sorted(g.getVertices()), g.numVertices
        (['A', 'B'], 2)
        """
        served = {nbr for v in self for nbr in v.getConnections()}
        served.update(v for v in self if v.connectedTo)
        unserved = [v.getId() for v in self if v not in served]
        for code in unserved:
            del self.vertList[code]
        self.numVertices = len(self.vertList)
        return len(unserved)

    @classmethod
    def fromOpenFlights(cls, data_dir=DEFAULT_DATA_DIR):
        """
        Build a graph from the OpenFlights data, downloading it if needed.

        Parameters
        ----------
        data_dir : str, optional
            Folder that holds (or will hold) ``airports.dat`` and
            ``routes.dat``

        Returns
        -------
        FlightGraph
            Graph of every nonstop route and every airport that has at
            least one route
        """
        airports_path, routes_path = download_data(data_dir)
        graph = cls()
        graph.loadAirports(airports_path)
        graph.loadRoutes(routes_path)
        graph.removeUnservedAirports()
        return graph

    def describe(self, code):
        """
        Human-readable description of an airport.

        Parameters
        ----------
        code : str
            IATA airport code

        Returns
        -------
        str
            For example ``'JFK  John F Kennedy International Airport
            (New York, United States)'``
        """
        a = self.vertList[code].data
        return f'{code}  {a.name} ({a.city}, {a.country})'

    def heuristicTo(self, end):
        """
        Great-circle distance heuristic for A* searches toward ``end``.

        Parameters
        ----------
        end : Vertex
            Destination airport vertex

        Returns
        -------
        callable
            Function taking a Vertex and returning its great-circle
            distance to ``end`` in km
        """
        e = end.data
        return lambda v: haversine(v.data.lat, v.data.lon, e.lat, e.lon)

    def findRoute(self, src, dst, algorithm='dijkstra'):
        """
        Find a route between two airports.

        Parameters
        ----------
        src : str
            Code of the departure airport
        dst : str
            Code of the arrival airport
        algorithm : str, optional
            One of the keys of :data:`ALGORITHMS`:

            * ``'dijkstra'``: shortest total distance, :func:`dijkstra`
            * ``'astar'``: shortest total distance, :func:`astar` with the
              great-circle heuristic
            * ``'bfs'``: fewest flights, and the shortest of those routes,
              :func:`bfs` with ``shortestTies=True``

        Returns
        -------
        RouteResult
            The route, its length in km, and the airports the search
            expanded. ``result.path`` is empty if ``dst`` cannot be reached.

        Raises
        ------
        KeyError
            If either airport is not in the graph
        ValueError
            If ``algorithm`` is not recognized

        Examples
        --------
        >>> g = FlightGraph()
        >>> for code, lat, lon in [('A', 0, 0), ('B', 0, 10), ('C', 0, 20), ('D', 30, 10)]:
        ...     g.addAirport(code, code, code, 'X', lat, lon)
        >>> for s, d in [('A', 'D'), ('D', 'C'), ('A', 'B'), ('B', 'C')]:
        ...     g.addRoute(s, d)
        >>> g.findRoute('A', 'C').path
        ['A', 'B', 'C']
        >>> g.findRoute('A', 'C', 'astar').path
        ['A', 'B', 'C']
        >>> g.findRoute('C', 'A', 'bfs').found
        False
        """
        if algorithm not in ALGORITHMS:
            raise ValueError(f'Unknown algorithm: {algorithm} (choose from {", ".join(ALGORITHMS)})')
        for code in (src, dst):
            if code not in self:
                raise KeyError(f'Unknown airport: {code}')
        start, end = self.getVertex(src), self.getVertex(dst)

        t0 = time.perf_counter()
        if algorithm == 'dijkstra':
            expanded = dijkstra(self, start, end)
        elif algorithm == 'astar':
            expanded = astar(self, start, end, self.heuristicTo(end))
        else:
            expanded = bfs(self, start, end, shortestTies=True)
        seconds = time.perf_counter() - t0

        result = RouteResult(ALGORITHMS[algorithm], explored=[v.getId() for v in expanded],
                             seconds=seconds)
        if end.getPred() is not None or start is end:
            path = traverse(end)
            result.path = [v.getId() for v in path]
            # BFS distances count flights, so add up the leg lengths in km.
            result.distance_km = sum(a.getWeight(b) for a, b in zip(path, path[1:]))
        return result

    def shortestRoute(self, src, dst):
        """
        Shortest route by distance, using :func:`dijkstra`.

        Same as ``findRoute(src, dst, 'dijkstra')``.

        Parameters
        ----------
        src : str
            Code of the departure airport
        dst : str
            Code of the arrival airport

        Returns
        -------
        RouteResult
            See :meth:`findRoute`
        """
        return self.findRoute(src, dst, 'dijkstra')


ALGORITHMS = {'dijkstra': 'Dijkstra', 'astar': 'A*', 'bfs': 'BFS (fewest flights)'}
"""dict: Algorithm keys accepted by :meth:`FlightGraph.findRoute` and their display names."""


def format_route(graph, result):
    """
    Format a route as a text itinerary.

    Parameters
    ----------
    graph : FlightGraph
        Graph the route was found in
    result : RouteResult
        Result returned by :meth:`FlightGraph.findRoute`

    Returns
    -------
    str
        Multi-line itinerary listing each airport, each leg's distance,
        and a summary line

    Examples
    --------
    >>> g = FlightGraph()
    >>> g.addAirport('JFK', 'John F Kennedy Intl', 'New York', 'United States', 40.6413, -73.7781)
    >>> g.addAirport('LHR', 'Heathrow', 'London', 'United Kingdom', 51.4700, -0.4543)
    >>> g.addRoute('JFK', 'LHR')
    >>> print(format_route(g, g.shortestRoute('JFK', 'LHR')))  # doctest: +ELLIPSIS
    Dijkstra: JFK -> LHR
      JFK  John F Kennedy Intl (New York, United States)
         |  5,540 km
      LHR  Heathrow (London, United Kingdom)
      Total: 5,540 km | 1 leg | airports expanded: 2 | ... ms
    """
    if not result.found:
        return f'{result.algorithm}: no route found (airports expanded: {result.nodes_expanded:,})'

    lines = [f'{result.algorithm}: {result.path[0]} -> {result.path[-1]}']
    for i, code in enumerate(result.path):
        lines.append(f'  {graph.describe(code)}')
        if i < len(result.path) - 1:
            leg = graph.getVertex(code).getWeight(graph.getVertex(result.path[i + 1]))
            lines.append(f'     |  {leg:,.0f} km')
    leg_word = 'leg' if result.legs == 1 else 'legs'
    lines.append(f'  Total: {result.distance_km:,.0f} km | {result.legs} {leg_word} | '
                 f'airports expanded: {result.nodes_expanded:,} | '
                 f'{result.seconds * 1000:.1f} ms')
    return '\n'.join(lines)


def format_summary(results, total_airports):
    """
    Format several searches for the same route as a comparison table.

    Parameters
    ----------
    results : list of RouteResult
        Results for the same pair of airports
    total_airports : int
        Number of airports in the graph, used to show the share expanded

    Returns
    -------
    str
        Table with one row per algorithm: distance, legs, airports
        expanded and time
    """
    header = f'  {"Algorithm":<22}{"Distance":>12}{"Legs":>6}{"Airports expanded":>20}{"Time":>12}'
    lines = [header]
    for r in results:
        share = r.nodes_expanded / total_airports * 100
        expanded = f'{r.nodes_expanded:,} ({share:.0f}%)'
        dist = f'{r.distance_km:,.0f} km' if r.found else 'no route'
        lines.append(f'  {r.algorithm:<22}{dist:>12}{r.legs:>6}{expanded:>20}'
                     f'{r.seconds * 1000:>9.1f} ms')
    return '\n'.join(lines)


def compare_algorithms(graph, n=100, seed=0):
    """
    Run Dijkstra and A* on the same random routes.

    Airport pairs are drawn at random until ``n`` pairs that have a route
    are found, so unreachable pairs do not skew the averages.

    Parameters
    ----------
    graph : FlightGraph
        Graph to search
    n : int, optional
        Number of routes to compare
    seed : int, optional
        Random seed, so the same routes are chosen every run

    Returns
    -------
    list of tuple
        One ``(dijkstra_result, astar_result)`` pair of
        :class:`RouteResult` per route
    """
    rng = random.Random(seed)
    codes = sorted(graph.getVertices())
    rows = []
    while len(rows) < n:
        src, dst = rng.sample(codes, 2)
        d = graph.findRoute(src, dst, 'dijkstra')
        if not d.found:
            continue
        rows.append((d, graph.findRoute(src, dst, 'astar')))
    return rows


def format_comparison(rows, total_airports):
    """
    Summarize a Dijkstra vs A* comparison as a text table.

    Parameters
    ----------
    rows : list of tuple
        Output of :func:`compare_algorithms`
    total_airports : int
        Number of airports in the graph

    Returns
    -------
    str
        Mean and median airports expanded and run time for each algorithm,
        how many routes had the same distance, and the average reduction in
        airports expanded with A*
    """
    def stats(values):
        return sum(values) / len(values), statistics.median(values)

    n = len(rows)
    d_exp = stats([d.nodes_expanded for d, _ in rows])
    a_exp = stats([a.nodes_expanded for _, a in rows])
    d_ms = stats([d.seconds * 1000 for d, _ in rows])
    a_ms = stats([a.seconds * 1000 for _, a in rows])
    same = sum(math.isclose(d.distance_km, a.distance_km, rel_tol=1e-9) for d, a in rows)
    fewer = [1 - a.nodes_expanded / d.nodes_expanded for d, a in rows]

    blank = ''
    lines = [
        f'Dijkstra vs A* on {n} random routes ({total_airports:,} airports in the graph)',
        '',
        f'  {blank:<28}{"Dijkstra":>10}{"A*":>10}',
        f'  {"Airports expanded (mean)":<28}{d_exp[0]:>10,.0f}{a_exp[0]:>10,.0f}',
        f'  {"Airports expanded (median)":<28}{d_exp[1]:>10,.0f}{a_exp[1]:>10,.0f}',
        f'  {"Time in ms (mean)":<28}{d_ms[0]:>10.1f}{a_ms[0]:>10.1f}',
        f'  {"Time in ms (median)":<28}{d_ms[1]:>10.1f}{a_ms[1]:>10.1f}',
        '',
        f'  Same shortest distance: {same}/{n} routes',
        f'  A* expanded {sum(fewer) / n:.1%} fewer airports on average '
        f'(best {max(fewer):.1%}, worst {min(fewer):.1%})',
    ]
    return '\n'.join(lines)


def _great_circle_points(lat1, lon1, lat2, lon2, steps=64):
    """
    Points along the great circle between two locations, for drawing.

    Parameters
    ----------
    lat1 : float
        Latitude of the start point in degrees
    lon1 : float
        Longitude of the start point in degrees
    lat2 : float
        Latitude of the end point in degrees
    lon2 : float
        Longitude of the end point in degrees
    steps : int, optional
        Number of segments

    Returns
    -------
    list of list of tuple
        ``(lon, lat)`` points, split into separate pieces wherever the line
        crosses the 180th meridian so it is not drawn across the whole map
    """
    p1, l1, p2, l2 = map(math.radians, (lat1, lon1, lat2, lon2))
    a = (math.cos(p1) * math.cos(l1), math.cos(p1) * math.sin(l1), math.sin(p1))
    b = (math.cos(p2) * math.cos(l2), math.cos(p2) * math.sin(l2), math.sin(p2))
    omega = math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b)))))
    pieces, piece, prev_lon = [], [], None
    for i in range(steps + 1):
        t = i / steps
        if omega < 1e-9:
            x, y, z = a
        else:
            s1 = math.sin((1 - t) * omega) / math.sin(omega)
            s2 = math.sin(t * omega) / math.sin(omega)
            x, y, z = (s1 * u + s2 * v for u, v in zip(a, b))
        lon = math.degrees(math.atan2(y, x))
        lat = math.degrees(math.atan2(z, math.hypot(x, y)))
        if prev_lon is not None and abs(lon - prev_lon) > 180:
            pieces.append(piece)
            piece = []
        piece.append((lon, lat))
        prev_lon = lon
    pieces.append(piece)
    return pieces


def plot_route_map(graph, results, filename):
    """
    Draw world maps of the same route found by different algorithms.

    Each panel shows every airport as a small gray dot (together they
    outline the continents), the airports the algorithm expanded in orange,
    and the route as red great-circle arcs. Requires ``matplotlib``.

    Parameters
    ----------
    graph : FlightGraph
        Graph the routes were found in
    results : list of RouteResult
        Results to draw, one panel each, for example Dijkstra, A* and BFS
        for the same airports
    filename : str
        Image file to write, for example ``'images/JFK-SIN.png'``

    Returns
    -------
    str
        The path the image was written to
    """
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    folder = os.path.dirname(filename)
    if folder:
        os.makedirs(folder, exist_ok=True)

    lons = [v.data.lon for v in graph]
    lats = [v.data.lat for v in graph]
    fig, axes = plt.subplots(len(results), 1, figsize=(12, 5.4 * len(results)), squeeze=False)
    for ax, r in zip(axes[:, 0], results):
        ax.scatter(lons, lats, s=1.5, color='#c8c8c8', linewidths=0, label='Airport')
        explored = [graph.getVertex(c).data for c in r.explored]
        ax.scatter([a.lon for a in explored], [a.lat for a in explored], s=9,
                   color='#f28e2b', linewidths=0, label='Expanded by the search')
        for s, d in zip(r.path, r.path[1:]):
            a, b = graph.getVertex(s).data, graph.getVertex(d).data
            for piece in _great_circle_points(a.lat, a.lon, b.lat, b.lon):
                ax.plot([p[0] for p in piece], [p[1] for p in piece], color='#d62728', linewidth=2)
        for i, code in enumerate(r.path):
            a = graph.getVertex(code).data
            ax.plot(a.lon, a.lat, 'o', color='#d62728',
                    markersize=6 if i in (0, len(r.path) - 1) else 4)
            ax.annotate(code, (a.lon, a.lat), textcoords='offset points', xytext=(4, 4),
                        fontsize=9, fontweight='bold')
        route = ' -> '.join(r.path)
        ax.set_title(f'{r.algorithm}: {route}  |  {r.distance_km:,.0f} km  |  '
                     f'{r.nodes_expanded:,} of {graph.numVertices:,} airports expanded',
                     fontsize=11)
        ax.set_xlim(-180, 180)
        ax.set_ylim(-60, 90)
        ax.set_aspect('equal')
        ax.set_xticks([])
        ax.set_yticks([])
        ax.legend(loc='lower left', fontsize=9, markerscale=4, frameon=False)
    fig.tight_layout()
    fig.savefig(filename, dpi=110)
    plt.close(fig)
    return filename


CHART_COLORS = {'Dijkstra': '#257de0', 'A*': '#f47230'}
"""dict: Color of each algorithm in the comparison charts."""


def _style_chart_axes(ax):
    """
    Give a chart light gridlines and no top or right border.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        Axes to style

    Returns
    -------
    None
    """
    ax.grid(True, color='#e6e6e6', linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    for side in ('left', 'bottom'):
        ax.spines[side].set_color('#9c9c9c')
    ax.tick_params(colors='#555555')
    ax.yaxis.set_major_formatter(lambda y, _: f'{y:,.0f}')


def plot_comparison_charts(rows, total_airports, folder):
    """
    Draw charts of a Dijkstra vs A* comparison.

    Two images are written. Requires ``matplotlib``.

    * ``expanded_per_route.png``: airports expanded by each algorithm on
      every route, with the routes sorted by how many airports Dijkstra
      expanded. A gray line joins the two values for the same route.
    * ``expanded_vs_length.png``: airports expanded compared with the
      length of the shortest route, one dot per route and algorithm.

    Parameters
    ----------
    rows : list of tuple
        Output of :func:`compare_algorithms`
    total_airports : int
        Number of airports in the graph, shown as a reference line
    folder : str
        Folder to write the images to. Created if it does not exist.

    Returns
    -------
    list of str
        Paths of the images written
    """
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    os.makedirs(folder, exist_ok=True)
    n = len(rows)
    paths = []

    # 1. Airports expanded on each route.
    ordered = sorted(rows, key=lambda r: r[0].nodes_expanded, reverse=True)
    xs = list(range(1, n + 1))
    d_vals = [d.nodes_expanded for d, _ in ordered]
    a_vals = [a.nodes_expanded for _, a in ordered]
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.vlines(xs, a_vals, d_vals, color='#d0d0d0', linewidth=1, zorder=1)
    ax.scatter(xs, d_vals, s=30, color=CHART_COLORS['Dijkstra'], edgecolors='white',
               linewidths=0.8, label='Dijkstra', zorder=2)
    ax.scatter(xs, a_vals, s=30, color=CHART_COLORS['A*'], edgecolors='white',
               linewidths=0.8, label='A*', zorder=3)
    ax.axhline(total_airports, color='#9c9c9c', linewidth=1, linestyle='--', zorder=0)
    ax.annotate(f'All {total_airports:,} airports', (n, total_airports), textcoords='offset points',
                xytext=(0, 4), ha='right', fontsize=9, color='#555555')
    _style_chart_axes(ax)
    ax.set_xlim(0, n + 1)
    ax.set_ylim(0, total_airports * 1.08)
    ax.set_xlabel(f'Route (the {n} random routes, sorted by airports Dijkstra expanded)')
    ax.set_ylabel('Airports expanded')
    ax.set_title(f'Airports expanded by Dijkstra and A* on {n} random routes',
                 loc='left', fontsize=12)
    ax.legend(loc='upper right', bbox_to_anchor=(1, 0.93), frameon=False)
    fig.tight_layout()
    path = os.path.join(folder, 'expanded_per_route.png')
    fig.savefig(path, dpi=110)
    plt.close(fig)
    paths.append(path)

    # 2. Airports expanded compared with route length.
    fig, ax = plt.subplots(figsize=(11, 5))
    for name, index in (('Dijkstra', 0), ('A*', 1)):
        ax.scatter([r[index].distance_km for r in rows], [r[index].nodes_expanded for r in rows],
                   s=30, color=CHART_COLORS[name], edgecolors='white', linewidths=0.8,
                   label=name, zorder=2 + index)
    _style_chart_axes(ax)
    ax.xaxis.set_major_formatter(lambda x, _: f'{x:,.0f}')
    ax.set_ylim(0, total_airports * 1.08)
    ax.set_xlabel('Length of the shortest route (km)')
    ax.set_ylabel('Airports expanded')
    ax.set_title('Airports expanded compared with route length', loc='left', fontsize=12)
    ax.legend(loc='center right', frameon=False)
    fig.tight_layout()
    path = os.path.join(folder, 'expanded_vs_length.png')
    fig.savefig(path, dpi=110)
    plt.close(fig)
    paths.append(path)
    return paths


def main():
    """
    Command-line entry point.

    * Two airport codes: prints the Dijkstra itinerary (and the
      fewest-flights itinerary if it differs) and a table comparing
      Dijkstra, A* and BFS on that route.
    * No airport codes: does the same for each route in
      :data:`DEMO_ROUTES`.
    * ``--compare N``: compares Dijkstra and A* on N random routes.
    * ``--charts DIR``: saves charts of the comparison (runs it on 100
      routes if ``--compare`` is not given).
    * ``--map FILE``: saves a map of the Dijkstra, A* and BFS searches for
      the first route.
    * ``--maps-dir DIR``: saves a map like that for every route shown,
      named for example ``JFK-SIN.png``.

    Returns
    -------
    None
    """
    parser = argparse.ArgumentParser(description='Find and compare flight routes between airports.')
    parser.add_argument('src', nargs='?', help='departure airport IATA code, e.g. JFK')
    parser.add_argument('dst', nargs='?', help='arrival airport IATA code, e.g. SIN')
    parser.add_argument('--compare', type=int, metavar='N',
                        help='compare Dijkstra and A* on N random routes')
    parser.add_argument('--charts', metavar='DIR',
                        help='save charts of the Dijkstra vs A* comparison to DIR')
    parser.add_argument('--map', metavar='FILE',
                        help='save a map of the Dijkstra, A* and BFS searches (first route only)')
    parser.add_argument('--maps-dir', metavar='DIR',
                        help='save a map of the searches for every route shown to DIR')
    parser.add_argument('--data-dir', default=DEFAULT_DATA_DIR, help='folder for the OpenFlights files')
    args = parser.parse_args()
    if bool(args.src) != bool(args.dst):
        parser.error('give both a departure and an arrival airport, or neither')
    if args.charts and not args.compare:
        args.compare = 100

    # Airport names contain accents (e.g. Madrid-Barajas); print them correctly
    # even when the Windows console defaults to a non-UTF-8 code page.
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')

    graph = FlightGraph.fromOpenFlights(args.data_dir)
    print(f'Loaded {graph.numVertices:,} airports and {graph.numRoutes():,} routes\n')

    if args.compare:
        rows = compare_algorithms(graph, args.compare)
        print(format_comparison(rows, graph.numVertices))
        print()
        if args.charts:
            for saved in plot_comparison_charts(rows, graph.numVertices, args.charts):
                print(f'Chart saved to {saved}')
            print()
        if not args.src and not args.map and not args.maps_dir:
            return

    pairs = [(args.src.upper(), args.dst.upper())] if args.src else DEMO_ROUTES
    for i, (src, dst) in enumerate(pairs):
        try:
            results = [graph.findRoute(src, dst, alg) for alg in ALGORITHMS]
        except KeyError as err:
            print(f'Error: {err.args[0]}\n')
            continue
        dijkstra_result, astar_result, bfs_result = results
        print(format_route(graph, dijkstra_result))
        if bfs_result.found and bfs_result.path != dijkstra_result.path:
            print()
            print(format_route(graph, bfs_result))
        print()
        print(format_summary(results, graph.numVertices))
        print()
        if not dijkstra_result.found:
            continue
        maps = []
        if args.map and i == 0:
            maps.append(args.map)
        if args.maps_dir:
            maps.append(os.path.join(args.maps_dir, f'{src}-{dst}.png'))
        for filename in maps:
            saved = plot_route_map(graph, results, filename)
            print(f'Map saved to {saved}\n')


if __name__ == '__main__':
    main()
