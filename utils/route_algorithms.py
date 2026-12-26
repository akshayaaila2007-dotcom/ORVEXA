"""Pure-Python route-ordering algorithms working on a distance (or duration) matrix.

The matrix comes from ``services.maps_service`` (real road routing when available,
otherwise a clearly-flagged estimate).  Open paths are used (no return to the start)
unless ``return_to_start`` is True.
"""
from __future__ import annotations

from itertools import permutations


def path_cost(order: list[int], matrix: list[list[float]], return_to_start: bool = False) -> float:
    cost = sum(matrix[a][b] for a, b in zip(order, order[1:]))
    if return_to_start and len(order) > 1:
        cost += matrix[order[-1]][order[0]]
    return cost


def nearest_neighbour(matrix: list[list[float]], start: int = 0) -> list[int]:
    """Greedy: always go to the closest unvisited stop."""
    n = len(matrix)
    order, left = [start], set(range(n)) - {start}
    while left:
        cur = order[-1]
        nxt = min(left, key=lambda j: (matrix[cur][j], j))
        order.append(nxt)
        left.remove(nxt)
    return order


def two_opt(order: list[int], matrix: list[list[float]], return_to_start: bool = False,
            fixed_start: bool = True, max_passes: int = 50) -> list[int]:
    """Improve a route by reversing segments while that shortens it (removes backtracking)."""
    best = list(order)
    lo = 1 if fixed_start else 0
    for _ in range(max_passes):
        improved = False
        for i in range(lo, len(best) - 1):
            for j in range(i + 1, len(best)):
                cand = best[:i] + best[i : j + 1][::-1] + best[j + 1 :]
                if path_cost(cand, matrix, return_to_start) < path_cost(best, matrix, return_to_start) - 1e-9:
                    best, improved = cand, True
        if not improved:
            break
    return best


def brute_force(matrix: list[list[float]], start: int | None = 0, return_to_start: bool = False) -> list[int]:
    """Exact optimum - only used for small inputs (<= 8 stops)."""
    n = len(matrix)
    starts = [start] if start is not None else list(range(n))
    best, best_cost = None, float("inf")
    for s in starts:
        rest = [i for i in range(n) if i != s]
        for perm in permutations(rest):
            order = [s, *perm]
            cost = path_cost(order, matrix, return_to_start)
            if cost < best_cost - 1e-9:
                best, best_cost = order, cost
    return best or list(range(n))


def optimise_route(matrix: list[list[float]], original: list[int] | None = None, start: int | None = 0,
                   return_to_start: bool = False) -> dict:
    """Compare original order vs Nearest Neighbour vs NN+2-opt (vs exact for tiny inputs).

    ``start=None`` lets the algorithm choose any starting stop.
    Returns the best order plus every alternative so the UI can show a comparison.
    """
    n = len(matrix)
    original = list(original) if original is not None else list(range(n))
    if n <= 2:
        return {"best": original, "best_name": "Original", "alternatives": {"Original": {"order": original, "cost": path_cost(original, matrix, return_to_start)}}, "original_cost": path_cost(original, matrix, return_to_start), "best_cost": path_cost(original, matrix, return_to_start), "improvement_pct": 0.0}
    starts = [start] if start is not None else list(range(n))
    fixed = start is not None
    alts: dict[str, dict] = {"Original": {"order": original}}
    nn_best = min((nearest_neighbour(matrix, s) for s in starts), key=lambda o: path_cost(o, matrix, return_to_start))
    alts["Nearest neighbour"] = {"order": nn_best}
    two = min((two_opt(nearest_neighbour(matrix, s), matrix, return_to_start, fixed_start=fixed) for s in starts),
              key=lambda o: path_cost(o, matrix, return_to_start))
    alts["NN + 2-opt"] = {"order": two}
    if n <= 8:
        alts["Exact (brute force)"] = {"order": brute_force(matrix, start, return_to_start)}
    for info in alts.values():
        info["cost"] = round(path_cost(info["order"], matrix, return_to_start), 3)
    best_name = min((k for k in alts if k != "Original"), key=lambda k: alts[k]["cost"])
    orig_cost = alts["Original"]["cost"]
    # Never return something worse than what the user already had.
    if alts[best_name]["cost"] >= orig_cost:
        best_name = "Original"
    best_cost = alts[best_name]["cost"]
    improvement = (orig_cost - best_cost) / orig_cost * 100 if orig_cost > 0 else 0.0
    return {"best": alts[best_name]["order"], "best_name": best_name, "alternatives": alts,
            "original_cost": orig_cost, "best_cost": best_cost, "improvement_pct": round(improvement, 1)}
