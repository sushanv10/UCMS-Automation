"""Page object and locators for the Network Explorer Point Details dialog."""
from __future__ import annotations

import re

from playwright.sync_api import Locator, Page, expect

from modals.base_modal import DetailsModal
from test_data import add_point_test_data as add_point_td
from test_data import point_details_test_data as td

_TO_RGB_JS = """
const toRgb = c => {
    const cv = document.createElement('canvas');
    cv.width = cv.height = 1;
    const g = cv.getContext('2d', { willReadFrequently: true });
    g.fillStyle = c;
    g.fillRect(0, 0, 1, 1);
    const d = g.getImageData(0, 0, 1, 1).data;
    return d[3] > 0 ? [d[0], d[1], d[2]] : null;
};
"""

# Background colour of the first coloured element at / below `el` (status pill).
_BADGE_RGB_JS = """
(el) => {
    //TO_RGB
    const parse = toRgb;
    for (const node of [el, ...el.querySelectorAll('*')]) {
        const rgb = parse(getComputedStyle(node).backgroundColor);
        if (rgb) return rgb;
    }
    return null;
}
""".replace("//TO_RGB", _TO_RGB_JS)

# Colour of the small accent bar that sits left of a section title: a narrow
# element before the title, or a coloured left border on the title / its row.
_ACCENT_RGB_JS = """
(el) => {
    //TO_RGB
    const parse = toRgb;
    let node = el;
    for (let level = 0; level < 3 && node; level++, node = node.parentElement) {
        const candidates = [node, node.previousElementSibling, ...node.children];
        for (const c of candidates.filter(Boolean)) {
            const cs = getComputedStyle(c);
            const box = c.getBoundingClientRect();
            if (box.width > 0 && box.width <= 8 && box.height >= 8) {
                const bg = parse(cs.backgroundColor);
                if (bg) return bg;
            }
            if (parseFloat(cs.borderLeftWidth) >= 2 && cs.borderLeftStyle !== 'none') {
                const border = parse(cs.borderLeftColor);
                if (border) return border;
            }
        }
    }
    return null;
}
""".replace("//TO_RGB", _TO_RGB_JS)

# Font family of the deepest element at / below `el` whose text holds the ID.
_ID_FONT_JS = """
(el, id) => {
    let target = el;
    for (;;) {
        const next = [...target.children].find(c => c.textContent.includes(id));
        if (!next) break;
        target = next;
    }
    return getComputedStyle(target).fontFamily;
}
"""


def hue_of(rgb: list[float] | None) -> str:
    """Name the dominant hue of an RGB triple: green, blue, purple, orange, ..."""
    if not rgb:
        return "none"
    r, g, b = rgb
    if max(rgb) - min(rgb) < 25:
        return "gray"
    if g >= r and g >= b:
        return "green"
    if b >= r and b >= g:
        return "purple" if r > g else "blue"
    return "orange" if g > b + 30 else "red"


