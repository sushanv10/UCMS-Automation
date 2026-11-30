"""
Session / authentication helpers shared by every suite.

Centralises the "simulate an expired or cleared session" logic that was
previously copy-pasted into several test modules.
"""
import re

from playwright.sync_api import Locator, Page, expect

# Matches the Login URL regardless of the host (used after a rejected request).
LOGIN_URL_PATTERN = re.compile(r".*/login")


def clear_session(page: Page) -> None:
    """Clear authentication cookies, localStorage and sessionStorage."""
    page.context.clear_cookies()
    page.evaluate("() => { localStorage.clear(); sessionStorage.clear(); }")


def expire_session_cookies(page: Page, value: str = "expired") -> None:
    """
    Invalidate the auth token while keeping the cookies: every cookie is
    re-added with a junk value (the server then rejects the next request).
    """
    cookies = page.context.cookies()
    page.context.clear_cookies()
    page.context.add_cookies([{**cookie, "value": value} for cookie in cookies])


def expect_session_rejected(
    page: Page,
    unauthenticated_toast: Locator,
    toast_timeout: int = 8000,
    redirect_timeout: int = 10000,
) -> None:
    """
    The request was blocked because the session is invalid: either the
    'Unauthenticated.' toast is shown or the app redirected to Login.
    """
    try:
        expect(unauthenticated_toast).to_be_visible(timeout=toast_timeout)
    except AssertionError:
        expect(page).to_have_url(LOGIN_URL_PATTERN, timeout=redirect_timeout)
