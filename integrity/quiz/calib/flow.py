"""A small, deterministic unit max-flow, used so that a seeded draw cannot dead-end where a feasible one exists.

Nodes are any hashable labels. Neighbours are visited in insertion order, so a draw is reproducible.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Hashable

SOURCE, SINK = ("source",), ("sink",)


class Flow:
    def __init__(self) -> None:
        self.cap: dict[Hashable, dict[Hashable, int]] = {}

    def add(self, u: Hashable, v: Hashable, capacity: int) -> None:
        """Add the edge u -> v once; adding it again is a bug in the caller (it would silently raise the cap)."""
        self.cap.setdefault(u, {})
        self.cap.setdefault(v, {})
        if v in self.cap[u] and (self.cap[u][v] or self.cap[v][u]):
            raise ValueError(f"edge {u!r} -> {v!r} added twice")
        self.cap[u][v] = capacity
        self.cap[v].setdefault(u, 0)

    def raise_cap(self, u: Hashable, v: Hashable, extra: int) -> None:
        self.cap[u][v] += extra

    def used(self, u: Hashable, v: Hashable) -> bool:
        """True when the unit edge u -> v carries flow (its residual capacity is spent)."""
        return self.cap[u][v] == 0 and self.cap[v][u] > 0

    def augment_via(self, group: Hashable, node: Hashable) -> bool:
        """Push one unit SOURCE -> group -> node -> ... -> SINK. Paths never pass through SOURCE, so the
        flow already given to other groups never moves; only the items inside them can be rerouted."""
        if self.cap[SOURCE].get(group, 0) <= 0 or self.cap[group].get(node, 0) <= 0:
            return False
        parent = self._path(node)
        if parent is None:
            return False
        for u, v in [(SOURCE, group), (group, node), *_edges(parent, node)]:
            self.cap[u][v] -= 1
            self.cap[v][u] += 1
        return True

    def _path(self, start: Hashable) -> dict[Hashable, Hashable] | None:
        parent: dict[Hashable, Hashable] = {start: start}
        queue = deque([start])
        while queue:
            u = queue.popleft()
            for v, c in self.cap[u].items():
                if c > 0 and v not in parent and v != SOURCE:
                    parent[v] = u
                    if v == SINK:
                        return parent
                    queue.append(v)
        return None


def _edges(parent: dict[Hashable, Hashable], start: Hashable) -> list[tuple[Hashable, Hashable]]:
    path, v = [], SINK
    while v != start:
        path.append((parent[v], v))
        v = parent[v]
    return path[::-1]
