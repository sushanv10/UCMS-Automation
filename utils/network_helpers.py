"""Helpers for observing / slowing down the browser's network traffic."""
from playwright.sync_api import Page, Request

WRITE_METHODS = ("POST", "PUT", "PATCH")
API_RESOURCE_TYPES = ("xhr", "fetch")


def is_write_request(request: Request) -> bool:
    """True for XHR/fetch requests that write data (POST / PUT / PATCH)."""
    return request.method in WRITE_METHODS and request.resource_type in API_RESOURCE_TYPES


def delay_write_requests(page: Page, ms: int) -> None:
    """Delay every write request by `ms` milliseconds (reads are untouched)."""

    def handler(route):
        if is_write_request(route.request):
            page.wait_for_timeout(ms)
        route.continue_()

    page.route("**/*", handler)
