"""
Test data for Network Explorer - Edit Point Details (TC_EDITPOINT_001 .. 101).

Region, network and row use the fixed names of the sheet and are created only
if missing. Points are NOT placed at fixed positions: each one is added at the
first free spot of the current map view (so it never overlaps another marker
and lands somewhere new on every run) and is found again by its coordinates.

* ``fresh=False`` points are only checked by the tests (their changes are cancelled
  or blocked): they are created once, found again by remembered coordinates and
  reused by every later run.
* ``fresh=True`` points are saved by their test, so each run adds a new one.
"""
import re
from dataclasses import dataclass, replace

from test_data import add_point_test_data as add_point_td
from test_data.common_test_data import (  # noqa: F401  (re-exported for the tests)
    IMG_ONERROR_PAYLOAD as IMG_ONERROR_PAYLOAD,
    SCRIPT_TAG_PAYLOAD as SCRIPT_TAG_PAYLOAD,
    SQL_QUOTE_PAYLOAD as SQL_QUOTE_PAYLOAD,
    STATUS_ACTIVE as STATUS_ACTIVE,
    STATUS_INACTIVE as STATUS_INACTIVE,
    UNAUTHENTICATED_MESSAGE as UNAUTHENTICATED_MESSAGE,
)

# ---------------------------------------------------------------------------
# Hierarchy
# ---------------------------------------------------------------------------
REGION_NAME = "Region-Edit_Point_Test"
NETWORK_NAME = "Network-Edit_Point_Test"
ROW_NAME = "Row-Edit_Point_Test"
NETWORK_OTHER = "Network-Edit_Point_Other"
ROW_OTHER = "Row-Edit_Point_Other"

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------
TYPE_CABINET = add_point_td.TYPE_CABINET
TYPE_CHAMBER = add_point_td.TYPE_CHAMBER
TYPE_RMU = add_point_td.TYPE_RMU
TYPE_POLE = add_point_td.TYPE_POLE
TYPE_BOX = add_point_td.TYPE_BOX
TYPE_HOUSEHOLD = add_point_td.TYPE_HOUSEHOLD
TYPE_POP = add_point_td.TYPE_POP
TYPE_LABEL = {**add_point_td.TYPE_LABELS, TYPE_CABINET: "Cabinet"}

# ---------------------------------------------------------------------------
# UI text
# ---------------------------------------------------------------------------
EM_DASH = "—"
TITLE_PREFIX = "Edit Point Details — "
POINT_ID_PATTERN = r"P\d{6}"
BOX_NAME_PATTERN = r"BOX-\d+"
NETWORK_SEPARATOR = " · "
FORM_LABELS = ("ID", "Point Name", "Network", "Type", "Landmark", "Geo Location")
NAME_LABEL = "Point Name"
BOX_LABEL = "Box Label"
HELPER_CABINET_NAME = "System-generated cabinet name, it cannot be changed."
HELPER_BOX_LABEL = "System-assigned box label, it cannot be changed."
HELPER_CHAMBER_NAME = "System-generated chamber name, it cannot be changed."
MAP_HELPER = (
    "Enter coordinates above or click on the map to place a marker. "
    "Drag the marker to adjust its position."
)
MAP_HELPER_PRECISE = "Click on the map or enter coordinates to place the point precisely."
ATTRIBUTION = ("Leaflet", "OpenStreetMap contributors")
NAME_REQUIRED = "Point Name is required."
GEO_FORMAT_ERROR = add_point_td.GEO_FORMAT_ERROR
# The app answers out-of-range coordinates with its format message (as in Add Point).
LATITUDE_RANGE = re.compile(r"Latitude must be between -90 and 90|Invalid format", re.I)
LONGITUDE_RANGE = re.compile(r"Longitude must be between -180 and 180|Invalid format", re.I)
NAME_TOO_LONG = add_point_td.NAME_TOO_LONG
SAVED_TOAST = re.compile(r"updated|saved|success", re.I)
NO_NETWORK_CONNECTION = add_point_td.NO_NETWORK_CONNECTION
PERMISSION_ERROR = "Missing required permission [point.update]."
LOADING_BUTTON = re.compile(r"Please wait", re.I)

