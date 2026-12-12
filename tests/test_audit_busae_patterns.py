import sys,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from audit_busae_patterns import geometry,project_order,controls
class OfflineTests(unittest.TestCase):
    def test_geojson(self):
        geo={"type":"FeatureCollection","features":[{"geometry":{"type":"LineString","coordinates":[[-75,4,0],[-75,4.01,100]]}}]}
        self.assertEqual(geometry({"polyline":[],"geojson":json.dumps(geo)})[0],"geojson")
    def test_empty(self):
        self.assertEqual(geometry({"polyline":[],"geojson":"null"}),("missing",[]))
        self.assertEqual(geometry({"polyline":[],"geojson":{"type":"FeatureCollection","features":[]}}),("missing",[]))
    def test_order(self):
        def stop(i,lat):return {"stop_id":i,"stop_name":str(i),"latitude":lat,"longitude":-75}
        self.assertTrue(project_order([stop(1,4),stop(2,4.01)],[[(-75,4),(-75,4.01)]])["monotone_projection_within_50m"])
        self.assertFalse(project_order([stop(1,4.01),stop(2,4)],[[(-75,4),(-75,4.01)]])["monotone_projection_within_50m"])
    def test_controls(self):
        s=[{"stop_id":1},{"stop_id":2}]
        t={"time_control":[{"stop_id":1,"stop_time":"0"},{"stop_id":2,"stop_time":"00:12"}]}
        self.assertTrue(controls(s,t)["complete_ordered_control_candidate"])
        t["time_control"][1]["stop_time"]="0"
        self.assertFalse(controls(s,t)["complete_ordered_control_candidate"])
