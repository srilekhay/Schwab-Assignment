"""Unit and integration tests for the URL shortener.

No third-party test framework is required. The integration tests exercise the
real WSGI application in memory: shorten -> redirect -> analytics.
"""
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from url_shortener import shortcode
from url_shortener import db as db_module
from url_shortener.app import app


def call_app(method, path, payload=None, headers=None):
    body = json.dumps(payload).encode("utf-8") if payload is not None else b""
    captured = {}

    def start_response(status, response_headers):
        captured["status"] = status
        captured["headers"] = dict(response_headers)

    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": io.BytesIO(body),
        "HTTP_REFERER": (headers or {}).get("Referer", ""),
    }
    result = b"".join(app(environ, start_response))
    captured["body"] = result
    captured["json"] = json.loads(result) if result else None
    return captured


class ShortCodeUnitTests(unittest.TestCase):
    def test_generate_short_code_is_deterministic(self):
        self.assertEqual(shortcode.generate_short_code("https://example.com"), shortcode.generate_short_code("https://example.com"))

    def test_generate_short_code_length(self):
        self.assertEqual(len(shortcode.generate_short_code("https://example.com", length=7)), 7)

    def test_generate_unique_short_code_avoids_collisions(self):
        taken = {"abc1234"}
        code = shortcode.generate_unique_short_code("https://example.com", exists_fn=lambda c: c in taken)
        self.assertNotIn(code, taken)


class PersistenceUnitTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test.db")
        db_module.init_db(self.db_path)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_save_and_get_url(self):
        db_module.save_url("abc123", "https://example.com", self.db_path)
        self.assertEqual(db_module.get_url("abc123", self.db_path)["long_url"], "https://example.com")

    def test_code_exists(self):
        self.assertFalse(db_module.code_exists("nope", self.db_path))
        db_module.save_url("abc123", "https://example.com", self.db_path)
        self.assertTrue(db_module.code_exists("abc123", self.db_path))

    def test_record_click_and_stats(self):
        db_module.save_url("abc123", "https://example.com", self.db_path)
        db_module.record_click("abc123", referrer="https://google.com", db_path=self.db_path)
        db_module.record_click("abc123", db_path=self.db_path)
        stats = db_module.get_click_stats("abc123", self.db_path)
        self.assertEqual(stats["total_clicks"], 2)
        self.assertEqual(len(stats["recent_clicks"]), 2)


class ApiIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        db_module.DB_PATH = os.path.join(self.tmpdir.name, "integration.db")
        db_module.init_db(db_module.DB_PATH)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_full_shorten_redirect_analytics_flow(self):
        resp = call_app("POST", "/shorten", {"long_url": "https://example.com"})
        self.assertEqual(resp["status"], "200 OK")
        code = resp["json"]["short_code"]

        redirect_resp = call_app("GET", f"/{code}")
        self.assertEqual(redirect_resp["status"], "302 Found")
        self.assertEqual(redirect_resp["headers"]["Location"], "https://example.com")

        analytics = call_app("GET", f"/analytics/{code}")
        self.assertEqual(analytics["json"]["total_clicks"], 1)

    def test_redirect_unknown_code_returns_404(self):
        self.assertEqual(call_app("GET", "/doesnotexist")["status"], "404 Not Found")

    def test_shorten_rejects_invalid_url(self):
        self.assertEqual(call_app("POST", "/shorten", {"long_url": "not-a-url"})["status"], "400 Bad Request")


if __name__ == "__main__":
    unittest.main()
