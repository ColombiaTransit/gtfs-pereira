import datetime as dt
import sys
import unittest
from pathlib import Path
from urllib.parse import urlencode
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from probe_busae_service import safe_fields,summarize,reference_days,SAMPLES
from probe_busae_public import FIELDS
class ServiceProbeTests(unittest.TestCase):
    def test_company(self):
        raw={"data":{"company_id":4257,"service_start_time":"05:00","service_end_time":"22:00","can_top_up":1,"email":"private"}}
        self.assertEqual(summarize("company",safe_fields(raw))["service_windows"],[{"start":"05:00","end":"22:00"}])
        self.assertNotIn("email",safe_fields(raw)["data"])
        self.assertNotIn("can_top_up",safe_fields(raw)["data"])
    def test_eta_no_vehicle_identifier(self):
        raw={"data":[{"bus_id":47,"plate_number":"example","latitude":4,"longitude":-75,"eta_minutes":"6","stop_id":18343,"bus_number":"123"}]}
        filtered=safe_fields(raw)
        self.assertEqual(filtered["data"],[{"eta_minutes":"6","stop_id":18343,"vehicle_present":True}])
        self.assertEqual(summarize("arrivals",filtered)["eta_minutes"],["6"])
        self.assertEqual(summarize("arrivals",filtered)["reported_vehicle_entries"],1)
    def test_timing(self):
        raw={"data":[{"journey_id":9300,"schedule_time_type":"3","schedule_time":[]}]}
        self.assertEqual(summarize("timing",safe_fields(raw))["schedule_rows"],0)
        raw["data"][0]["schedule_time"]=[{"from_time":"05:00","to_time":"08:30","each":"10"}]
        self.assertEqual(summarize("timing",safe_fields(raw))["schedule_rows"],1)
    def test_reference_days(self):
        self.assertEqual(reference_days(dt.date(2026,12,13)),(dt.date(2026,12,13),dt.date(2026,12,14)))
        self.assertEqual(reference_days(dt.date(2026,12,12)),(dt.date(2026,12,13),dt.date(2026,12,14)))
    def test_form_encoding(self):
        self.assertEqual(FIELDS["passenger-arrivals/next"],{"stop_ids[]"})
        self.assertEqual(urlencode({"stop_ids[]":18343}),"stop_ids%5B%5D=18343")
        self.assertEqual(FIELDS["stops/next-bus"],{"journey_id","stop_id","date_time","lang"})
        self.assertEqual(len(SAMPLES),3)
    def test_unavailable(self):
        self.assertFalse(summarize("missing",None)["response_available"])
