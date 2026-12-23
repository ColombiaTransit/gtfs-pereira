import csv
import math
import sys
import unittest
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_gtfs as b


def dist(a, c):
    return math.hypot((a[0] - c[0]) * 110580, (a[1] - c[1]) * 110930)


class FeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = b.build(date(2026, 12, 23))
        cls.stops = {s["stop_id"]: (float(s["stop_lat"]), float(s["stop_lon"])) for s in cls.t["stops"]}
        cls.source = {r["stop_id"]: r["source"] for r in b.read("stops")}
        cls.kind = {r["route_id"]: r["kind"] for r in b.read("routes")}
        cls.lines, cls.patterns, cls.rows = defaultdict(list), defaultdict(list), defaultdict(list)
        for p in cls.t["shapes"]:
            cls.lines[p["shape_id"]].append((float(p["shape_dist_traveled"]), float(p["shape_pt_lat"]), float(p["shape_pt_lon"])))
        for r in b.read("patterns"):
            cls.patterns[r["pattern_id"]].append((r["stop_id"], float(r["shape_dist_traveled"])))
            cls.rows[r["pattern_id"]].append(r)

    def test_routes(self):
        count = defaultdict(int)
        for kind in self.kind.values():
            count[kind] += 1
        self.assertEqual(dict(count), {"tpc": 47, "feeder": 46, "trunk": 3, "cable": 1})
        self.assertEqual({s["stop_id"] for s in self.t["stop_times"]}, set(self.stops))
        self.assertEqual({t["route_id"] for t in self.t["trips"]}, set(self.kind))
        # Ruta 2 has been suspended since the earthquake.
        self.assertNotIn("R2", {r["route_short_name"] for r in self.t["routes"]})

    def test_city_buses_follow_the_resolutions(self):
        with (ROOT / "research/amco_headways.csv").open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                used = {int(x["headway_secs"]) // 60 for x in self.t["frequencies"] if x["trip_id"] == f"tpc-{r['route']}-weekday"}
                share = 2 if r["shared_with_variant"] else 1  # Every other bus runs the variant.
                if r["peak_min"]:
                    self.assertEqual(used, {share * int(r["peak_min"]), share * int(r["offpeak_min"])}, r["route"])

    def test_fixed_departures(self):
        first = {t["trip_id"]: "" for t in self.t["trips"]}
        for s in self.t["stop_times"]:
            if s["stop_sequence"] == 1:
                first[s["trip_id"]] = s["departure_time"][:5]
        times = lambda pid, day: sorted(first[t["trip_id"]] for t in self.t["trips"] if t["shape_id"] == pid and t["service_id"] == day)
        self.assertEqual(times("tpc-26A", "weekday"), ["06:15", "07:15", "17:18", "18:15"])
        self.assertEqual(times("tpc-35-tres-puertas-regreso", "weekday"), ["06:10", "07:00", "08:00", "12:06", "13:40", "17:15", "18:15", "19:20"])
        self.assertEqual(times("tpc-44-caimalito", "saturday"), ["05:00", "07:00", "09:00", "11:00", "13:00", "15:00", "16:00", "17:00"])
        self.assertEqual(times("tpc-14-montelargo-regreso", "sunday"), ["06:40", "13:30", "19:30"])

    def test_variants(self):
        names = {r["pattern_id"] for r in b.read("patterns")}
        for r in b.read("variants"):
            self.assertTrue({r["pattern_id"], r["pattern_id"] + "-regreso"} & names, r["pattern_id"])

    def beside(self, pid):
        line, i = self.lines[pid], 1
        for sid, s in self.patterns[pid]:
            while i < len(line) - 1 and line[i][0] < s:
                i += 1
            p, q, x = line[i - 1], line[i], self.stops[sid]
            f = (s - p[0]) / ((q[0] - p[0]) or 1)
            here = (p[1] + f * (q[1] - p[1]), p[2] + f * (q[2] - p[2]))
            cross = (q[2] - p[2]) * (x[0] - p[1]) - (q[1] - p[1]) * (x[1] - p[2])
            yield sid, dist(here, x), cross < 0

    def test_stops_lie_beside_their_line(self):
        for pid in self.patterns:
            limit = 45 if pid.startswith("tpc") else 110  # Stations are wide.
            for sid, away, _ in list(self.beside(pid))[1:-1]:
                self.assertLess(away, limit, (pid, sid))

    def test_estimated_stops_are_on_the_right_hand_side(self):
        side = [right for pid in self.patterns for sid, _, right in self.beside(pid) if self.source[sid] == "estimated"]
        self.assertGreater(sum(side) / len(side), 0.95)

    def test_distances_match_the_line(self):
        for pid, line in self.lines.items():
            for p, q in zip(line, line[1:]):
                self.assertLess(abs(dist(p[1:], q[1:]) - (q[0] - p[0])), 8, pid)
            self.assertEqual(self.patterns[pid][0][1], 0, pid)
            self.assertLess(abs(self.patterns[pid][-1][1] - line[-1][0]), 60, pid)
            for (a, x), (c, y) in zip(self.patterns[pid], self.patterns[pid][1:]):
                self.assertNotEqual(a, c, (pid, a))
                self.assertGreater(y - x, 0, (pid, a, c))
                if pid.startswith("tpc"):
                    self.assertLess(y - x, 2700, (pid, a, c))

    def test_loops_change_their_destination_once(self):
        for pid, rows in self.rows.items():
            signs = [r["headsign"] for r in rows]
            changes = sum(x != y for x, y in zip(signs, signs[1:]))
            one_way = self.kind[rows[0]["route_id"]] in ("trunk", "cable") or pid.endswith(("-ida", "-regreso")) or pid in (
                "tpc-44-caimalito", "tpc-44-caimalito-r", "tpc-32-san-marino", "tpc-32-la-bodega")
            self.assertEqual(changes, 0 if one_way else 1, pid)

    def test_city_buses_share_stops_with_feeders(self):
        by = lambda kinds: {s for pid, x in self.patterns.items() if self.kind[self.rows[pid][0]["route_id"]] in kinds for s, _ in x}
        self.assertGreater(len(by({"tpc"}) & by({"feeder"})), 250)

    def test_public_names(self):
        for s in self.t["stops"]:
            self.assertNotRegex(s["stop_name"], r"(?i)^$|parada \d|^est [a-z0-9]+$|validador|\(b\)|\bDQ\b|\s{2}|[.,]$")

    def test_speeds_are_plausible(self):
        for pid, rows in self.rows.items():
            speed = float(rows[-1]["shape_dist_traveled"]) / int(rows[-1]["run_seconds"]) * 3.6
            self.assertTrue(13 < speed < 33, (pid, speed))

    def test_frequencies_and_calendar(self):
        last = {}
        for f in self.t["frequencies"]:
            self.assertLess(f["start_time"], f["end_time"])
            self.assertGreaterEqual(f["start_time"], last.get(f["trip_id"], ""))
            last[f["trip_id"]] = f["end_time"]
        added = {r["date"] for r in self.t["calendar_dates"] if r["exception_type"] == 1}
        self.assertEqual(added, {"20261225", "20270101", "20270111", "20270322"})


if __name__ == "__main__":
    unittest.main()
