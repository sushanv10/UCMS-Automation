"""
Test data for Network Explorer - Point Details (TC_POINTDETAILS_001 .. 064).

Region, network and row use the fixed sheet names and are created ONLY if
missing. Points also use their fixed sheet names/properties and are created
via Add Point at the first clear map position ONLY if they do not already
exist in the network.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from test_data import add_point_test_data as add_point_td
from test_data.common_test_data import (  # noqa: F401
    LARGE_SQUARE_POLYGON_POINTS,
    SCRIPT_TAG_PAYLOAD as SCRIPT_TAG_PAYLOAD,
    SMALL_TRIANGLE_POLYGON_POINTS,
    SQL_QUOTE_PAYLOAD as SQL_QUOTE_PAYLOAD,
    STATUS_ACTIVE as STATUS_ACTIVE,
    STATUS_INACTIVE as STATUS_INACTIVE,
    UNAUTHENTICATED_MESSAGE as UNAUTHENTICATED_MESSAGE,
)

# ---------------------------------------------------------------------------
# Hierarchy (fixed sheet names, ensure-only)
# ---------------------------------------------------------------------------
REGION_NAME = "Region-Point_Details_Test_02"
NETWORK_NAME = "Network-Point_Details_Test_02"
ROW_NAME = "Row-Point_Details_Test_02"
NETWORK_POLYGON_POINTS = LARGE_SQUARE_POLYGON_POINTS
ROW_POLYGON_POINTS = SMALL_TRIANGLE_POLYGON_POINTS

# ---------------------------------------------------------------------------
# Point types
# ---------------------------------------------------------------------------
TYPE_CABINET = add_point_td.TYPE_CABINET
TYPE_CHAMBER = add_point_td.TYPE_CHAMBER
TYPE_RMU = add_point_td.TYPE_RMU
TYPE_POLE = add_point_td.TYPE_POLE
TYPE_BOX = add_point_td.TYPE_BOX
TYPE_HOUSEHOLD = add_point_td.TYPE_HOUSEHOLD
TYPE_POP = add_point_td.TYPE_POP

TYPE_LABELS = {**add_point_td.TYPE_LABELS, TYPE_CABINET: "Cabinet"}

# Order tested in TC_POINTDETAILS_006
ALL_POINT_TYPES_ORDER = (
    TYPE_CABINET,
    TYPE_CHAMBER,
    TYPE_RMU,
    TYPE_POLE,
    TYPE_BOX,
    TYPE_HOUSEHOLD,
    TYPE_POP,
)

# ---------------------------------------------------------------------------
# UI copy and patterns
# ---------------------------------------------------------------------------
EM_DASH = "—"
MODAL_TITLE_PREFIX = "Point Details — "
POINT_ID_PATTERN = r"P\d{6}"
BOX_NAME_PATTERN = r"BOX-\d{6}"
CABINET_NAME_PATTERN = r"CAB\d+"

FIELD_LABELS_ORDER = (
    "Type",
    "Landmark",
    "Linked row(s)",
    "Associated network",
    "Status",
)

SECTIONS_ORDER = (
    "Connected points",
    "Pipes",
    "Fiber cables",
    "Network Devices & Equipment",
)

COLUMNS_ORDER = ("To this point", "Through this point", "From this point")

NO_CONNECTED_POINTS = "No connected points."
NONE_TEXT = "None"
ADD_TO_ROW_TOOLTIP = "Add to row"
MANAGE_ROW_TITLE = re.compile(r"Manage row placement", re.I)
CORE_PORT_MAPPING_TITLE = "Core/Port Mapping"
HELP_GUIDE_TITLE = re.compile(r"Point Details Guide", re.I)
EDIT_POINT_TITLE = re.compile(r"^Edit Point Details", re.I)

FOOTER_NOTE = (
    "Use the link icon in the header to open Core/Port Mapping "
    "for fiber cores and device ports."
)

# Header icon titles (left to right)
HEADER_ICON_TITLES = (
    "Help",
    "Core/Port Mapping",
    "Edit point",
    "Delete point",
    "Close",
)

# Section '+' button titles
ADD_PIPE_TITLE = "Add Pipe"
ADD_FIBER_TITLE = "Add Fiber"
ADD_DEVICE_TITLE = "Add Network Device or Equipment"

# Cabinet Chambers section
CHAMBERS_TITLE = "CHAMBERS"
CHAMBERS_PER_CABINET = 32
CABINET_STACK_SIZE = 33
ASSIGN_EXISTING_CHAMBER_BUTTON = "Assign existing chamber"
ADD_CHAMBER_BUTTON = "Add chamber"
LEGEND_LINKED_CHAMBER = "Linked chamber"
LEGEND_EMPTY_SLOT = "Empty slot"
CHAMBER_GRID_COLUMNS = 5


def chamber_limit_message(cabinet: str) -> str:
    return f"{cabinet} already has 32 chambers, which is the current limit of 32."


# ---------------------------------------------------------------------------
# Test values
# ---------------------------------------------------------------------------
LANDMARK_RESTAURANT = "Angel Restaurant and Bar"
LONG_NAME_255 = "M" * 255
LONG_LANDMARK_255 = "L" * 255
READONLY_TYPED_TEXT = "abc123"
NARROW_VIEWPORT = {"width": 440, "height": 956}
TAB_MAX_PRESSES = 16


# ---------------------------------------------------------------------------
# Point specs (fixed sheet names, ensure-only)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PointSpec:
    type_code: str
    name: str | None = None  # None -> system-generated (Cabinet, Box)
    landmark: str = ""
    active: bool = True


CHAMBER = PointSpec(TYPE_CHAMBER, "Chamber-Point_Details_Test")
RMU = PointSpec(TYPE_RMU, "RMU-Point_Details_Test")
POLE = PointSpec(TYPE_POLE, "Pole-Point_Details_Test")
HOUSEHOLD = PointSpec(TYPE_HOUSEHOLD, "Household-Point_Details_Test")
POP = PointSpec(TYPE_POP, "POP-Point_Details_Test", landmark=LANDMARK_RESTAURANT)
BOX = PointSpec(TYPE_BOX)
CABINET = PointSpec(TYPE_CABINET)
INACTIVE_CHAMBER = PointSpec(
    TYPE_CHAMBER, "Chamber-Point_Details_Inactive_Test", active=False
)
SCRIPT_CHAMBER = PointSpec(TYPE_CHAMBER, SCRIPT_TAG_PAYLOAD)
SQL_LANDMARK_CHAMBER = PointSpec(
    TYPE_CHAMBER, "Chamber-Point_Details_SQL_Landmark_Test", landmark=SQL_QUOTE_PAYLOAD
)
LONG_CHAMBER = PointSpec(TYPE_CHAMBER, LONG_NAME_255, landmark=LONG_LANDMARK_255)
