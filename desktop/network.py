"""HTTP boundary for shared workspaces. A failed sync leaves the local draft untouched."""

import json
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class API:
    def __init__(self, base):
        self.base = base.rstrip("/")
        u = urlsplit(self.base)
        if (
            u.username
            or u.password
            or u.query
            or u.fragment
            or not u.hostname
            or not (
                u.scheme == "https"
                or (
                    u.scheme == "http"
                    and u.hostname in {"localhost", "127.0.0.1", "::1"}
                )
            )
        ):
            raise ValueError("Use an HTTPS service URL, or HTTP on localhost.")
        self.token = ""
        self.email = ""

    def request(self, path, method="GET", body=None, raw=None):
        headers = {}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        if body is not None:
            raw = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = Request(
            self.base + "/api/" + path, data=raw, headers=headers, method=method
        )
        try:
            with urlopen(req, timeout=15) as reply:
                return json.load(reply)
        except HTTPError as e:
            try:
                msg = json.loads(e.read()).get("detail")
            except (ValueError, AttributeError):
                msg = None
            raise RuntimeError(str(msg or f"Service returned HTTP {e.code}")) from e
