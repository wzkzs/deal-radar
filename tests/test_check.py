import unittest

import check_deals


GROQ_DEAL = {
    "id": "groq-free",
    "name": "Groq free plan",
    "provider": "Groq",
    "official_url": "https://console.groq.com/docs/rate-limits",
}

WORKERS_DEAL = {
    "id": "cf-workers-ai",
    "name": "Cloudflare Workers AI free allocation",
    "provider": "Cloudflare",
    "official_url": "https://developers.cloudflare.com/workers-ai/platform/pricing/",
}


def run_check(page, deal):
    return check_deals.check(deal, fetch_page=lambda url: (200, url, page, None))


class TestCheckDeals(unittest.TestCase):
    def test_true_positive_flags_ended_offer(self):
        page = """
        <html><body>
          <h1>Groq free plan</h1>
          <p>The Groq free plan has ended. Thanks for building with us.</p>
        </body></html>
        """
        result = run_check(page, GROQ_DEAL)
        self.assertEqual(result["health"], "warning")
        self.assertEqual(result["dead_words"], ["has ended"])
        self.assertIn("Groq free plan has ended", result["dead_context"])
        self.assertIn("http_status", result)

    def test_false_positive_script_style_and_chrome_ignored(self):
        page = """
        <html>
          <head>
            <style>.retired { color: #999; } /* discontinued */</style>
            <script>var notice = "Groq free plan has ended";</script>
          </head>
          <body>
            <nav><a>Groq free plan has ended</a><a>Pricing</a></nav>
            <main>
              <h1>Groq free plan</h1>
              <p>30 requests per minute and 1,000 per day, still available.</p>
            </main>
            <footer>Deprecated offers: Groq free plan, discontinued in 2024.</footer>
          </body>
        </html>
        """
        result = run_check(page, GROQ_DEAL)
        self.assertEqual(result["health"], "ok")
        self.assertEqual(result["dead_words"], [])
        self.assertEqual(result["dead_context"], "")

    def test_false_positive_unrelated_blog_snippet_ignored(self):
        filler = ("Our changelog walks through streaming throughput, batch sizes and "
                  "quantization trade-offs for production inference workloads. ") * 4
        page = """
        <html><body>
          <h1>Groq free plan</h1>
          <p>30 requests per minute and 1,000 requests per day remain free.</p>
          <section><h2>From the blog</h2><p>{filler}</p>
            <p>Our pilot onboarding partner was discontinued last year.</p>
          </section>
        </body></html>
        """.format(filler=filler)
        result = run_check(page, GROQ_DEAL)
        self.assertEqual(result["health"], "ok")
        self.assertEqual(result["dead_words"], [])

    def test_false_positive_attribute_text_ignored(self):
        page = """
        <html><body>
          <h1>Groq free plan</h1>
          <a href="/old" title="Groq free plan has ended">See our plans</a>
          <p>Rate limits are unchanged.</p>
        </body></html>
        """
        result = run_check(page, GROQ_DEAL)
        self.assertEqual(result["health"], "ok")
        self.assertEqual(result["dead_words"], [])

    def test_false_positive_other_deal_named_dead_phrase(self):
        page = """
        <html><body>
          <h1>Cloudflare Workers AI free allocation</h1>
          <p>10,000 Neurons per day, free on both Free and Paid plans.
             Limits reset at 00:00 UTC and apply to the whole account.</p>
          <aside>
            <h2>Related reading</h2>
            <p>Why we sunset our old KV preview service and what replaced it.</p>
          </aside>
        </body></html>
        """
        result = run_check(page, WORKERS_DEAL)
        self.assertEqual(result["health"], "ok")
        self.assertEqual(result["dead_words"], [])

    def test_dead_words_that_are_far_from_keywords_are_ignored(self):
        text = "Groq free plan " + ("filler " * 60) + "the legacy API was discontinued"
        self.assertEqual(check_deals.find_dead_hits(text, ["groq"]), ([], ""))

    def test_deal_keywords_drop_generic_words_and_keep_provider(self):
        keywords = check_deals.deal_keywords(WORKERS_DEAL)
        self.assertIn("cloudflare", keywords)
        self.assertIn("workers", keywords)
        self.assertNotIn("free", keywords)
        self.assertNotIn("allocation", keywords)

    def test_no_url_keeps_result_shape(self):
        result = check_deals.check({"id": "x", "name": "X"})
        self.assertEqual(result["health"], "no_url")
        self.assertEqual(result["dead_words"], [])
        self.assertEqual(result["dead_context"], "")


if __name__ == "__main__":
    unittest.main()
