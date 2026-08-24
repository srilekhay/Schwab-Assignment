"""Small URL-shortener HTTP API using only Python's standard library.

Endpoints:
  POST /shorten
  GET  /<short_code>
  GET  /analytics/<short_code>

Using the standard library keeps the prototype runnable with Python alone.
The WSGI interface is intentionally tiny so it is easy to replace with
FastAPI/Flask in a production implementation without changing the service
logic in db.py or shortcode.py.
"""
import json
from urllib.parse import urlparse
from wsgiref.simple_server import make_server

from . import db
from .shortcode import generate_unique_short_code

BASE_URL = "http://localhost:8000"

db.init_db()


def _json_response(start_response, status, payload, headers=None):
    body = json.dumps(payload).encode("utf-8")
    response_headers = [("Content-Type", "application/json"), ("Content-Length", str(len(body)))]
    if headers:
        response_headers.extend(headers)
    start_response(status, response_headers)
    return [body]


def _is_valid_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def app(environ, start_response):
    method = environ.get("REQUEST_METHOD", "GET")
    path = environ.get("PATH_INFO", "/")

    if method == "POST" and path == "/shorten":
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
            payload = json.loads(environ["wsgi.input"].read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            payload = {}
        long_url = payload.get("long_url") if isinstance(payload, dict) else None
        if not long_url or not _is_valid_url(long_url):
            return _json_response(start_response, "400 Bad Request", {"error": "long_url must be a valid http(s) URL"})
        code = generate_unique_short_code(long_url, exists_fn=db.code_exists)
        db.save_url(code, long_url)
        return _json_response(start_response, "200 OK", {
            "short_code": code,
            "short_url": f"{BASE_URL}/{code}",
            "long_url": long_url,
        })

    if method == "GET" and path.startswith("/analytics/"):
        code = path.split("/", 2)[2]
        if not db.code_exists(code):
            return _json_response(start_response, "404 Not Found", {"error": "Short code not found"})
        return _json_response(start_response, "200 OK", db.get_click_stats(code))

    if method == "GET" and path.startswith("/") and path != "/":
        code = path[1:]
        record = db.get_url(code)
        if record is None:
            return _json_response(start_response, "404 Not Found", {"error": "Short code not found"})
        referrer = environ.get("HTTP_REFERER")
        db.record_click(code, referrer=referrer)
        start_response("302 Found", [("Location", record["long_url"]), ("Content-Length", "0")])
        return [b""]

    return _json_response(start_response, "404 Not Found", {"error": "Not found"})


def run(host="0.0.0.0", port=8000):
    with make_server(host, port, app) as server:
        print(f"URL shortener listening on http://{host}:{port}")
        server.serve_forever()


if __name__ == "__main__":
    run()
