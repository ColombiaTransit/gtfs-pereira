import sys,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from fetch_tpc_gis_layers import batch_ids
class GISLayerTests(unittest.TestCase):
    def test_batch(self):
        self.assertEqual(batch_ids([1,3,7,9,10],2),[[1,3],[7,9],[10]])
        self.assertEqual(batch_ids([],2),[])
        with self.assertRaises(ValueError):batch_ids([1],0)
    def test_operator_inventory(self):
        p=Path(__file__).resolve().parents[1]/"research/tpc-urbanos-pereira-operator-evidence.json"
        r=json.loads(p.read_text())["entries"]
        self.assertEqual(len(r),10)
        self.assertEqual(len({x["ref"] for x in r}),10)
        self.assertTrue(all(x["calendar"] is None and not x["adopted_in_gtfs"] for x in r))
        self.assertEqual(next(x for x in r if x["ref"]=="9")["general_headway_min"],40)
