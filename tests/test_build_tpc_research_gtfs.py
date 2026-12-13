import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from build_tpc_research_gtfs import windows,select_passages,clock,stop_distance
class Tests(unittest.TestCase):
    def test_windows(self):
        w=windows({"ref":"1","general_headway_min":None,"peak_headway_min":10,"offpeak_headway_min":20})
        self.assertEqual([x[2] for x in w],[1200,600,1200,600,1200])
        self.assertEqual(clock(w[0][0]),"05:00:00")
        self.assertEqual(clock(w[-1][1]),"22:00:00")
    def test_shape_distance_clamped(self):
        self.assertEqual(stop_distance(1234.57,1234.5651),'1234.565')
        self.assertEqual(stop_distance(10.21,100),'10.210')
    def test_explicit_partial(self):
        w=windows({"ref":"12","explicit_windows":[{"start":"05:20","end":"07:20","headway_min":20}]})
        self.assertEqual(w,[(19200,26400,1200,"legal_partial_window")])
    def test_dedup_passage_not_stop(self):
        stops={"a":{"coordinate":[-75.7,4.8]},"b":{"coordinate":[-75.7,4.80001]}}
        def row(id,s,rank):return {"stop_source_id":id,"chainage_m":s,"rank":rank,"offset_m":5}
        result=select_passages([row("b",105,"right_side_spatial_candidate"),row("a",100,"right_side_labeled_candidate"),row("a",1000,"right_side_spatial_candidate")],stops,2000)
        self.assertEqual([(r["stop_source_id"],r["chainage_m"]) for r in result],[("a",100),("a",1000)])
if __name__=="__main__":unittest.main()
