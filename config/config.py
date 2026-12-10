"""
Configuration module for UCMS automation framework.
Loads settings from environment variables / .env file.
"""

import os
from pathlib import Path

from dotenv import load_dotenv


# Load .env from project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


class Config:
    """Central configuration class."""

    # Application
    BASE_URL = os.getenv(
        "BASE_URL",
        "https://ucms.dev.geniussystems.com.np",
    )
    LOGIN_URL = f"{BASE_URL}/login"
    DASHBOARD_URL = f"{BASE_URL}/dashboard"
    NETWORK_EXPLORER_URL = f"{BASE_URL}/map"
    CATALOG_URL = f"{BASE_URL}/catalog/regions"
    ACCESS_NETWORK_URL = f"{BASE_URL}/access-network/olts"
    PORT_TRACE_URL = f"{BASE_URL}/port-trace"
    PORT_ALLOCATIONS_URL = f"{BASE_URL}/port-allocations"
    OUTAGES_URL = f"{BASE_URL}/outage-maintenance"
    PROTECTED_URL = NETWORK_EXPLORER_URL

    # Credentials
    VALID_USERNAME = os.getenv("VALID_USERNAME")
    VALID_PASSWORD = os.getenv("VALID_PASSWORD")
    LOCKED_USERNAME = os.getenv("LOCKED_USERNAME")
    LOCKED_PASSWORD = os.getenv("LOCKED_PASSWORD")
    RESTRICTED_USERNAME = os.getenv("RESTRICTED_USERNAME")
    RESTRICTED_PASSWORD = os.getenv("RESTRICTED_PASSWORD")

    # User display info
    USER_FULL_NAME = os.getenv("USER_FULL_NAME", "Sushan Vaidya")
    USER_INITIALS = os.getenv("USER_INITIALS", "SV")

    # Browser / Playwright
    HEADLESS = os.getenv("HEADLESS", "true").lower() in {"true", "1", "yes"}
    SLOW_MO = int(os.getenv("SLOW_MO", "0"))
    DEFAULT_TIMEOUT = int(os.getenv("DEFAULT_TIMEOUT", "30000"))
    VIEWPORT = {"width": 1920, "height": 1080}

    # Paths
    SCREENSHOTS_DIR = PROJECT_ROOT / "screenshots"
    REPORTS_DIR = PROJECT_ROOT / "reports"

    @classmethod
    def ensure_dirs(cls) -> None:
        """Create framework output directories if they do not exist."""
        cls.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        cls.REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    @classmethod
    def has_valid_credentials(cls) -> bool:
        """Return whether valid login credentials are configured."""
        return bool(cls.VALID_USERNAME and cls.VALID_PASSWORD)

    @classmethod
    def has_restricted_credentials(cls) -> bool:
        """Return whether restricted-role credentials are configured."""
        return bool(cls.RESTRICTED_USERNAME and cls.RESTRICTED_PASSWORD)