class PointDetailsModal(DetailsModal):
    """Point Details dialog locators and checks used by the point details tests."""

    OPEN_TIMEOUT = 15000
    CLOSE_TIMEOUT = 10000

    FOOTER_NOTE = (
        "Use the link icon in the header to open Core/Port Mapping "
        "for fiber cores and device ports."
    )

    def __init__(self, page: Page):
        super().__init__(page)

        # Dialog and header. `.last` is the newest dialog when a second Point
        # Details opens from a cabinet's chamber grid.
        self.all_headings = page.get_by_role("heading", name=add_point_td.POINT_DETAILS_TITLE)
        self.modal_heading = self.all_headings.last
        self.modal_container = self.modal_heading.locator(
            "xpath=ancestor::*[@role='dialog' or contains(@class,'modal')][1]"
        )
        self.header_close_button = self.modal_container.get_by_label(
            "Close"
        ).or_(self.modal_container.get_by_title("Close")).last
        self.close_x = self.header_close_button
        self.close_button = self.header_close_button
        self.help_button = self.modal_container.get_by_title(
            re.compile(r"help", re.I)
        ).or_(
            self.modal_container.get_by_role("button", name=re.compile(r"help", re.I))
        ).first
        self.core_port_mapping_button = self.modal_container.get_by_title(
            "Core/Port Mapping"
        )
        # page-wide: the newest Point Details (a chamber opens over its cabinet) owns the last pencil
        self.edit_button = page.get_by_title("Edit point").last
        self.delete_button = self.modal_container.get_by_title("Delete point")
        self.header_action_buttons = (
            self.help_button,
            self.core_port_mapping_button,
            self.edit_button,
            self.delete_button,
            self.header_close_button,
        )
        self.modal_inputs = self.modal_container.locator(
            'input, textarea, select, [contenteditable="true"]'
        )

        # The highlighted summary bar immediately below the modal title
        self.point_summary_bar = self.modal_container.get_by_title(
            "View point details"
        ).or_(
            self.modal_container.get_by_text(
                re.compile(rf"^(?!{re.escape(td.HEADER_PREFIX.strip())}).+\({td.POINT_ID_PATTERN}\)\s*$")
            )
        ).first

        # Metadata fields appear in this order in the dialog.
        self.type_label = self._field_label("Type")
        self.type_value = self._field_value(self.type_label)
        self.landmark_label = self._field_label("Landmark")
        self.landmark_value = self._field_value(self.landmark_label)
        self.linked_rows_label = self._field_label("Linked row(s)")
        self.linked_rows_value = self._field_value(self.linked_rows_label)
        self.associated_network_label = self._field_label("Associated network")
        self.associated_network_value = self._field_value(self.associated_network_label)
        self.status_label = self._field_label("Status")
        self.status_value = self._field_value(self.status_label)
        self.add_to_row_button = self.modal_container.get_by_title(td.ADD_TO_ROW_TOOLTIP)
        self.view_row_points_button = self.modal_container.get_by_title("View row points", exact=True)
        self.reorder_point_button = self.modal_container.get_by_title("Reorder point in row", exact=True)
        self.detach_from_rows_button = self.modal_container.get_by_title("Detach from row(s)", exact=True)

        # Point location thumbnail
        self.location_map = self.modal_container.locator(".leaflet-container")
        self.location_marker = self.location_map.locator(".leaflet-marker-icon")

        # Common detail sections
        self.connected_points_section = self._section_heading("Connected points")
        self.no_connected_points_message = self.modal_container.get_by_text(
            td.NO_CONNECTED_POINTS, exact=True
        )
        self.pipes_section = self._section_heading("Pipes")
        self.fiber_cables_section = self._section_heading("Fiber cables")
        self.network_devices_section = self._section_heading(
            "Network Devices & Equipment"
        )
        self.pipes_scope = self._section_scope(self.pipes_section, td.PIPES_COLUMNS[0])
        self.fiber_cables_scope = self._section_scope(
            self.fiber_cables_section, td.PIPES_COLUMNS[0]
        )
        self.network_devices_scope = self._section_scope(
            self.network_devices_section, td.NONE_TEXT
        )
        self.add_pipe_button = self.modal_container.get_by_title("Add Pipe")
        self.add_fiber_button = self.modal_container.get_by_title("Add Fiber")
        self.add_network_device_button = self.modal_container.get_by_title(
            "Add Network Device or Equipment"
        )
        self.footer_note = self.modal_container.get_by_text(self.FOOTER_NOTE, exact=True)

        # Controls reached with Tab, in DOM order
        self.tab_stops = {
            "help": self.help_button,
            "link": self.core_port_mapping_button,
            "edit": self.edit_button,
            "delete": self.delete_button,
            "close": self.header_close_button,
            "add to row": self.add_to_row_button,
            "add pipe": self.add_pipe_button,
            "add fiber": self.add_fiber_button,
            "add device": self.add_network_device_button,
        }

        # Cabinet chamber section (rendered only for cabinet points)
        self.chambers_section = self.modal_container.get_by_text(
            re.compile(r"^Chambers$", re.I)
        ).first
        self.chamber_capacity = self.modal_container.get_by_role(
            "progressbar", name="Chamber capacity"
        )
        self.assign_existing_chamber_button = self.modal_container.get_by_role(
            "button", name="Assign existing chamber", exact=True
        )
        self.add_chamber_button = self.modal_container.get_by_role(
            "button", name="Add chamber", exact=True
        )
        self.chamber_alert = self.modal_container.get_by_role("alert")
        self.linked_chamber_legend = self.modal_container.get_by_text(
            "Linked chamber", exact=True
        )
        self.empty_slot_legend = self.modal_container.get_by_text("Empty slot", exact=True)

        # Dialogs opened from Point Details
        self.edit_point_dialog = page.get_by_role("dialog").filter(
            has=page.get_by_role("heading", name=re.compile(r"Edit Point", re.I))
        )
        self.edit_point_name_input = self.edit_point_dialog.get_by_label(
            re.compile(r"Point Name", re.I)
        )
        self.edit_point_type_select = self.edit_point_dialog.get_by_label("Type", exact=True)
        self.edit_point_network_select = self.edit_point_dialog.get_by_label(
            "Network", exact=True
        )
        self.edit_point_landmark_input = self.edit_point_dialog.get_by_label(
            "Landmark", exact=True
        )
        self.edit_point_active_checkbox = self.edit_point_dialog.get_by_role(
            "checkbox", name="Active", exact=True
        )
        self.edit_point_save_button = self.edit_point_dialog.get_by_role(
            "button", name=re.compile(r"Save|Update", re.I)
        )
        self.manage_row_dialog = page.get_by_role("dialog").filter(
            has=page.get_by_role("heading", name=re.compile(r"Manage row placement", re.I))
        )
        self.core_port_mapping_dialog = page.get_by_role("dialog").filter(
            has=page.get_by_role("heading", name="Core/Port Mapping")
        )
        self.help_tooltip = page.get_by_role("tooltip")
        self.unauthenticated_message = page.get_by_text(
            td.UNAUTHENTICATED_MESSAGE, exact=True
        )

        # Cabinet stack popup opened from a map marker
        self.cabinet_stack_popup = page.locator(".leaflet-popup").filter(
            has_text=re.compile(r"\d+ points at this spot", re.I)
        )
        self.cabinet_stack_close_button = self.cabinet_stack_popup.locator(
            ".leaflet-popup-close-button"
        )

    # =================================================================
    # Locator builders
    # =================================================================
    def _field_label(self, text: str) -> Locator:
        return self.modal_container.get_by_text(text, exact=True).first

    @staticmethod
    def _field_value(label: Locator) -> Locator:
        """Value is the next sibling of its label in the metadata grid."""
        return label.locator("xpath=following-sibling::*[1]")

    def _section_heading(self, text: str) -> Locator:
        return self.modal_container.get_by_text(text, exact=True).first

    @staticmethod
    def _section_scope(title: Locator, inner_text: str) -> Locator:
        """Nearest ancestor of a section title that also holds `inner_text`."""
        return title.locator(
            f"xpath=ancestor::*[.//*[normalize-space(.)='{inner_text}']][1]"
        )

    def point_title(self, label: str, point_id: str | None = None) -> Locator:
        """Header title: 'Point Details — {label} ({point_id})'."""
        title = f"{td.HEADER_PREFIX}{label}"
        if point_id:
            title += f" ({point_id})"
        return self.all_headings.filter(has_text=title).last

    def point_summary(self, label: str, point_id: str | None = None) -> Locator:
        """Summary bar: the point label followed by its ID in brackets."""
        pid = re.escape(point_id) if point_id else td.POINT_ID_PATTERN
        return self.point_summary_bar.filter(
            has_text=re.compile(rf"^{re.escape(label)}\s*\(\s*{pid}\s*\)$")
        )

    def point_id_from_header(self) -> str:
        """Read the point ID at the end of the modal title (waits until the title is loaded)."""
        expect(self.modal_heading).to_have_text(
            re.compile(rf".+\(({td.POINT_ID_PATTERN})\)\s*$"), timeout=self.OPEN_TIMEOUT
        )
        return re.search(
            rf"\(({td.POINT_ID_PATTERN})\)\s*$", self.modal_heading.inner_text()
        ).group(1)

    def point_name_from_header(self) -> str:
        """Read the point name between 'Point Details — ' and the ID (waits for the title)."""
        pattern = rf"{re.escape(td.HEADER_PREFIX)}(.+) \({td.POINT_ID_PATTERN}\)"
        expect(self.modal_heading).to_have_text(re.compile(rf"^{pattern}$"), timeout=self.OPEN_TIMEOUT)
        return re.fullmatch(pattern, self.modal_heading.inner_text().strip()).group(1)

    def field_text(self, value_locator: Locator) -> str:
        return value_locator.inner_text().strip()

    def linked_row(self, row_name: str) -> Locator:
        return self.linked_rows_value.get_by_text(row_name, exact=True)

    def chamber_badge(self, cabinet_name: str) -> Locator:
        return self.modal_container.get_by_text(
            re.compile(rf"^{re.escape(cabinet_name)}\s*[·•]\s*\d+\s*/\s*\d+$")
        )

    def chamber_names(self, cabinet_name: str) -> Locator:
        """One element per chamber of the cabinet, e.g. 'CAB01_CH_100'."""
        return self.modal_container.get_by_text(
            re.compile(rf"^{re.escape(cabinet_name)}_CH_\d+$")
        )

    def chamber_name(self, chamber_name: str) -> Locator:
        return self.modal_container.get_by_text(chamber_name, exact=True)

    def chamber_range(self, start_name: str, end_name: str) -> Locator:
        return self.modal_container.get_by_text(
            re.compile(rf"^{re.escape(start_name)}\s+to\s+{re.escape(end_name)}$")
        )

    def chamber_usage_text(self, used: int, available: int, limit: int) -> Locator:
        """Usage counters displayed below the cabinet's capacity bar."""
        return self.modal_container.get_by_text(
            re.compile(rf"{used}\s+used.*{available}\s+free.*Limit\s+{limit}", re.I)
        )

    def cabinet_chamber_limit_message(self, cabinet_name: str) -> Locator:
        return self.modal_container.get_by_text(
            re.compile(
                rf"{re.escape(cabinet_name)} already has {td.CHAMBERS_PER_CABINET} "
                rf"chambers, which is the current limit of {td.CHAMBERS_PER_CABINET}\."
            )
        )

    # =================================================================
    # Values read from the page
    # =================================================================
    def id_font_family(self, point_id: str) -> str:
        return self.point_summary_bar.first.evaluate(_ID_FONT_JS, point_id)

    def status_badge_hue(self) -> str:
        return hue_of(self.status_value.evaluate(_BADGE_RGB_JS))

    def accent_hue(self, section_title: Locator) -> str:
        return hue_of(section_title.evaluate(_ACCENT_RGB_JS))

    def set_viewport(self, size: dict):
        self.page.set_viewport_size(size)
        self.page.wait_for_timeout(700)  # let the dialog re-layout

    # =================================================================
    # Assertions
    # =================================================================
    def verify_details_visible(self):
        """Common fields, sections, footer and header controls are shown."""
        expect(self.modal_heading).to_be_visible()
        for locator in (
            self.point_summary_bar,
            self.type_label,
            self.landmark_label,
            self.linked_rows_label,
            self.associated_network_label,
            self.status_label,
            self.location_map,
            self.connected_points_section,
            self.pipes_section,
            self.fiber_cables_section,
            self.network_devices_section,
            self.footer_note,
            self.header_close_button,
        ):
            expect(locator).to_be_visible()

    def verify_point_title(self, label: str, point_id: str):
        expect(self.point_title(label, point_id)).to_be_visible()
        expect(self.point_summary(label, point_id)).to_be_visible()

    def verify_header_actions_visible(self):
        for locator in self.header_action_buttons:
            expect(locator).to_be_visible()

    def verify_header_icon_order(self):
        """help, link, edit, delete, close run left to right at the header's right end."""
        xs = [loc.bounding_box()["x"] for loc in self.header_action_buttons]
        assert xs == sorted(xs) and len(set(xs)) == len(xs), (
            f"Header icons are not ordered help, link, edit, delete, close: {xs}"
        )
        modal = self.modal_container.bounding_box()
        assert xs[0] > modal["x"] + modal["width"] / 2, "Header icons are not at the right end"

    def verify_header_title_position(self):
        """The bold title sits at the top-left of the dialog."""
        weight = self.modal_heading.evaluate("el => getComputedStyle(el).fontWeight")
        assert weight == "bold" or int(weight) >= 600, f"Heading is not bold ({weight})"
        modal = self.modal_container.bounding_box()
        heading = self.modal_heading.bounding_box()
        assert heading["x"] < modal["x"] + modal["width"] / 2
        assert heading["y"] < modal["y"] + modal["height"] * 0.25

    def verify_point_id_format(self) -> str:
        """Header ID is P + 6 digits and equals the ID of the summary bar."""
        point_id = self.point_id_from_header()
        expect(self.point_summary_bar).to_contain_text(point_id)
        return point_id

    def verify_location_map_visible(self):
        expect(self.location_map).to_be_visible()
        expect(self.location_marker.first).to_be_visible()

    def verify_modal_has_no_editable_fields(self):
        expect(self.modal_inputs).to_have_count(0)

    def verify_field_order(self):
        """Field labels run top to bottom in the order of the test case."""
        labels = (
            self.type_label,
            self.landmark_label,
            self.linked_rows_label,
            self.associated_network_label,
            self.status_label,
        )
        self._assert_top_to_bottom(labels, "Point metadata labels")

    def verify_section_order(self):
        """Sections and footer run top to bottom in the order of the test case."""
        sections = (
            self.connected_points_section,
            self.pipes_section,
            self.fiber_cables_section,
            self.network_devices_section,
            self.footer_note,
        )
        self._assert_top_to_bottom(sections, "Point detail sections")

    @staticmethod
    def _assert_top_to_bottom(locators, what: str):
        ys = [loc.bounding_box()["y"] for loc in locators]
        assert ys == sorted(ys) and len(set(ys)) == len(ys), f"{what} are out of order: {ys}"

    def verify_empty_columns(self, scope: Locator):
        """A Pipes / Fiber cables section: three column titles, each showing 'None'."""
        for title in td.PIPES_COLUMNS:
            expect(scope.get_by_text(title, exact=True)).to_be_visible()
        expect(scope.get_by_text(td.NONE_TEXT, exact=True)).to_have_count(len(td.PIPES_COLUMNS))

    def verify_empty_connections(self):
        """Connected points, Pipes, Fiber cables and Devices all show their empty state."""
        expect(self.no_connected_points_message).to_be_visible()
        self.verify_empty_columns(self.pipes_scope)
        self.verify_empty_columns(self.fiber_cables_scope)
        expect(self.network_devices_scope.get_by_text(td.NONE_TEXT, exact=True)).to_have_count(1)

    def verify_plus_at_right_end(self, button: Locator, section_title: Locator):
        """A clickable '+' icon on the right half of the section's title row."""
        expect(button).to_be_visible()
        expect(button).to_be_enabled()
        modal = self.modal_container.bounding_box()
        icon, title = button.bounding_box(), section_title.bounding_box()
        assert icon["x"] > modal["x"] + modal["width"] / 2, "'+' icon is not at the right end"
        assert abs((icon["y"] + icon["height"] / 2) - (title["y"] + title["height"] / 2)) < 20, (
            "'+' icon is not on the section title row"
        )

    def verify_label_distinct_from_value(
        self, label: Locator, value: Locator, name: str, *, strict: bool = True
    ):
        """
        The label is smaller or lighter than its value (the app renders both at the same size).
        Placeholder dashes and the Status pill (`strict=False`) only have to
        differ from their label in size, colour or weight.
        """
        a, b = self.text_style(label), self.text_style(value)
        smaller = a["fontSize"] < b["fontSize"]
        lighter = a["luminance"] > b["luminance"]
        bolder = float(b["fontWeight"]) > float(a["fontWeight"])
        if strict:
            assert smaller or lighter, f"{name}: label is neither smaller nor lighter than its value"
        else:
            assert smaller or lighter or bolder, f"{name}: label looks the same as its value"

    def verify_modal_closed(self):
        expect(self.all_headings).to_have_count(0, timeout=self.CLOSE_TIMEOUT)

    # =================================================================
    # Actions
    # =================================================================
    def close_with_escape(self):
        self.page.keyboard.press("Escape")

    def close_with_enter(self):
        self.header_close_button.focus()
        self.page.keyboard.press("Enter")

    def open_edit_form(self):
        self.click_edit()
        expect(self.edit_point_dialog).to_be_visible()

    def edit_and_save(self, *, landmark: str, active: bool):
        """In the Edit Point form set Landmark and Active, save and wait for it to close."""
        self.open_edit_form()
        self.edit_point_landmark_input.fill(landmark)
        self.edit_point_active_checkbox.set_checked(active)
        self.edit_point_save_button.click()
        expect(self.edit_point_dialog).to_be_hidden(timeout=self.CLOSE_TIMEOUT)

    def tab_through(self, presses: int) -> list[str]:
        """Press Tab `presses` times; return the known controls in focus order."""
        order: list[str] = []
        for _ in range(presses):
            self.page.keyboard.press("Tab")
            for label, locator in self.tab_stops.items():
                if self.is_focused(locator) and (not order or order[-1] != label):
                    order.append(label)
                    assert self.focus_ring_visible(), f"No visible focus indicator on '{label}'"
                    break
        return order