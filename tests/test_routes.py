import unittest
from unittest import mock

import requests

from tests.fake_services import FakeResponse, NetworkMockCase
from services import maps_service
from utils.helpers import haversine_km
from utils.route_algorithms import brute_force, nearest_neighbour, optimise_route, path_cost, two_opt

# 4 points on a line: 0 - 1 - 2 - 3  (distance = index gap)
LINE = [[abs(i - j) for j in range(4)] for i in range(4)]


class AlgorithmTests(unittest.TestCase):
    def test_nearest_neighbour_on_line(self):
        self.assertEqual(nearest_neighbour(LINE, 0), [0, 1, 2, 3])

    def test_optimise_removes_backtracking(self):
        bad = [0, 3, 1, 2]
        res = optimise_route(LINE, bad, start=0)
        self.assertEqual(path_cost(res["best"], LINE), 3)
        self.assertGreaterEqual(res["improvement_pct"], 50)
        self.assertEqual(res["best"][0], 0)

    def test_never_worse_than_original(self):
        res = optimise_route(LINE, [0, 1, 2, 3], start=0)
        self.assertEqual(res["best_name"], "Original")
        self.assertEqual(res["improvement_pct"], 0.0)

    def test_two_opt_and_brute_force_agree_on_small_input(self):
        m = [[0, 2, 9, 10], [2, 0, 6, 4], [9, 6, 0, 8], [10, 4, 8, 0]]
        exact = path_cost(brute_force(m, 0), m)
        self.assertLessEqual(exact, path_cost(two_opt(nearest_neighbour(m, 0), m), m))
        self.assertEqual(path_cost(optimise_route(m, [0, 1, 2, 3], start=0)["best"], m), exact)

    def test_free_start_and_return_trip(self):
        free = optimise_route(LINE, [1, 3, 0, 2], start=None)
        self.assertEqual(path_cost(free["best"], LINE), 3)
        loop = optimise_route(LINE, [0, 1, 2, 3], start=0, return_to_start=True)
        self.assertEqual(loop["best_cost"], 6)

    def test_tiny_inputs(self):
        self.assertEqual(optimise_route([[0]], [0])["best"], [0])
        self.assertEqual(optimise_route([[0, 5], [5, 0]], [0, 1])["improvement_pct"], 0.0)

    def test_haversine_not_road_distance(self):
        d = haversine_km(17.385, 78.4867, 15.4909, 73.8278)
        self.assertAlmostEqual(d, 520, delta=25)


class RoutingServiceTests(NetworkMockCase):
    COORDS = [(15.50, 73.80), (15.55, 73.85), (15.45, 73.75)]

    def test_osrm_matrix_is_real_not_estimate(self):
        m = maps_service.get_distance_matrix(self.COORDS)
        self.assertEqual(m["source"], "OSRM public demo server")
        self.assertFalse(m["is_estimate"])
        self.assertEqual(len(m["distances_km"]), 3)

    def test_fallback_is_flagged_estimate_and_uses_road_factor(self):
        with mock.patch("services.http_client.requests.request", side_effect=requests.ConnectionError()):
            m = maps_service.get_distance_matrix(self.COORDS)
        self.assertTrue(m["is_estimate"])
        self.assertIn("Estimate", m["source"])
        straight = haversine_km(*self.COORDS[0], *self.COORDS[1])
        self.assertAlmostEqual(m["distances_km"][0][1], straight * 1.35, delta=0.05)
        self.assertTrue(any("ESTIMATE" in w for w in m["warnings"]))

    def test_non_driving_without_service_falls_back(self):
        m = maps_service.get_distance_matrix(self.COORDS, "walking")
        self.assertTrue(m["is_estimate"])

    def test_ors_used_when_key_configured(self):
        n = 3
        payload = {"distances": [[0 if i == j else 1000 * (i + j + 1) for j in range(n)] for i in range(n)],
                   "durations": [[0 if i == j else 60 * (i + j + 1) for j in range(n)] for i in range(n)]}
        with mock.patch.dict("os.environ", {"ORS_API_KEY": "k"}), \
                mock.patch("services.http_client.requests.request", return_value=FakeResponse(payload)) as req:
            m = maps_service.get_distance_matrix(self.COORDS)
        self.assertEqual(m["source"], "OpenRouteService")
        self.assertEqual(m["distances_km"][0][1], 2.0)
        self.assertEqual(req.call_args.kwargs["headers"]["Authorization"], "k")

    def test_invalid_coordinates_rejected(self):
        with self.assertRaises(ValueError):
            maps_service.get_distance_matrix([(95, 10), (10, 10)])

    def test_geometry_fallback_straight_lines(self):
        with mock.patch("services.http_client.requests.request", side_effect=requests.ConnectionError()):
            g = maps_service.get_route_geometry(self.COORDS)
        self.assertTrue(g["is_estimate"])
        self.assertEqual(g["points"], self.COORDS)


if __name__ == "__main__":
    unittest.main()
