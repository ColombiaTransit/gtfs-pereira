import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from estimate_feeder_plan import blocks,select_peak,offpeak,cycle_minutes,clock

def row(ref,km,anchor=None):
    return {"ref":ref,"candidate_pair_km":km,"historical_peak_min":anchor,"mon_sat_windows":"05:10-09:04;15:05-19:35" if ref=="C24" else "05:00-22:00","sun_holiday_windows":"05:40-09:34;15:05-19:35" if ref=="C24" else "05:30-22:00"}
class PlanTests(unittest.TestCase):
    def test_weekday(self):
        self.assertEqual(blocks(row("C4",10),"weekday",10,15),[(300,510,10,"peak"),(510,930,15,"offpeak"),(930,1200,10,"peak"),(1200,1320,15,"offpeak")])
    def test_weekend(self):
        self.assertEqual(blocks(row("C4",10),"saturday",10,15),[(300,1320,15,"offpeak")])
        self.assertEqual(blocks(row("C4",10),"sunday_holiday",10,15),[(330,1320,15,"offpeak")])
    def test_c24_gap(self):
        r=row("C24",45,22)
        self.assertEqual(blocks(r,"weekday",22,45),[(310,510,22,"peak"),(510,544,45,"offpeak"),(905,930,45,"offpeak"),(930,1175,22,"peak")])
        self.assertEqual(blocks(r,"sunday_holiday",22,45),[(340,574,45,"offpeak"),(905,1175,45,"offpeak")])
        self.assertEqual(offpeak("C24",22),45)
    def test_capacity(self):
        rows=[row("C4",12,10),row("C5",12,10)]
        selected,n=select_peak(rows,6)
        self.assertLessEqual(n,6)
        self.assertTrue(all(h>=10 for h in selected.values()))
    def test_cycle(self):
        self.assertEqual(cycle_minutes(row("C4",12)),50)
        self.assertEqual(clock(544),"09:04:00")
        self.assertGreaterEqual(offpeak("D12",30),45)
