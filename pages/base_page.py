"""Behaviour shared by every top-level page object (Login, NavBar, Network Explorer)."""
from playwright.sync_api import Page, expect


class BasePage:
    def __init__(self, page: Page):
        self.page = page

    def verify_url(self, expected_url, timeout: int = 15000):
        """Assert the current URL (string or regex) - the single place this is defined."""
        expect(self.page).to_have_url(expected_url, timeout=timeout)

    def refresh_page(self):
        """Refresh the current page."""
        self.page.reload(wait_until="domcontentloaded")
