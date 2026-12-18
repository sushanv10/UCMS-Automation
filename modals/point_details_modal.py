"""Page Object for the Network Explorer - Point Details modal."""
from __future__ import annotations

import re

from playwright.sync_api import Locator, Page, expect

from modals.base_modal import DetailsModal
from test_data import point_details_test_data as td


_HEADER_RE = re.compile(r"^Point Details\s*[—–-]\s*(.+)\s+\((P\d{4,})\)$")


class PointDetailsModal(DetailsModal):
    """
    Page Object for the Point Details modal (read-only view + action icons).

    Targets the top-most (`.last`) Point Details modal when a chamber's
    Point Details is opened on top of its parent cabinet's Point Details.
    """

    OPEN_TIMEOUT = 15000
    CLOSE_TIMEOUT = 10000

    def __init__(self, page: Page):
        super().__init__(page)

        self.all_headings = page.get_by_role(
            "heading", name=re.compile(r"^Point Details\s*[—–-]")
        )
        self.modal_heading = self.all_headings.last
        c = self.modal_container = self.modal_heading.locator(
            "xpath=ancestor::*[@role='dialog' or contains(@class,'modal')][1]"
        )

        # Header action icons (left to right: Help, Link, Edit, Delete, Close)
        self.help_button = c.get_by_title("Help").first
        self.link_button = c.get_by_title("Core/Port Mapping").first
        self.edit_icon = c.get_by_title("Edit point").first
        self.edit_button = self.edit_icon
        self.delete_button = c.get_by_title("Delete point").first
        self.close_icon = c.get_by_title("Close").first
        self.close_x = self.close_icon
        self.close_button = self.close_x

        # Sub-header bar
        self.subheader_bar = c.locator("button[title='View point details']").first
        self.subheader_name = self.subheader_bar.locator("span").nth(0)
        self.subheader_id = self.subheader_bar.locator("span").nth(1)

        # Core fields
        self.type_label = self.field_label("Type")
        self.landmark_label = self.field_label("Landmark")
        self.linked_rows_label = self.field_label("Linked row(s)")
        self.associated_network_label = self.field_label("Associated network")
        self.status_label = self.field_label("Status")

        self.type_value = self.field_value("Type")
        self.landmark_value = self.field_value("Landmark")
        self.linked_rows_value = self.field_value("Linked row(s)")
        self.associated_network_value = self.field_value("Associated network")
        self.status_value = self.field_value("Status")
        self.status_pill = self.status_value.locator("span").first
        self.add_to_row_button = c.get_by_title(td.ADD_TO_ROW_TOOLTIP).first

        # Map thumbnail
        self.map_container = c.locator(".leaflet-container").first
        self.map_marker = self.map_container.locator(".leaflet-marker-icon").first

        # Cabinet CHAMBERS section
        self.chambers_section = c.get_by_text(
            re.compile(rf"^{re.escape(td.CHAMBERS_TITLE)}$", re.IGNORECASE)
        ).first

        self.assign_existing_chamber_button = c.get_by_role(
            "button", name=td.ASSIGN_EXISTING_CHAMBER_BUTTON, exact=True
        )
        self.add_chamber_button = c.get_by_role(
            "button", name=td.ADD_CHAMBER_BUTTON, exact=True
        )

        # Infrastructure sections
        self.connected_points_title = self.section_title("Connected points")
        self.connected_points_empty = c.get_by_text(
            td.NO_CONNECTED_POINTS, exact=True
        )
        self.pipes_title = self.section_title("Pipes")
        self.add_pipe_button = c.get_by_title(td.ADD_PIPE_TITLE).first
        self.fiber_cables_title = self.section_title("Fiber cables")
        self.add_fiber_button = c.get_by_title(td.ADD_FIBER_TITLE).first
        self.devices_title = self.section_title("Network Devices & Equipment")
        self.add_device_button = c.get_by_title(td.ADD_DEVICE_TITLE).first

        self.footer_note = c.get_by_text(td.FOOTER_NOTE, exact=True)

        # Secondary screens opened from Point Details
        self.manage_row_heading = page.get_by_role(
            "heading", name=td.MANAGE_ROW_TITLE
        )
        self.core_port_heading = page.get_by_role(
            "heading",
            name=td.CORE_PORT_MAPPING_TITLE,
            exact=False,
        )
        self.help_heading = page.get_by_role(
            "heading", name=td.HELP_GUIDE_TITLE
        )
        self.edit_heading = page.get_by_role(
            "heading", name=td.EDIT_POINT_TITLE
        )

    # =================================================================
    # Locators
    # =================================================================
    def field_label(self, label: str) -> Locator:
        return (
            self.modal_container.locator("span")
            .filter(has_text=re.compile(rf"^{re.escape(label)}$"))
            .first
        )

    def field_value(self, label: str) -> Locator:
        return self.field_label(label).locator("xpath=following-sibling::span[1]")

    def section_title(self, title: str) -> Locator:
        return (
            self.modal_container.locator("p")
            .filter(has_text=re.compile(rf"^{re.escape(title)}$"))
            .first
        )

    def section_container(self, title: str) -> Locator:
        return self.section_title(title).locator("xpath=ancestor::div[2]")

    def section_accent_bar(self, title: str) -> Locator:
        return self.section_title(title).locator("span").first

    def linked_row(self, row_name: str) -> Locator:
        return self.linked_rows_value.get_by_text(row_name, exact=True)

    def linked_row_action_icons(self) -> Locator:
        return self.linked_rows_value.locator("button")

    def point_title(self, name: str) -> Locator:
        return self.page.get_by_role(
            "heading",
            name=re.compile(
                rf"^Point Details\s*[—–-]\s*{re.escape(name)}\s+\(P\d+\)$"
            ),
        )

    def chamber_badge(self, cabinet: str) -> Locator:
        return self.modal_container.get_by_text(
            re.compile(rf"^{re.escape(cabinet)}\s*·\s*\d+\s*/\s*\d+$")
        )

    def chamber_usage_text(self, used: int, free: int, limit: int) -> Locator:
        return self.modal_container.get_by_text(
            re.compile(rf"{used}\s+used\s*·\s*{free}\s+free\s*·\s*Limit\s+{limit}")
        )

    def chamber_range(self, first_chamber: str, last_chamber: str) -> Locator:
        return self.modal_container.get_by_text(
            f"{first_chamber} to {last_chamber}", exact=True
        )

    def chamber_limit_alert(self, cabinet: str) -> Locator:
        return self.modal_container.get_by_text(
            td.chamber_limit_message(cabinet), exact=True
        )

    def chamber_name(self, name: str) -> Locator:
        return self.modal_container.get_by_role("button", name=name, exact=True)

    def chamber_names(self, cabinet: str) -> Locator:
        return self.modal_container.locator("button").filter(
            has_text=re.compile(rf"^{re.escape(cabinet)}_CH_\d+$")
        )

    def chamber_legend_item(self, text: str) -> Locator:
        return self.modal_container.get_by_text(text, exact=True)

    def chamber_progress_bar(self) -> Locator:
        return self.modal_container.locator(
            'div.h-full.rounded-full'
            '[class~="bg-[var(--color-primary)]"]'
            '[class~="transition-[width]"]'
            '[class~="duration-200"]'
        ).first

    # =================================================================
    # Header parsing
    # =================================================================
    def header_text(self) -> str:
        return self.modal_heading.inner_text().strip()

    def _parse_header(self) -> tuple[str, str]:
        text = self.header_text()
        match = _HEADER_RE.match(text)
        assert match, f"Unexpected Point Details header: {text!r}"
        return match.group(1).strip(), match.group(2)

    def point_name_from_header(self) -> str:
        return self._parse_header()[0]

    def point_id_from_header(self) -> str:
        return self._parse_header()[1]

    # =================================================================
    # Actions
    # =================================================================
    def click_help(self):
        self._click_when_visible(self.help_button)

    def click_link(self):
        self._click_when_visible(self.link_button)

    def click_add_to_row(self):
        self._click_when_visible(self.add_to_row_button)

    def press_escape(self):
        self.page.keyboard.press("Escape")

    def click_backdrop(self):
        """Click the dimmed backdrop 5 px from the top-left corner."""
        self.page.mouse.click(5, 5)

    def try_typing_into(self, locator: Locator, text: str):
        """Click a read-only field and send typing/editing keys."""
        locator.first.click()
        self.page.keyboard.type(text)
        self.page.keyboard.press("Backspace")
        self.page.keyboard.press("Control+V")

    # =================================================================
    # Assertions
    # =================================================================
    def verify_point_title(self, name: str, point_id: str | None = None):
        self.verify_modal_open()
        if point_id is not None:
            expect(self.modal_heading).to_have_text(
                f"{td.MODAL_TITLE_PREFIX}{name} ({point_id})"
            )
        else:
            expect(self.modal_heading).to_have_text(
                re.compile(
                    rf"^{re.escape(td.MODAL_TITLE_PREFIX)}{re.escape(name)}\s+\({td.POINT_ID_PATTERN}\)$"
                )
            )

    def verify_point_id_format(self) -> str:
        point_id = self.point_id_from_header()
        assert re.fullmatch(td.POINT_ID_PATTERN, point_id), (
            f"Point ID {point_id!r} does not match {td.POINT_ID_PATTERN}"
        )
        expect(self.subheader_id).to_have_text(f"({point_id})")
        return point_id

    def verify_header_icons_order(self):
        icons = [self.modal_container.get_by_title(t).first for t in td.HEADER_ICON_TITLES]
        self._expect_all_visible(*icons)
        boxes = [icon.bounding_box() for icon in icons]
        assert all(boxes), "Missing bounding box for a header icon"
        for a, b in zip(boxes, boxes[1:]):
            assert a["x"] < b["x"], f"Header icons are not ordered left-to-right: {boxes}"
        modal_box = self.modal_container.first.bounding_box()
        assert modal_box and boxes[0]["x"] > modal_box["x"] + modal_box["width"] / 2, (
            "Header icons are not at the right end of the header"
        )

    def verify_location_map_visible(self):
        expect(self.map_container).to_be_visible()
        expect(self.map_marker).to_be_visible()

    def verify_empty_connections(self):
        expect(self.connected_points_title).to_be_visible()
        expect(self.connected_points_empty).to_be_visible()
        for title in ("Pipes", "Fiber cables"):
            sec = self.section_container(title)
            expect(sec).to_be_visible()
            for col in td.COLUMNS_ORDER:
                col_badge = sec.get_by_text(col, exact=True)
                expect(col_badge).to_be_visible()
                none_el = col_badge.locator("xpath=ancestor::div[1]//p[normalize-space()='None']")
                expect(none_el).to_be_visible()
        dev_sec = self.section_container("Network Devices & Equipment")
        expect(dev_sec).to_be_visible()
        expect(dev_sec.get_by_text(td.NONE_TEXT, exact=True)).to_be_visible()

    def verify_standard_point_details(
        self,
        *,
        name: str,
        type_label: str,
        network_name: str = td.NETWORK_NAME,
        landmark: str = td.EM_DASH,
        linked_row_name: str | None = None,
        expect_add_to_row: bool = False,
        status: str = td.STATUS_ACTIVE,
    ) -> str:
        self.verify_point_title(name)
        point_id = self.verify_point_id_format()
        expect(self.subheader_name).to_have_text(name)
        expect(self.type_value).to_have_text(type_label)
        expect(self.landmark_value).to_have_text(landmark)
        if linked_row_name:
            expect(self.linked_row(linked_row_name)).to_be_visible()
            expect(self.linked_rows_value).not_to_contain_text(td.EM_DASH)
        else:
            expect(self.linked_rows_value).to_contain_text(td.EM_DASH)
            if expect_add_to_row:
                expect(self.add_to_row_button).to_be_visible()
            else:
                expect(self.add_to_row_button).to_have_count(0)
        expect(self.associated_network_value).to_have_text(network_name)
        expect(self.status_value).to_have_text(status)
        self.verify_location_map_visible()
        self.verify_empty_connections()
        expect(self.add_pipe_button).to_be_visible()
        expect(self.add_fiber_button).to_be_visible()
        expect(self.add_device_button).to_be_visible()
        expect(self.footer_note).to_be_visible()
        return point_id