# ---------------------------------------------------------------------------
# Values typed by the tests
# ---------------------------------------------------------------------------
LANDMARK_BANK = "Near ABC Bank"
LANDMARK_FUEL = "Near Fuel Station"
LANDMARK_RESTAURANT = "Angel Restaurant and Bar"
LANDMARK_NEPALI = "नेपाल बैंक"
LANDMARK_FUEL_PADDED = " Near Fuel Station "
LANDMARK_LONG = "L" * 500
NAME_LONG = "M" * 255
NAME_TOO_LONG_VALUE = "R" * 256
NAME_PADDED = " Edit_Point_Trimmed "
NAME_TRIMMED = "Edit_Point_Trimmed"
NAME_SPACES = "   "
NAME_SINGLE_CHAR = "E"
NAME_UNSAVED = "Edit_Title_Unsaved_Name"
NAME_CLOSE_ICON = "Edit_Close_Icon_Name"
NAME_CANCEL = "Edit_Cancel_Name"
NAME_VALID_AFTER_ERROR = "Edit_Point_Valid_Name"
NAME_UPDATED = "Edit_Point_Name_Updated"
NAME_DUPLICATE_UPDATED = "Edit_Point_Double_Click_Updated"
NAME_NOTIFICATION_UPDATED = "Edit_Point_Notification_Updated"
NAME_OFFLINE_UPDATED = "Edit_Point_Offline_Updated"
NAME_REOPEN_UPDATED = "Edit_Point_Reopen_Updated"
NAME_DETAILS_AFTER_UPDATED = "Edit_Point_Details_After_Updated"
NAME_RELOAD_UPDATED = "Edit_Point_Reload_Updated"
NAME_SESSION_UPDATED = "Edit_Point_Session_Updated"
NAME_CABINET_TAMPER = "CAB99"
NAME_BOX_TAMPER = "BOX-999999"
TYPED_ID = "P999999"
TYPED_CABINET_NAME = "CAB99"
TYPED_BOX_LABEL = "BOX-999999"
TYPED_CHAMBER_NAME = "CH99"
TYPED_APPENDIX = "ABC"
TYPED_FIRST_CHARACTER = "X"
LANDMARK_TAMPER_ID = "Tamper ID Landmark"
LANDMARK_TAMPER_CABINET = "Cabinet tamper landmark"
LANDMARK_TAMPER_BOX = "Box tamper landmark"
LANDMARK_TAMPER_TYPE = "Type tamper landmark"
LANDMARK_TAMPER_NETWORK = "Network tamper landmark"
LANDMARK_NO_NETWORK = "No network landmark"
LANDMARK_UNSAVED = "Cancel landmark"
LANDMARK_ESCAPE = "Esc landmark"
LANDMARK_VALIDATION = "Validation landmark"
LANDMARK_LOADING = "Loading state landmark"
LANDMARK_PAYLOAD = "Payload landmark"
LANDMARK_RELOAD = "Reload landmark"
LANDMARK_REOPEN = "Reopen landmark"
LANDMARK_OFFLINE = "Offline landmark"
LANDMARK_SESSION = "Session landmark"
LANDMARK_RESTRICTED = "Restricted landmark"
TAMPERED_TYPE = add_point_td.TYPE_POLE
ATTEMPT_OTHER_NETWORK = "Edit_Point_Other"

# Coordinates typed into Geo Location
GEO_GO_TARGET = "27.700769, 85.300140"
GEO_INVALID_FORMAT = "abc, xyz"
GEO_OUT_OF_RANGE = "600, 800"
GEO_BAD_LONGITUDE = "-38.025728632540995, 11153.01909218751"
GEO_MIN_DECIMALS = 6
GEO_TOLERANCE = 1e-6

