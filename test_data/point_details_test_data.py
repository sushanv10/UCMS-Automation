"""
Test data for Network Explorer - Point Details (TC_POINTDETAILS_001 .. 066).

Region / network / row and every point use the fixed names of the test case
sheet and are created ONLY if they are missing. Each point is placed by a map
click at its own position (fractions of the browser window width / height);
the first eight positions are the ones written in the sheet, the others keep
the scenario points of the sheet apart so no two markers overlap.
"""
from dataclasses import dataclass

from test_data import add_point_test_data as add_point_td
from test_data.common_test_data import (
    SCRIPT_TAG_PAYLOAD as SCRIPT_TAG_PAYLOAD,
    SQL_QUOTE_PAYLOAD as SQL_QUOTE_PAYLOAD,
    STATUS_ACTIVE as STATUS_ACTIVE,
    STATUS_INACTIVE as STATUS_INACTIVE,
    UNAUTHENTICATED_MESSAGE as UNAUTHENTICATED_MESSAGE,
)

# ---------------------------------------------------------------------------
# Hierarchy (ensure-only)
# ---------------------------------------------------------------------------
REGION_NAME = "Region-Point_Details_Test"
NETWORK_NAME = "Network-Point_Details_Test"
ROW_NAME = "Row-Point_Details_Test"

# ---------------------------------------------------------------------------
# Point types (codes of the Add Point "Type" select) and displayed labels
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
# UI text and formats
# ---------------------------------------------------------------------------
EM_DASH = "—"
POINT_ID_PATTERN = r"P\d{6}"                 # "P" + 6 digits
BOX_NAME_PATTERN = r"BOX-\d{6}"              # system name of a Box
CABINET_NAME_PATTERN = r"CAB\d+"             # system name of a Cabinet
HEADER_PREFIX = "Point Details — "
ADD_TO_ROW_TOOLTIP = "Add to row"
PIPES_COLUMNS = ("To this point", "Through this point", "From this point")
NO_CONNECTED_POINTS = "No connected points."
NONE_TEXT = "None"

# Cabinet / chambers
CHAMBERS_PER_CABINET = 32
CHAMBERS_PER_GRID_ROW = 5
CABINET_STACK_SIZE = add_point_td.CABINET_STACK_SIZE   # 1 cabinet + 32 chambers
CABINET_TYPE_LABEL = TYPE_LABEL[TYPE_CABINET]
CHAMBER_TYPE_LABEL = TYPE_LABEL[TYPE_CHAMBER]

# Accent colour of each section title bar
ACCENT_CONNECTED = "green"
ACCENT_PIPES = "blue"
ACCENT_FIBER = "orange"
ACCENT_DEVICES = "purple"

# Narrow viewport (TC_045)
NARROW_VIEWPORT = {"width": 440, "height": 956}

# Keyboard (TC_043 / TC_044)
TAB_PRESSES_FOR_ORDER = 12
TAB_PRESSES_TO_LAST_CONTROL = 40
TAB_PRESSES_PAST_LAST = 3

# Text typed into the read-only fields (TC_037)
TYPED_TEXT = "abc123"

# Values set by the edit scenario (TC_038)
EDIT_LANDMARK = "Near Fuel Station"


# ---------------------------------------------------------------------------
# Points
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PointSpec:
    """One point of the sheet: how it is created and where it is clicked."""

    type_code: str
    pos: tuple[float, float]            # (x, y) as fractions of the window
    name: str | None = None             # None: the system names it (Cabinet, Box)
    landmark: str = ""
    active: bool = True


# Positions written in the sheet
CHAMBER = PointSpec(TYPE_CHAMBER, (0.60, 0.40), "Chamber-Point_Details_Test")
RMU = PointSpec(TYPE_RMU, (0.63, 0.40), "RMU-Point_Details_Test")
POLE = PointSpec(TYPE_POLE, (0.50, 0.55), "Pole-Point_Details_Test")
BOX = PointSpec(TYPE_BOX, (0.55, 0.70))
HOUSEHOLD = PointSpec(TYPE_HOUSEHOLD, (0.40, 0.55), "Household-Point_Details_Test")
POP = PointSpec(
    TYPE_POP, (0.65, 0.55), "POP-Point_Details_Test",
    landmark="Angel Restaurant and Bar",
)
CABINET = PointSpec(TYPE_CABINET, (0.38, 0.40))
CABINET_SECOND = PointSpec(TYPE_CABINET, (0.50, 0.40))

# Scenario points of the sheet (own positions so the markers never overlap)
CHAMBER_INACTIVE = PointSpec(
    TYPE_CHAMBER, (0.58, 0.30), "Chamber-Point_Details_Inactive_Test", active=False
)
CHAMBER_SCRIPT = PointSpec(TYPE_CHAMBER, (0.50, 0.30), SCRIPT_TAG_PAYLOAD)
CHAMBER_SQL_LANDMARK = PointSpec(
    TYPE_CHAMBER, (0.54, 0.30), "Chamber-Point_Details_SQL_Landmark_Test",
    landmark=SQL_QUOTE_PAYLOAD,
)
CHAMBER_LONG = PointSpec(
    TYPE_CHAMBER, (0.70, 0.40), "M" * 255, landmark="L" * 255
)
CHAMBER_EDIT = PointSpec(
    TYPE_CHAMBER, (0.68, 0.62), "Chamber-Point_Details_Edit_Test"
)

# TC_006: order in which the seven types are opened
ALL_TYPES_ORDER = (CABINET, CHAMBER, RMU, POLE, BOX, HOUSEHOLD, POP)