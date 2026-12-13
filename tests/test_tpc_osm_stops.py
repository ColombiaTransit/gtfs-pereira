import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from audit_tpc_osm_stops import classify,inventory,analyze

class StopTests(unittest.TestCase):
    def test_modes(self):
        self.assertEqual(classify({"public_transport":"stop_position","bus":"yes"}),"stop_position_only")
        self.assertEqual(classify({"public_transport":"platform","bus":"no"}),"excluded")
        self.assertEqual(classify({"public_transport":"platform"}),"mode_unconfirmed_platform")
        self.assertEqual(classify({"highway":"bus_stop"}),"bus_boarding_evidence")
    def test_membership_and_proximity(self):
        data={"elements":[{"type":"node","id":10,"lon":-75.7,"lat":4.8,"tags":{"highway":"bus_stop"}},{"type":"relation","id":20,"tags":{"type":"route","route":"bus","ref":"43","network":"Unknown"},"members":[{"type":"node","ref":10,"role":"platform"}]}]}
        stops,rels=inventory(data)
        self.assertEqual(len(rels),1)
        self.assertEqual(stops[0]["memberships"][0]["ref"],"43")
        f={"properties":{"shape_id":"test","ref":"43"},"geometry":{"coordinates":[[-75.701,4.8],[-75.699,4.8]]}}
        links,stats,dupes=analyze([f],stops,[{"fid":1,"coordinate":[-75.7,4.8]}])
        self.assertEqual(links[0]["status"],"ref_membership_candidate_network_review")
        self.assertFalse(links[0]["assigned_to_current_route"])
        self.assertEqual(len(dupes),1)
if __name__=="__main__":unittest.main()