# Marker moves (px) and map clicks
DRAG_PX_SMALL = 60
DRAG_PX_LOCATION = 80
DRAG_PX_LANDMARK = 200
DRAG_PX_STACK = 150
MAP_CLICK = (0.75, 0.30)
ZOOM_CLICKS = 3
WHEEL_NOTCHES = 3

# Keyboard
TAB_PRESSES = 16   # the sheet lists 10; the map marker and attribution links also take Tab
TAB_ORDER = ("landmark", "geo", "go", "zoom in", "zoom out", "fullscreen",
             "active", "cancel", "save")

# Cabinet
CHAMBERS_PER_CABINET = 32
CHAMBER_INDEX_FIRST = 0
CHAMBER_INDEX_SECOND = 1
CHAMBER_INDEX_THIRD = 2
CHAMBER_INDEX_FOURTH = 3


# ---------------------------------------------------------------------------
# Points
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class EditPoint:
    type_code: str
    name: str | None = None      # None: the system names it (Cabinet, Box)
    landmark: str = ""
    active: bool = True
    fresh: bool = False          # True: created for one test that saves it


# Read-only (shared per test session)
CHAMBER = EditPoint(TYPE_CHAMBER, "Edit_Chamber_Test")
RMU = EditPoint(TYPE_RMU, "Edit_RMU_Test")
POLE = EditPoint(TYPE_POLE, "Edit_Pole_Test")
HOUSEHOLD = EditPoint(TYPE_HOUSEHOLD, "Edit_Household_Test")
POP = EditPoint(TYPE_POP, "Edit_POP_Test")
POP_WITH_LANDMARK = EditPoint(TYPE_POP, "Edit_POP_Test", LANDMARK_RESTAURANT)
BOX = EditPoint(TYPE_BOX)
CABINET = EditPoint(TYPE_CABINET)
LANDMARK_EXISTING = EditPoint(TYPE_CHAMBER, "Edit_Point_Landmark_Existing_Test", LANDMARK_BANK)
GEO_PREFILL = EditPoint(TYPE_CHAMBER, "Edit_Point_Geo_Prefill_Test")
GEO_DRAG = EditPoint(TYPE_CHAMBER, "Edit_Point_Geo_Drag_Test")
GEO_CLICK = EditPoint(TYPE_CHAMBER, "Edit_Point_Geo_Click_Test")
GEO_GO = EditPoint(TYPE_CHAMBER, "Edit_Point_Geo_Go_Test")
INACTIVE = EditPoint(TYPE_CHAMBER, "Edit_Point_Inactive_Test", active=False)
VALIDATION = EditPoint(TYPE_CHAMBER, "Edit_Point_Validation_Test")
OFFLINE = EditPoint(TYPE_CHAMBER, "Edit_Point_Offline_Test")
RESTRICTED = EditPoint(TYPE_CHAMBER, "Edit_Point_Restricted_User_Test")

