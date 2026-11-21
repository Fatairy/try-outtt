"""Bounded, allowlisted HTTPS GET for public price pages (standard library only).

* https only, host must be in the caller's allowlist (checked before any I/O and on redirects)
* a plain GET without query string; nothing from any BoQ is ever sent
* generic user agent, timeout, bounded retry on transient errors, maximum response size
* no login, CAPTCHA or paywall handling
"""

import time
import urllib.error
import urllib.request
from collections.abc import Callable, Collection
from dataclasses import dataclass
from urllib.parse import urlsplit

USER_AGENT = "boq-price-reference-collector/0.1 (public price list check)"


class FetchError(Exception):
    """The page could not be fetched."""


class DisallowedSourceError(FetchError):
    """The URL (or a redirect target) is not an allowlisted https address."""


class TooLargeError(FetchError):
    """The response exceeded the size limit."""


@dataclass(frozen=True)
class FetchResult:
    body: bytes
    final_url: str


def _check_allowed(url: str, allowed_hosts: Collection[str]) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in allowed_hosts:
        raise DisallowedSourceError("URL is not an allowlisted https address")
    if parts.query or parts.fragment or parts.username or parts.password:
        raise DisallowedSourceError("URL must be a plain address without query or credentials")


class AllowlistRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse redirects that leave the allowlist (or downgrade to http)."""

    def __init__(self, allowed_hosts: Collection[str]):
        super().__init__()
        self._allowed_hosts = allowed_hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_allowed(newurl, self._allowed_hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(
    url: str,
    *,
    allowed_hosts: Collection[str],
    timeout: float = 20.0,
    retries: int = 2,
    max_bytes: int = 2_000_000,
    opener: Callable | None = None,
    sleep: Callable[[float], None] | None = None,
) -> FetchResult:
    sleep = sleep or time.sleep
    _check_allowed(url, allowed_hosts)
    if opener is None:
        opener = urllib.request.build_opener(AllowlistRedirectHandler(allowed_hosts)).open
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"}, method="GET"
    )
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        if attempt:
            sleep(0.5 * attempt)
        try:
            with opener(request, timeout=timeout) as response:
                final_url = response.geturl() if hasattr(response, "geturl") else url
                _check_allowed(final_url, allowed_hosts)
                body = response.read(max_bytes + 1)
        except urllib.error.HTTPError as error:
            if error.code < 500:
                raise FetchError(f"HTTP {error.code}") from None
            last_error = error
            continue
        except OSError as error:  # URLError, timeouts, connection resets
            last_error = error
            continue
        if len(body) > max_bytes:
            raise TooLargeError("response exceeds the size limit")
        return FetchResult(body=body, final_url=final_url)
    raise FetchError(f"fetch failed after {retries + 1} attempts ({type(last_error).__name__})")
