import unittest
from scripts.audit_busae_catalogue import MAPPING, EXCLUDED, FEEDERS, lcs
from scripts.research_busae_vehicle_positions import validate, build_feed, route_distance

try:
    from google.transit import gtfs_realtime_pb2 as pb
except ImportError:
    pb=None

SHAPES={"mb-centro":[[(4.80,-75.70),(4.81,-75.70)]]}
NOW=1800000000
RECORD={"route_id":"mb-centro","vehicle_id":"synthetic-only","latitude":4.805,
        "longitude":-75.70,"log_time":NOW-32}

class FinalResearchTests(unittest.TestCase):
    def test_complete_route_catalogue(self):
        self.assertEqual(len(FEEDERS),46)
        self.assertEqual(len(MAPPING),52)
        self.assertEqual(len(set(MAPPING.values())),50)
        self.assertEqual(len(set(MAPPING)|set(EXCLUDED)),55)
        self.assertNotIn(7966,MAPPING)

    def test_order_matters(self):
        self.assertEqual(lcs(["a","b","c"],["x","a","b","c"]),3)
        self.assertEqual(lcs(["a","b","c"],["c","b","a"]),1)
        self.assertEqual(lcs(["a","a"],["a"]),1)

    def test_valid(self):
        self.assertEqual(validate(RECORD,SHAPES,NOW)[0],"eligible")

    def test_reject_stale_future_or_null(self):
        for ts in (NOW-91,NOW+1,None,0):
            self.assertEqual(validate(dict(RECORD,log_time=ts),SHAPES,NOW)[0],
                             "timestamp_missing_stale_or_future")

    def test_reject_invalid_geometry_or_route(self):
        self.assertEqual(validate(dict(RECORD,latitude=0,longitude=0),SHAPES,NOW)[0],"invalid_coordinates")
        self.assertEqual(validate(dict(RECORD,longitude=-75.75),SHAPES,NOW)[0],"outside_route_geometry")
        self.assertEqual(validate(dict(RECORD,route_id="unknown"),SHAPES,NOW)[0],"route_unmapped")

    @unittest.skipIf(pb is None,"optional protobuf bindings")
    def test_serialization_no_invented_trip_or_vehicle_id(self):
        f,r=build_feed([RECORD],SHAPES,NOW,b"test-salt")
        self.assertEqual(len(f.entity),1)
        d=pb.FeedMessage.FromString(f.SerializeToString())
        self.assertTrue(d.IsInitialized())
        self.assertEqual(d.entity[0].vehicle.trip.route_id,"mb-centro")
        self.assertFalse(d.entity[0].vehicle.trip.HasField("trip_id"))
        self.assertFalse(d.entity[0].vehicle.HasField("current_stop_sequence"))
        self.assertNotIn(b"synthetic-only",f.SerializeToString())

    @unittest.skipIf(pb is None,"optional protobuf bindings")
    def test_conflicting_duplicates_rejected(self):
        f,r=build_feed([RECORD,RECORD],SHAPES,NOW,b"test-salt")
        self.assertEqual(len(f.entity),0)
        self.assertEqual([x["result"] for x in r],["duplicate_vehicle","duplicate_vehicle"])

if __name__=="__main__":
    unittest.main()
