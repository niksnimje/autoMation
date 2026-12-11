import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from trendscope.shayari import (
    ShayariError,
    _parse_response,
    browser_prompt_template,
    build_prompt,
    daily,
    generate,
    write_html,
)
from trendscope.navigation import app_tabs


REPORT = {
    "searches": [{"query": "friendship motivation"}],
    "fast_shorts": [{"title": "A new beginning", "vph": 1200}],
    "fast_long": [],
    "trending_chart": [],
    "hashtags": [{"tag": "#friendship"}],
}

SHAYARI = {
    "title": "Nayi Umeed",
    "theme": "motivational",
    "lines": ["Har subah ek naya raasta", "Dil mein umeed ka vaasta",
              "Dosti saath ho to safar aasaan", "Khud par yakeen, bas yahi pehchaan"],
    "trend_connection": "Fresh-start trend se inspired.",
    "caption": "Aaj ki chhoti si yaad.",
    "hashtags": ["shayari", "motivation"],
}


class ShayariTests(unittest.TestCase):
    def test_prompt_uses_preferences_channel_signals_and_feedback(self):
        prompt = build_prompt(
            REPORT, themes=["romantic", "dosti"], language="Hinglish",
            line_count=4, style_notes="simple words",
            channel_videos=[{"title": "Dosti ka safar", "views_per_day": 2500}],
            topic="new beginnings", feedback="hopeful ending", count=3,
            taste="- mujhe twist pasand hai")

        self.assertIn("exactly 4", prompt)
        self.assertIn("Create 3 different", prompt)
        self.assertIn("mujhe twist pasand hai", prompt)
        self.assertIn("Hinglish", prompt)
        self.assertIn("simple words", prompt)
        self.assertIn("Dosti ka safar", prompt)
        self.assertIn("friendship motivation", prompt)
        self.assertIn("new beginnings", prompt)
        self.assertIn("hopeful ending", prompt)

    def test_rejects_wrong_line_count(self):
        payload = {"candidates": [{"content": {"parts": [{
            "text": json.dumps({**SHAYARI, "lines": ["one", "two"]})
        }]}}]}

        with self.assertRaisesRegex(ShayariError, "exactly 4"):
            _parse_response(payload, 4)

    def test_parses_batch_and_skips_invalid_items(self):
        payload = {"candidates": [{"content": {"parts": [{"text": json.dumps({"shayaris": [
            SHAYARI, {**SHAYARI, "lines": ["only one"]}, {**SHAYARI, "title": "Doosri"}]})}]}}]}

        items = _parse_response(payload, 4)

        self.assertEqual([item["title"] for item in items], ["Nayi Umeed", "Doosri"])

    def test_browser_template_has_placeholders(self):
        template = browser_prompt_template(REPORT, line_count=4)
        for marker in ("__TOPIC__", "__FEEDBACK__", "__COUNT__", "__TASTE__"):
            self.assertIn(marker, template)

    def test_api_error_is_reported_without_revealing_the_key(self):
        class Response:
            status_code = 429
            text = "quota exceeded"

            @staticmethod
            def json():
                return {"error": {"message": "quota exceeded"}}

        with mock.patch("trendscope.shayari.requests.post", return_value=Response()) as post:
            with self.assertRaisesRegex(ShayariError, "429.*quota exceeded") as error:
                generate(REPORT, "private-test-key")

        self.assertNotIn("private-test-key", str(error.exception))
        self.assertEqual(post.call_args.kwargs["headers"]["x-goog-api-key"], "private-test-key")

    def test_daily_generation_is_cached_and_can_be_refreshed_with_feedback(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "shayari.json"
            with mock.patch("trendscope.shayari.generate", return_value=[dict(SHAYARI)]) as generate:
                first, message = daily(REPORT, path, "test-key", "2026-12-01",
                                       line_count=4, topic="", feedback="")
                second, cached_message = daily(REPORT, path, "", "2026-12-01",
                                               line_count=4, topic="", feedback="")
                refreshed, refresh_message = daily(
                    REPORT, path, "test-key", "2026-12-01",
                    line_count=4, topic="", feedback="make it more hopeful")

        self.assertEqual(first["items"][0]["title"], SHAYARI["title"])
        self.assertFalse(message)
        self.assertEqual(second["items"][0]["title"], SHAYARI["title"])
        self.assertFalse(cached_message)
        self.assertEqual(refreshed["items"][0]["title"], SHAYARI["title"])
        self.assertFalse(refresh_message)
        self.assertEqual(generate.call_count, 2)

    def test_html_escapes_generated_text_and_uses_navigation_tabs(self):
        bad = {**SHAYARI, "title": "<script>alert(1)</script>"}
        data = {"date": "2026-12-12", "items": [bad, SHAYARI]}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "shayari.html"
            write_html(data, path, "report_IN.html", "personal_IN.html",
                       "shayari_IN.html", action_url="https://github.com/actions",
                       browser={"model": "m", "prompt": "</script><b>x"})
            page = path.read_text(encoding="utf-8")

        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertNotIn("</script><b>x", page)
        self.assertIn('aria-label="Main navigation"', page)
        self.assertEqual(page.count('class="panel poem"'), 2)
        self.assertIn('id="gen"', page)
        self.assertIn('id="taste-copy"', page)
        self.assertNotIn("Upload", page)

    def test_primary_navigation_has_only_requested_sections(self):
        tabs = app_tabs("shayari", "report.html", "shayari.html", "personal.html")

        self.assertIn('href="report.html"', tabs)
        self.assertIn('aria-current="page">✍️ Shayari', tabs)
        self.assertIn('href="personal.html"', tabs)
        self.assertNotIn("Upload", tabs)


if __name__ == "__main__":
    unittest.main()
