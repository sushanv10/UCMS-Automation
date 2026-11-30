"""
Authentication + navigation flows shared by every suite.

These are the preconditions almost every UCMS test needs ("be logged in with
the Coverage panel open"), implemented once instead of per test module.
Suites that TEST the login / explorer behaviour itself keep their own,
explicit steps.
"""
from pages.login_page import LoginPage
from pages.network_explorer_page import NetworkExplorerPage


def login(page, credentials: tuple[str, str]) -> LoginPage:
    """Open the Login page, sign in and wait for the Network Explorer URL."""
    login_page = LoginPage(page)
    username, password = credentials

    login_page.navigate()
    login_page.verify_login_page_visible()
    login_page.login(username, password)
    login_page.verify_login_successful()
    return login_page


def open_coverage(explorer: NetworkExplorerPage) -> None:
    """From a loaded Network Explorer: open the Coverage panel."""
    explorer.verify_page_loaded()
    explorer.open_coverage_panel()
    explorer.verify_coverage_panel_open()


def login_and_open_coverage(page, credentials: tuple[str, str]) -> NetworkExplorerPage:
    """Log in and open the Coverage panel. Returns the NetworkExplorerPage."""
    login(page, credentials)
    explorer = NetworkExplorerPage(page)
    open_coverage(explorer)
    return explorer
