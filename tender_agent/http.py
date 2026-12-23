"""Web calls with a few polite retries."""

import time

import requests

from .config import TIMEOUT_SECONDS


class PortalError(RuntimeError):
    """A tender portal did not give a usable answer."""


def call(method: str, url: str, tries: int = 4, **kwargs) -> requests.Response:
    """Try again when the portal is busy (429), broken (5xx) or unreachable."""
    problem = ""
    for attempt in range(tries):
        if attempt:
            time.sleep(2**attempt)  # 2, 4, 8 seconds
        try:
            response = requests.request(method, url, timeout=TIMEOUT_SECONDS, **kwargs)
        except (requests.ConnectionError, requests.Timeout) as error:
            problem = str(error)
            continue
        if response.ok:
            return response
        problem = f"HTTP {response.status_code}: {response.text[:300]}"
        if response.status_code != 429 and response.status_code < 500:
            break  # our request is wrong, trying again will not help
    raise PortalError(f"{url} failed. {problem}")
