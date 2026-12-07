"""Real HTTP client, independent of Flask and application internals."""

import html
import http.cookiejar
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener


def field(text, name):
    match = re.search(r'name="' + name + r'" value="([^"]+)"', text)
    if not match:
        raise AssertionError(f"Missing form field: {name}")
    return html.unescape(match.group(1))


class Browser:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.opener = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, path, data=None):
        request = Request(
            self.base + path, data=urlencode(data).encode() if data is not None else None
        )
        try:
            response = self.opener.open(request, timeout=15)
        except HTTPError as error:
            response = error
        with response:
            return (
                response.status,
                response.read().decode("utf-8", errors="replace"),
                response.headers,
            )

    def get(self, path):
        return self.request(path)

    def post(self, path, data=None):
        token = field(self.get("/")[1], "csrf_token")
        return self.request(path, dict(csrf_token=token, **(data or {})))
