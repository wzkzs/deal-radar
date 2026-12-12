import json
import os
import tempfile
import unittest

import build_site


DATA = {"deals": [
    {"id": "a", "name": "Alpha free tier", "category": "ai_llm", "what_you_get": "1M tokens",
     "eligibility": {"summary": "Anyone", "credit_card_required": False}, "official_url": "https://a.example"},
    {"id": "b", "name": "Beta </script><b>x</b>", "category": "student", "what_you_get": "GPU hours",
     "eligibility": {"credit_card_required": True, "student_email_required": True}},
]}
REPORT = {"run_at": "2026-12-12T00:00:00+00:00", "results": [
    {"id": "a", "health": "ok"}, {"id": "b", "health": "warning", "dead_context": "has ended"}]}


class TestSite(unittest.TestCase):
    def test_beijing_time(self):
        self.assertEqual(build_site.beijing_time("2026-12-12T00:00:00+00:00"), "2026-12-12 08:00 北京时间")
        self.assertEqual(build_site.beijing_time(None), "")

    def test_rows_join_latest_check(self):
        rows = {r["id"]: r for r in build_site.rows(DATA, REPORT)}
        self.assertEqual(rows["a"]["health"], "ok")
        self.assertEqual(rows["b"]["evidence"], "has ended")
        self.assertEqual(rows["a"]["category_label"], "AI 大模型 API")

    def test_unchecked_without_report(self):
        self.assertTrue(all(r["health"] == "unchecked" for r in build_site.rows(DATA, None)))

    def test_page_embeds_data_safely(self):
        page = build_site.build(DATA, REPORT)
        self.assertIn("2026-12-12 08:00 北京时间", page)
        self.assertNotIn("Beta </script>", page)
        start = page.index('type="application/json">') + len('type="application/json">')
        blob = page[start:page.index("</script>", start)]
        self.assertEqual(len(json.loads(blob)), 2)

    def test_main_writes_index(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "deals.json"), "w", encoding="utf-8") as f:
                json.dump(DATA, f)
            out = os.path.join(root, "site")
            data, report = build_site.load(root)
            os.makedirs(out)
            with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
                f.write(build_site.build(data, report))
            self.assertTrue(os.path.getsize(os.path.join(out, "index.html")) > 1000)


if __name__ == "__main__":
    unittest.main()
