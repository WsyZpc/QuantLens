"""Bounded HTTP retries; offline mode never reaches requests.Session."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import logging
import time

import requests

from .errors import MissingInput, SourceError

LOG = logging.getLogger(__name__)


class HttpError(SourceError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class HttpClient:
    def __init__(self, settings, offline=False, session=None, sleep=time.sleep, clock=time.monotonic):
        self.settings = settings
        self.offline = offline
        self.session = session
        self.sleep, self.clock = sleep, clock
        self.last_request = None

    def close(self):
        if self.session is not None:
            self.session.close()

    def request(self, method, url, *, json_body=None, params=None, parse_json=False):
        if self.offline:
            raise MissingInput(f"Offline mode prohibits network access: {url}")
        if self.session is None:
            self.session = requests.Session()
        settings = self.settings
        for attempt in range(settings["max_attempts"]):
            if self.last_request is not None:
                self.sleep(max(0.0, settings["minimum_request_interval_seconds"] - (self.clock() - self.last_request)))
            self.last_request = self.clock()
            retry_after = None
            try:
                response = self.session.request(method, url, params=params, json=json_body,
                    timeout=(settings["connect_timeout_seconds"], settings["read_timeout_seconds"]))
                status = response.status_code
                if status == 429:
                    raw = response.headers.get("Retry-After", "1")
                    try:
                        retry_after = max(0.0, float(raw))
                    except ValueError:
                        try:
                            retry_after = max(0.0, (parsedate_to_datetime(raw) - datetime.now(timezone.utc)).total_seconds())
                        except (ValueError, TypeError, OverflowError) as exc:
                            raise HttpError("Invalid Retry-After header", status) from exc
                    if retry_after > settings["maximum_retry_after_seconds"]:
                        raise HttpError("Rate limit Retry-After exceeds configured maximum", status)
                elif status not in (408, 500, 502, 503, 504):
                    if status >= 400:
                        raise HttpError(f"HTTP {status} from {url}", status)
                    return response.json() if parse_json else response.content
                error = HttpError(f"HTTP {status} from {url}", status)
            except (requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError, ValueError) as exc:
                error = HttpError(f"{type(exc).__name__} from {url}")
            if attempt + 1 == settings["max_attempts"]:
                raise error
            delay = retry_after if retry_after is not None else settings["retry_base_seconds"] * 2**attempt
            LOG.warning("Retry %d/%d: %s", attempt + 1, settings["max_attempts"], error)
            self.sleep(delay)
        raise SourceError("Exhausted HTTP attempts")

    def get_bytes(self, url):
        return self.request("GET", url)

    def get_json(self, url, params=None):
        return self.request("GET", url, params=params, parse_json=True)

    def post_json(self, url, payload):
        return self.request("POST", url, json_body=payload, parse_json=True)
