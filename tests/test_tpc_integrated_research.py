import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from integrate_tpc_research_shapes import positions,combine,schedule_register

class IntegrationTests(unittest.TestCase):
    def test_loop_visits(self):
        pts=[(0,0),(100,0),(100,100),(0,100),(0,0),(100,0)]
        self.assertEqual(positions(pts,(50,0),10),[{"chainage_m":50.0,"offset_m":0.0},{"chainage_m":450.0,"offset_m":0.0}])
    def test_adjacent_segments_one_visit(self):
        self.assertEqual(len(positions([(0,0),(50,0),(100,0)],(50,1),10)),1)
    def test_reject_incomplete(self):
        f={"properties":{"ref":"43","shape_id":"old"},"geometry":{"coordinates":[[0,0],[1,1]]}}
        with self.assertRaises(ValueError):combine([f],[{"shape_id":"old"}],[],[])
    def test_schedules_not_inferred(self):
        rows=schedule_register([{"ref":"1","source_act":"2024:227","operator":"A","legal_status_2021":"not_suspended_by_article_2","general_headway_min":20},{"ref":"7","legal_status_2021":"suspended_article_2"}])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["status"],"headway_present_windows_pending")
        self.assertIsNone(rows[0]["explicit_windows"])
if __name__=="__main__":unittest.main()
