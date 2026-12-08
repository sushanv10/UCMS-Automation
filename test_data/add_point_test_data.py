"""Test data for Network Explorer - Add Point (TC_ADDPOINT_001 ... 104)."""
import re

from test_data.common_test_data import (
    CANCEL_BUTTON_LABEL as CANCEL_BUTTON_LABEL,
    IMG_ONERROR_PAYLOAD,
    LARGE_SQUARE_POLYGON_POINTS,
    MAX_NAME_LENGTH as MAX_NAME_LENGTH,
    NO_NETWORK_CONNECTION as NO_NETWORK_CONNECTION,
    SCRIPT_TAG_PAYLOAD,
    SMALL_TRIANGLE_POLYGON_POINTS,
    SQL_QUOTE_PAYLOAD as SQL_QUOTE_PAYLOAD,
    UNAUTHENTICATED_MESSAGE as UNAUTHENTICATED_MESSAGE,
)

# Shared fixtures (created only if missing)
REGION_NAME = "Region-Add_Point_Test"
NETWORK_NAME = "Network-Add_Point_Test"
ROW_NAME = "Row - Add_Point_Test"
NETWORK_SECOND = "Network-Add_Point_Second_Test"
ROW_SECOND = "Row-Add_Point_Second_Test"
ALTERNATE_ROW = "Row-Add_Point_Alternate_Test"
NETWORK_LALITPUR = "Network-Add_Point_Lalitpur_Test"
ROW_LALITPUR = "Row-Add_Point_Lalitpur_Test"
NETWORK_POLYGON_POINTS = LARGE_SQUARE_POLYGON_POINTS
ROW_POLYGON_POINTS = SMALL_TRIANGLE_POLYGON_POINTS

# UI copy
MODAL_TITLE = "Add Point"
IMPORT_BUTTON_LABEL = "Import points"
MAP_EMPTY_TEXT = "Select a row in Coverage to render the map."
ACTIVE_COVERAGE_TITLE = "Active coverage"
ADD_MARKER_TOOLTIP = "Add marker"
PLACEMENT_TOOLTIP = re.compile(r"Click on map to add a point \(click again to cancel\)", re.I)
POINT_NAME_PLACEHOLDER = "e.g., Point A1"
LANDMARK_PLACEHOLDER = "e.g., Near ABC Bank"
GEO_PLACEHOLDER = re.compile(r"Enter GPS coordinates", re.I)
NETWORK_OPTIONAL_HELPER = re.compile(r"Leave blank to create the point without a network", re.I)
NETWORK_HELPER = re.compile(r"a point cannot be created without a network", re.I)
CABINET_HELPER = re.compile(r"next cabinet number|32 chambers", re.I)
BULK_NETWORK_HELPER = re.compile(r"Applied to all imported points", re.I)
CSV_REQUIRED_COLUMNS = re.compile(r"Required columns:\s*label,\s*type,\s*lat,\s*lng", re.I)
ISOLATED_PANEL_TITLE = re.compile(r"Isolated points", re.I)
ISOLATED_SCOPE_TEXT = re.compile(r"Selected network.*not in Row Points", re.I)

TYPE_OPTIONS = ["-- Select Type --", "Cabinet", "Chamber", "RMU", "Pole",
                "Box", "Household", "POP", "MMR"]
TYPE_CABINET = "CA"
TYPE_CHAMBER = "CH"
TYPE_RMU = "RM"
TYPE_POLE = "PO"
TYPE_BOX = "BX"
TYPE_HOUSEHOLD = "HO"
TYPE_POP = "PP"
TYPE_MMR = "MMR"
TYPES_WITH_NAME = {TYPE_CHAMBER, TYPE_RMU, TYPE_POLE, TYPE_HOUSEHOLD, TYPE_POP, TYPE_MMR}

# Hover card lines: type, point code (e.g. P001058), point name
POINT_CODE_PATTERN = r"^P\d{4,}$"
TYPE_LABELS = {"BX": "Box", "CH": "Chamber", "RM": "RMU", "PO": "Pole",
               "HO": "Household", "PP": "POP", "MMR": "MMR"}

BOX_NAME_PATTERN = r"BOX-\d+"            # auto-generated, e.g. BOX-000169
CABINET_STACK_SIZE = 33                  # 1 cabinet + 32 chambers on one pin

POINT_DETAILS_TITLE = re.compile(r"^Point Details")

# Messages
POINT_NAME_REQUIRED = "Point Name is required"
TYPE_REQUIRED = "Type is required"
GEO_FORMAT_ERROR = "Invalid format. Use: lat, lng (e.g., 27.7172, 85.3240)"
NAME_TOO_LONG = re.compile(r"255|too long|maximum", re.I)
SUCCESS_PATTERN = re.compile(r"(created|saved|import).*success|success.*(created|saved|import)", re.I)
CREATE_FAILED = re.compile(r"Failed to create point|please try again", re.I)
NETWORK_INVALID = re.compile(r"selected network is invalid", re.I)
PERMISSION_PATTERN = re.compile(r"permission|unauthori[sz]ed|forbidden|not allowed", re.I)

# Map placement
MIN_MARKER_GAP_PX = 45        # free space required around a new pin
MAX_ZOOM_STEPS = 3            # zoom in when the visible area is full
BULK_LAT_RANGE = (27.700000, 27.730000)
BULK_LNG_RANGE = (85.300000, 85.340000)

# Names and inputs (tests wrap saved names with unique())
POINT_WHITESPACE = "   "
POINT_OVER_MAX = "P" * (MAX_NAME_LENGTH + 1)
POINT_XSS_NAME = SCRIPT_TAG_PAYLOAD
POINT_LANDMARK = "Near ABC Bank"
POINT_LANDMARK_XSS = IMG_ONERROR_PAYLOAD
LANDMARK_AUTO_GEO = "27.704898728603435, 85.3190205488956"
VALID_GEO = "27.703368760371916, 85.31110532460806"

CSV_HEADER = "label,type,lat,lng,landmark,active"
BULK_MISSING_LNG = "label,type,lat\nPoint_Bulk_Missing_Column_1,PO,27.7170"
BULK_INVALID_TYPE = f"{CSV_HEADER}\nPoint_Bulk_Invalid_Type_1,ZZ,27.7170,85.3200,,true"
BULK_INVALID_LAT = f"{CSV_HEADER}\nPoint_Bulk_Invalid_Range_1,PO,200,85.3200,,true"
BULK_CANCEL = f"{CSV_HEADER}\nPoint_Bulk_Cancel_1,PO,27.7170,85.3200,,true"