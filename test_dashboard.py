import copy
import json
from pathlib import Path
import tempfile
import unittest
from build_dashboard import generate, validate, ROOT

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.bench=json.loads((ROOT/"benchmark.json").read_text())
        self.recovery=json.loads((ROOT/"recovery-demo.json").read_text())
    def test_data_validation(self):
        validate(self.bench,self.recovery)
        for bad in (float("nan"),-1,101,True):
            b=copy.deepcopy(self.bench)
            b["42"]["fifo"]["fleet_utilization_pct"]=bad
            with self.assertRaises(ValueError): validate(b,self.recovery)
    def test_policy_counts(self):
        self.bench["42"]["fifo"]["completed"]+=1
        with self.assertRaises(ValueError): validate(self.bench,self.recovery)
    def test_report_reproducible(self):
        with tempfile.TemporaryDirectory() as d:
            path=generate(output=Path(d)/"index.html")
            self.assertEqual(path.read_text(encoding="utf-8"),(ROOT/"docs/index.html").read_text(encoding="utf-8"))
    def test_embedded_data_safe(self):
        self.recovery["jobs"][0]["request_key"]="</script><script>alert(1)</script>"
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/"recovery.json"
            source.write_text(json.dumps(self.recovery))
            html=generate(recovery=source,output=Path(d)/"out.html").read_text()
            self.assertNotIn("</script><script>alert(1)",html)
            self.assertIn("\\u003c/script>",html)
