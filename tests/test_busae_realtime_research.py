import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import zipfile
from scripts.probe_busae_realtime import eligible, summarize, call, COT
from scripts.audit_busae_realtime_join import audit


class ProbeTest(unittest.TestCase):
    def test_summary_dedup_without_identifier_disclosure(self):
        value={"data":[{"bus_id":"IDENTIFIER","stop_id":42,"latitude":4.8,"longitude":-75.7,
                        "log_time":"example","eta_minutes":3,"private":"secret"},
                       {"bus_id":"IDENTIFIER","stop_id":42,"eta_seconds":180}]}
        s=summarize(value)
        self.assertEqual(s["distinct_bus_ids"],1)
        self.assertEqual(s["stop_ids"],["42"])
        self.assertEqual(s["eta_minutes"],[3])
        self.assertEqual(s["coordinate_field_pairs"],1)
        self.assertNotIn("IDENTIFIER",str(s))
        self.assertNotIn("secret",str(s))

    def test_empty(self):
        self.assertEqual(summarize({"data":[]})["items"],0)

    def test_service_guard(self):
        self.assertTrue(eligible(5628,dt.datetime(2026,12,26,16,tzinfo=COT)))
        self.assertFalse(eligible(5648,dt.datetime(2026,12,26,12,tzinfo=COT)))
        self.assertFalse(eligible(5628,dt.datetime(2026,12,26,3,tzinfo=COT)))

    def test_protected_endpoint_never_called(self):
        with patch("scripts.probe_busae_realtime.build_opener") as opener:
            with self.assertRaises(ValueError):
                call("passenger-arrivals/next",{"stop_ids[]":42})
            opener.assert_not_called()

    def test_join_multiple_occurrences(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"gtfs.zip"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("routes.txt","route_id\nmb-c4\n")
                z.writestr("trips.txt","trip_id,route_id\nt,mb-c4\n")
                z.writestr("stops.txt","stop_id\nb42\n")
                z.writestr("stop_times.txt","trip_id,stop_id,stop_sequence\nt,b42,1\nt,b42,5\n")
                z.writestr("frequencies.txt","trip_id,exact_times\nt,0\n")
                z.writestr("feed_info.txt","feed_version\nv\n")
            a=audit(p,[{"route_id_candidate":"mb-c4","fields":{"stop_id":42},
                        "summary":{"current_stop_ids":["99"]}}])
            self.assertEqual(a["joins"][0]["trip_stop_sequences"],{"t":[1,5]})
            self.assertTrue(a["joins"][0]["ambiguous_occurrence"])
            self.assertFalse(a["joins"][1]["stop_exists"])


if __name__=="__main__":
    unittest.main()
