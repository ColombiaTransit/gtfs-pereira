import datetime as dt
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from build_feeder_gtfs import route_id,stop_id,shape_id,trip_id,service_id,occurrence_map,calendar_tables,stop_offsets,DIRECTIONS,clock

class DraftTests(unittest.TestCase):
    def test_persistent_source_ids(self):
        self.assertEqual(route_id(5628),"busae:4257:line:5628")
        self.assertEqual(stop_id("18432"),stop_id(18432))
        self.assertEqual(shape_id(9261),"busae:4257:journey:9261")
        self.assertEqual(trip_id(9261,"weekday"),"busae:4257:trip:9261:weekday")
        self.assertNotEqual(trip_id(9261,"weekday"),trip_id(9261,"saturday"))
        self.assertNotEqual(route_id(42),stop_id(42))
        with self.assertRaises(ValueError):trip_id(1,"unknown")
    def test_repeated_stops_and_reorder(self):
        seq=[{"stop_id":1,"sequance":1},{"stop_id":2,"sequance":2},{"stop_id":1,"sequance":3},{"stop_id":3,"sequance":4}]
        m=occurrence_map(seq,[1,3,2])
        self.assertEqual([s["gtfs_stop_sequence"] for s in m],[1,3,2,None])
        self.assertEqual(m[0]["gtfs_stop_id"],m[2]["gtfs_stop_id"])
        self.assertNotEqual(m[0]["gtfs_stop_sequence"],m[2]["gtfs_stop_sequence"])
        self.assertEqual(m[3]["status"],"omitted_in_unapproved_candidate")
    def test_holidays(self):
        a,b=calendar_tables(dt.date(2026,12,24),dt.date(2026,12,27),[dt.date(2026,12,25),dt.date(2026,12,27)])
        self.assertEqual(len(a),3);self.assertEqual(len(b),2)
        self.assertEqual(b,[{"service_id":service_id("weekday"),"date":"20261225","exception_type":2},{"service_id":service_id("sunday_holiday"),"date":"20261225","exception_type":1}])
    def test_direction_registry(self):
        self.assertEqual(len(DIRECTIONS),78)
        self.assertEqual(sum(v==0 for v in DIRECTIONS.values()),39)
        self.assertEqual(DIRECTIONS[9261],0)
        self.assertEqual(DIRECTIONS[9816],1)
    def test_estimated_template(self):
        path=[(-75,4),(-75,4.01),(-75,4.02)]
        stops=[{"longitude":-75,"latitude":lat} for lat in (4,4.01,4.02)]
        times,off=stop_offsets(path,stops,9261)
        self.assertEqual(times,[0,222,445])
        self.assertAlmostEqual(off,0,places=2)
        self.assertEqual(clock(times[-1]),"00:07:25")
