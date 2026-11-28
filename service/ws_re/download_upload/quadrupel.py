import os
import random
import time
from os import makedirs
from pathlib import Path

import requests

try:
    from curl_cffi import requests as cffi_requests
    from curl_cffi.requests.exceptions import RequestException as CffiRequestException

    _CFFI_ERRORS: tuple[type[Exception], ...] = (CffiRequestException,)
except ImportError:  # pragma: no cover - optional dependency
    cffi_requests = None
    _CFFI_ERRORS = ()

from service.ws_re.download_upload.base import BASE_PATH, DownloadTarget
from service.ws_re.download_upload.data import _ARCHIVES
from service.ws_re.volumes import Volumes

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 30
MIN_DELAY = 3.0
MAX_DELAY = 8.0
MAX_RETRIES = 6
BACKOFF_BASE = 10.0
BACKOFF_MAX = 300.0
RETRY_STATUS = {403, 429, 500, 502, 503, 504}


class Quadrupel(DownloadTarget):
    _session = None
    _last_request = 0.0

    def __init__(self, issue: str, page: int):
        self.issue = issue
        self.page = ((page + 2) // 4 * 4) + 1
        self.path_issue = Path(
            BASE_PATH, "quadruples", f"{Volumes()[self.issue].sort_key.replace('_', '')}_{self.issue}"
        )
        self.path_page = self.path_issue.joinpath(f"{self.page:04d}.png")

    def get_source(self):
        pass

    @classmethod
    def _get_session(cls):
        if cls._session is None:
            if cffi_requests is not None:
                # impersonate a real Chrome TLS/HTTP2 fingerprint to get past Cloudflare
                cls._session = cffi_requests.Session(impersonate="chrome")
            else:
                cls._session = requests.Session()
            # Cloudflare clearance copied from a real browser session (DevTools -> Application -> Cookies):
            # ELEXIKON_COOKIES="cf_clearance=...", ELEXIKON_USER_AGENT=<the browser's exact user agent>.
            # The cookie is bound to the user agent and the IP, so both have to match the browser.
            for pair in os.environ.get("ELEXIKON_COOKIES", "").split(";"):
                name, _, value = pair.strip().partition("=")
                if name and value:
                    cls._session.cookies.set(name, value, domain="elexikon.ch")
            cls._session.headers.update(
                {
                    "User-Agent": os.environ.get("ELEXIKON_USER_AGENT", USER_AGENT),
                    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                    "Accept-Language": "de,en;q=0.8",
                    "Referer": "https://elexikon.ch/",
                }
            )
        return cls._session

    @classmethod
    def _throttle(cls):
        wait = random.uniform(MIN_DELAY, MAX_DELAY) - (time.monotonic() - cls._last_request)
        if wait > 0:
            time.sleep(wait)

    @staticmethod
    def _retry_after(response) -> float | None:
        value = response.headers.get("Retry-After")
        try:
            return float(value) if value else None
        except ValueError:
            return None

    @classmethod
    def download_file(cls, url, local_filename):
        session = cls._get_session()
        last_error = "unknown error"
        for attempt in range(MAX_RETRIES):
            cls._throttle()
            try:
                response = session.get(url, timeout=REQUEST_TIMEOUT)
                status = response.status_code
                error = f"HTTP {status}"
            except (requests.RequestException, OSError, *_CFFI_ERRORS) as exc:
                response, status, error = None, None, repr(exc)
            cls._last_request = time.monotonic()
            if response is not None and status == 200 and response.content:
                # write atomically, so an aborted run never leaves a truncated PNG behind
                tmp_file = Path(f"{local_filename}.part")
                tmp_file.write_bytes(response.content)
                tmp_file.replace(local_filename)
                return local_filename
            if status is not None and status not in RETRY_STATUS:
                raise RuntimeError(f"Download of {url} failed: {error}")
            last_error = error
            delay = (response is not None and cls._retry_after(response)) or min(
                BACKOFF_BASE * 2**attempt, BACKOFF_MAX
            )
            delay += random.uniform(0, 5)
            print(f"{url}: {error}, retry {attempt + 1}/{MAX_RETRIES} in {delay:.0f}s")
            time.sleep(delay)
        raise RuntimeError(f"Download of {url} failed after {MAX_RETRIES} attempts: {last_error}")

    def get_target(self):
        makedirs(self.path_issue, exist_ok=True)
        if not self.path_page.exists():
            self.download_file(
                url=f"https://elexikon.ch/meyers/RE/{self.issue}_{self.page}.png".replace(" ", ""),
                local_filename=str(self.path_page),
            )


if __name__ == "__main__":
    for key in _ARCHIVES:
        Quadrupel(issue="II,1", page=100).get_target()
