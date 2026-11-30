"""
Application-level constants shared by several test-data modules.

Only values that describe the APPLICATION (UI labels, messages, limits,
polygon geometry, injection payloads) live here. Scenario-specific names
(e.g. "Edit_Network_Cancel_Test") stay in the module of the suite that owns
them.

Each suite's *_test_data module imports what it needs from here and keeps
its original constant names, so ``td.SOME_NAME`` keeps working everywhere.
"""
import re

# ---------------------------------------------------------------------------
# Notifications / validation messages
# ---------------------------------------------------------------------------
UNAUTHENTICATED_MESSAGE = "Unauthenticated."
NO_NETWORK_CONNECTION = "Unable to reach the server. Check your connection and try again."
SERVER_UNREACHABLE_MESSAGE = "Something went wrong on the server. Please try again later."
LABEL_TOO_LONG_MESSAGE = "The label field must not be greater than 255 characters."
DETAILS_TOO_LONG_FRAGMENT = "must not be greater than"
NETWORK_NAME_REQUIRED_MESSAGE = "Network Name is required"
REGION_NAME_REQUIRED_MESSAGE = "Region Name is required"
DUPLICATE_ERROR_PATTERN = re.compile(
    r"already exists|already been taken|duplicate", re.IGNORECASE
)
RAW_SERVER_ERROR_PATTERN = re.compile(r"traceback|stack trace", re.IGNORECASE)
NO_PERMISSIONS_MESSAGE = "Missing required permission [network.update]."
NO_NETWORK_CONNECTION = "Unable to reach the server. Check your connection and try again."

# ---------------------------------------------------------------------------
# UI labels / text
# ---------------------------------------------------------------------------
CANCEL_BUTTON_LABEL = "Cancel"
ACTIVE_CHECKBOX_LABEL = "Active"
DETAILS_LABEL = "Details"
COVERAGE_AREA_LABEL = "Coverage area"
LOADING_BUTTON_TEXT = "Please wait"
NETWORK_NAME_PLACEHOLDER = "e.g., Lalitpur"
NO_POLYGON_MESSAGE = "No coverage polygon defined."
STATUS_ACTIVE = "Active"
STATUS_INACTIVE = "Inactive"

# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------
MAX_NAME_LENGTH = 255

# ---------------------------------------------------------------------------
# Leaflet polygon geometry (relative positions inside the map box)
# ---------------------------------------------------------------------------
# Square covering the middle of the map.
SQUARE_POLYGON_POINTS = [(0.30, 0.30), (0.70, 0.30), (0.70, 0.70), (0.30, 0.70)]
# Large square - parent boundary that row polygons fit inside.
LARGE_SQUARE_POLYGON_POINTS = [(0.10, 0.10), (0.90, 0.10), (0.90, 0.90), (0.10, 0.90)]
# Small triangle in the centre of the map.
SMALL_TRIANGLE_POLYGON_POINTS = [(0.40, 0.40), (0.60, 0.40), (0.50, 0.60)]

# ---------------------------------------------------------------------------
# Injection payloads
# ---------------------------------------------------------------------------
SCRIPT_TAG_PAYLOAD = "<script>alert(1)</script>"
IMG_ONERROR_PAYLOAD = "<img src=x onerror=alert(1)>"
BOLD_IMG_ONERROR_PAYLOAD = "<b>Bold</b><img src=x onerror=alert(1)>"
SQL_QUOTE_PAYLOAD = "' OR '1'='1"