# Saved by their test (one per test)
CHAMBER_FRESH = replace(CHAMBER, fresh=True)
RMU_FRESH = replace(RMU, fresh=True)
CABINET_FRESH = replace(CABINET, fresh=True)
BOX_FRESH = replace(BOX, fresh=True)
NAME_UPDATE = EditPoint(TYPE_CHAMBER, "Edit_Point_Name_Update_Test", fresh=True)
UNCHANGED_NAME = EditPoint(TYPE_CHAMBER, "Edit_Point_Unchanged_Name_Test", fresh=True)
MAX_LENGTH = EditPoint(TYPE_CHAMBER, "Edit_Point_Max_Length_Test", fresh=True)
SCRIPT_NAME = EditPoint(TYPE_CHAMBER, "Edit_Point_Script_Name_Test", fresh=True)
SQL_NAME = EditPoint(TYPE_CHAMBER, "Edit_Point_SQL_Name_Test", fresh=True)
TRIM_NAME = EditPoint(TYPE_CHAMBER, "Edit_Point_Trim_Test", fresh=True)
SINGLE_CHAR = EditPoint(TYPE_CHAMBER, "Edit_Point_Single_Char_Test", fresh=True)
DUPLICATE_TEST = EditPoint(TYPE_CHAMBER, "Edit_Point_Duplicate_Test", fresh=True)
DUPLICATE_EXISTING = EditPoint(TYPE_CHAMBER, "Edit_Point_Duplicate_Existing", fresh=True)
TYPE_TAMPER = EditPoint(TYPE_CHAMBER, "Edit_Point_Type_Tamper_Test", fresh=True)
NETWORK_TAMPER = EditPoint(TYPE_CHAMBER, "Edit_Point_Network_Tamper_Test", fresh=True)
LANDMARK_UPDATE = EditPoint(TYPE_CHAMBER, "Edit_Point_Landmark_Update_Test", fresh=True)
LANDMARK_CLEAR = EditPoint(TYPE_CHAMBER, "Edit_Point_Landmark_Clear_Test", LANDMARK_BANK, fresh=True)
LANDMARK_SCRIPT = EditPoint(TYPE_CHAMBER, "Edit_Point_Landmark_Script_Test", fresh=True)
LANDMARK_SQL = EditPoint(TYPE_CHAMBER, "Edit_Point_Landmark_SQL_Test", fresh=True)
LANDMARK_LONG_POINT = EditPoint(TYPE_CHAMBER, "Edit_Point_Landmark_Long_Test", fresh=True)
LANDMARK_TRIM = EditPoint(TYPE_CHAMBER, "Edit_Point_Landmark_Trim_Test", fresh=True)
LANDMARK_NEPALI_POINT = EditPoint(TYPE_CHAMBER, "Edit_Point_Landmark_Nepali_Test", fresh=True)
LANDMARK_AUTO = EditPoint(TYPE_CHAMBER, "Edit_Point_Landmark_Auto_Test", LANDMARK_BANK, fresh=True)
GEO_UNCHANGED = EditPoint(TYPE_CHAMBER, "Edit_Point_Geo_Unchanged_Test", fresh=True)
LOCATION_SAVE = EditPoint(TYPE_CHAMBER, "Edit_Point_Location_Save_Test", fresh=True)
FULLSCREEN = EditPoint(TYPE_CHAMBER, "Edit_Point_Fullscreen_Test", fresh=True)
ACTIVE_OFF = EditPoint(TYPE_CHAMBER, "Edit_Point_Active_Off_Test", fresh=True)
ACTIVE_ON = EditPoint(TYPE_CHAMBER, "Edit_Point_Active_On_Test", active=False, fresh=True)
NO_CHANGE = EditPoint(TYPE_CHAMBER, "Edit_Point_No_Change_Test", LANDMARK_BANK, fresh=True)
LOADING = EditPoint(TYPE_CHAMBER, "Edit_Point_Loading_Test", fresh=True)
DOUBLE_CLICK = EditPoint(TYPE_CHAMBER, "Edit_Point_Double_Click_Test", fresh=True)
NOTIFICATION = EditPoint(TYPE_CHAMBER, "Edit_Point_Notification_Test", fresh=True)
PAYLOAD = EditPoint(TYPE_CHAMBER, "Edit_Point_Payload_Test", fresh=True)
REOPEN = EditPoint(TYPE_CHAMBER, "Edit_Point_Reopen_Test", fresh=True)
DETAILS_AFTER = EditPoint(TYPE_CHAMBER, "Edit_Point_Details_After_Test", fresh=True)
RELOAD = EditPoint(TYPE_CHAMBER, "Edit_Point_Reload_Test", fresh=True)
SESSION = EditPoint(TYPE_CHAMBER, "Edit_Point_Session_Test", fresh=True)

# TC_034 / TC_039: every other type, in the order of the sheet
OTHER_TYPES = (RMU, POLE, HOUSEHOLD, POP, BOX, CABINET)