import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from shapely.geometry import LineString
from combine_tpc_stop_schedule_evidence import side_at,schedule,collect
class EvidenceTests(unittest.TestCase):
    def test_side_reverses(self):
        self.assertEqual(side_at(LineString([(0,0),(100,0)]),50,(50,-8))["side"],"right")
        self.assertEqual(side_at(LineString([(100,0),(0,0)]),50,(50,-8))["side"],"left")
        self.assertEqual(side_at(LineString([(0,0),(100,0)]),50,(50,1))["side"],"center_or_uncertain")
    def test_schedule_scope(self):
        rows=schedule([{"ref":"1","source_act":"2024:227","operator":"A","legal_status_2021":"active","explicit_windows":[{"start":"06:00","end":"08:00","headway_min":10}],"variant_windows":[{"start":"17:00","end":"18:00","headway_min":20}],"explicit_departures":[{"origin":"A","times":["22:00"]}]}])
        self.assertEqual([x["scope"] for x in rows[0]["windows"]],["parent_route_window","variant_identity_review"])
        self.assertIsNone(rows[0]["day_types"])
        self.assertEqual(rows[0]["departures"][0]["times"],["22:00"])
    def test_no_automatic_dedup(self):
        f={"properties":{"shape_id":"S"},"geometry":{"coordinates":[[-75.701,4.8],[-75.699,4.8]]}}
        a=[{"fid":1,"coordinate":[-75.7,4.79995]}];o=[{"id":"node/1","coordinate":[-75.7,4.80005]}]
        v={"chainage_m":110.806,"offset_m":5.56}
        al=[{"fid":1,"shape_id":"S","status":"historical_label_and_proximity_candidate","visits":[v]}]
        ol=[{"osm_id":"node/1","shape_id":"S","status":"bus_stop_proximity_candidate","visits":[v]}]
        s,l,d,g=collect([f],a,o,al,ol,[{"amco_fid":1,"osm_id":"node/1"}])
        self.assertEqual(len(s),2);self.assertEqual(d[0]["review"],"opposite_side_conflict");self.assertFalse(d[0]["merged"])
if __name__=="__main__":unittest.main()
