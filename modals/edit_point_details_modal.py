"""Page object for the Network Explorer - Edit Point Details modal."""
from __future__ import annotations

import re

from playwright.sync_api import Locator, Page, expect

from modals.base_modal import ActiveToggleMixin, FormModal
from test_data import add_point_test_data as add_point_td
from test_data import edit_point_details_test_data as td
from test_data.common_test_data import CANCEL_BUTTON_LABEL


class EditPointModal(ActiveToggleMixin, FormModal):
    """Opened with the pencil icon of Point Details (it stays open, dimmed, behind)."""

    OPEN_TIMEOUT = 15000
    CLOSE_TIMEOUT = 10000

    def __init__(self, page: Page):
        super().__init__(page)
        self.modal_heading = page.get_by_role(
            "heading", name=re.compile(r"^Edit Point Details")
        ).first
        c = self.modal_container = self.modal_heading.locator(
            "xpath=ancestor::*[@role='dialog' or contains(@class,'modal')][1]"
        )
        self.close_x = c.get_by_label("Close").or_(c.get_by_title("Close")).first

        self.id_input = c.get_by_label("ID", exact=True)
        self.name_input = c.get_by_label(re.compile(rf"^({td.NAME_LABEL}|{td.BOX_LABEL})"))
        self.network_select = c.get_by_label("Network", exact=True)
        self.type_select = c.get_by_label("Type", exact=True)
        self.landmark_input = c.get_by_label("Landmark", exact=True)
        self.geo_input = c.get_by_placeholder(add_point_td.GEO_PLACEHOLDER).first
        self.geo_go_button = c.get_by_role("button", name="Go", exact=True)
        self.map_container = c.locator(".leaflet-container").first
        self.zoom_in_button = self.map_container.get_by_label("Zoom in")
        self.zoom_out_button = self.map_container.get_by_label("Zoom out")
        self.fullscreen_button = c.get_by_label(re.compile(r"(?:Enter|Exit) fullscreen", re.I))
        self.draggable_marker = self.map_container.locator(".leaflet-marker-draggable")
        self.reference_markers = self.map_container.locator(
            ".leaflet-marker-icon:not(.leaflet-marker-draggable), "
            ".leaflet-overlay-pane path, .leaflet-overlay-pane canvas"
        )
        self.attribution = self.map_container.locator(".leaflet-control-attribution")
        self.active_checkbox = c.get_by_role("checkbox", name="Active", exact=True)
        self.cancel_button = c.get_by_role("button", name=CANCEL_BUTTON_LABEL, exact=True)
        self.save_button = c.get_by_role("button", name=re.compile(r"^(Save|Please wait)", re.I))
        self.submit_button = self.save_button

        self.name_required_error = c.get_by_text(td.NAME_REQUIRED)
        self.required_errors = c.get_by_text(re.compile(r"is required", re.I))
        self.name_too_long_error = c.get_by_text(td.NAME_TOO_LONG).first
        self.alert = page.get_by_role("alert").first
        self.saved_toast = page.get_by_role("status").filter(has_text=td.SAVED_TOAST).first
        self.no_network_error = page.get_by_text(td.NO_NETWORK_CONNECTION).first
        self.permission_error = page.get_by_text(td.PERMISSION_ERROR).first
        self.unauthenticated_message = page.get_by_text(td.UNAUTHENTICATED_MESSAGE, exact=True)

        # Controls reached with Tab (the first one is the Point Name field)
        self.tab_stops = {
            "name": self.name_input, "landmark": self.landmark_input,
            "geo": self.geo_input, "go": self.geo_go_button,
            "zoom in": self.zoom_in_button, "zoom out": self.zoom_out_button,
            "fullscreen": self.fullscreen_button, "active": self.active_checkbox,
            "cancel": self.cancel_button, "save": self.save_button,
        }

    # =================================================================
    # Locators and values
    # =================================================================
    def label(self, text: str) -> Locator:
        return self.modal_container.get_by_text(re.compile(rf"^{re.escape(text)}\s*\*?$")).first

    def helper(self, text: str) -> Locator:
        """Helper line under a field, found by its words (any dash / punctuation between them)."""
        words = re.findall(r"[A-Za-z0-9]+", text)
        return self.modal_container.get_by_text(
            re.compile(r"\W+".join(map(re.escape, words)), re.I)
        ).first

    def network_text(self) -> str:
        return self.network_select.locator("option:checked").inner_text().strip()

    def type_text(self) -> str:
        return self.type_select.locator("option:checked").inner_text().strip()

    def geo_value(self) -> str:
        return self.geo_input.input_value()

    def geo_tuple(self) -> tuple[float, float]:
        lat, lng = (float(v) for v in self.geo_value().split(","))
        return lat, lng

    def values(self) -> dict:
        """Every field of the form as shown now."""
        return {
            "id": self.id_input.input_value(), "name": self.name_input.input_value(),
            "network": self.network_text(), "type": self.type_text(),
            "landmark": self.landmark_input.input_value(), "geo": self.geo_value(),
            "active": self.active_checkbox.is_checked(),
        }

    def marker_offset(self) -> tuple[float, float]:
        """Centre of the draggable marker relative to the centre of the map, in px."""
        box, marker = self.map_container.bounding_box(), self.draggable_marker.last.bounding_box()
        return (marker["x"] + marker["width"] / 2 - box["x"] - box["width"] / 2,
                marker["y"] + marker["height"] / 2 - box["y"] - box["height"] / 2)

    def marker_on_map(self) -> tuple[float, float]:
        """Marker position relative to a map tile (unchanged by layout shifts)."""
        tile = self.map_container.locator("img.leaflet-tile-loaded").first.bounding_box()
        marker = self.draggable_marker.last.bounding_box()
        return marker["x"] - tile["x"], marker["y"] - tile["y"]


    def network_id_of(self, network_name: str) -> str:
        """ID (option value) of the network `network_name` in the Network list."""
        option = self.network_select.locator("option").filter(has_text=network_name).first
        return option.get_attribute("value")

    def zoom_level(self) -> int:
        """Zoom of the modal map, read from the address of a loaded tile."""
        src = self.map_container.locator("img.leaflet-tile-loaded").first.get_attribute("src")
        return int(re.search(r"/(\d+)/\d+/\d+", src).group(1))

    def label_text(self, label: str) -> str:
        return self.label(label).inner_text()

    # =================================================================
    # Actions
    # =================================================================
    def set_name(self, text: str):
        self._fill_when_visible(self.name_input, text)

    def set_landmark(self, text: str):
        self._fill_when_visible(self.landmark_input, text)

    def go_to_geo(self, lat_lng: str):
        self._fill_when_visible(self.geo_input, lat_lng)
        self._click_when_visible(self.geo_go_button)
        self.page.wait_for_timeout(500)

    def save(self):
        self._click_when_visible(self.save_button)

    def type_into_disabled(self, locator: Locator, text: str):
        """Click a disabled field and type: nothing may change."""
        locator.click(force=True)
        self.page.keyboard.type(text)
        self.page.keyboard.press("Backspace")
        self.page.keyboard.press("Control+V")

    # =================================================================
    # Assertions
    # =================================================================
    def verify_open_for(self, point_id_pattern: str = td.POINT_ID_PATTERN):
        self.verify_modal_open()
        expect(self.id_input).to_have_value(re.compile(rf"^{point_id_pattern}$"))

    def verify_saved(self):
        """Success confirmation is shown and the form closes."""
        expect(self.saved_toast).to_be_visible(timeout=15000)
        self.verify_modal_closed()

    def verify_title(self, name: str):
        expect(self.modal_heading).to_have_text(f"{td.TITLE_PREFIX}{name}")

    def verify_form(
        self,
        *,
        name: str,
        type_label: str,
        network_id: str,
        network_name: str | None = None,
        landmark: str = "",
        name_label: str = td.NAME_LABEL,
        name_helper: str | None = None,
        active: bool = True,
    ):
        """Title, fields, helper text, marker, Active and buttons of a saved point."""
        self.verify_title(name)

        expect(self.label(name_label)).to_be_visible()
        expect(self.id_input).to_be_disabled()
        expect(self.id_input).to_have_value(
            re.compile(rf"^{td.POINT_ID_PATTERN}$")
        )
        expect(self.name_input).to_have_value(name)

        if name_helper:
            expect(self.name_input).to_be_disabled()
            expect(self.helper(name_helper)).to_be_visible()
        else:
            expect(self.name_input).to_be_enabled()

        # Verify the selected network
        expected_network_name = network_name or td.NETWORK_NAME

        expect(self.network_select.locator("option:checked")).to_have_text(
            f"{network_id}{td.NETWORK_SEPARATOR}{expected_network_name}"
        )

        expect(self.type_select.locator("option:checked")).to_have_text(type_label)
        expect(self.landmark_input).to_have_value(landmark)
        expect(self.geo_input).to_have_value(
            re.compile(r"-?\d+\.\d+,\s*-?\d+\.\d+")
        )
        expect(self.draggable_marker).to_be_visible()
        expect(self.active_checkbox).to_be_checked(checked=active)
        expect(self.cancel_button).to_be_visible()
        expect(self.save_button).to_be_visible()

    def verify_default_layout(self):
        """Elements of the form in reading order (TC_003)."""
        labels = [self.label(text) for text in td.FORM_LABELS]
        boxes = [label.bounding_box() for label in labels]
        for (name_a, a), (name_b, b) in zip(zip(td.FORM_LABELS, boxes), list(zip(td.FORM_LABELS, boxes))[1:]):
            same_row = abs(a["y"] - b["y"]) < 6
            assert (same_row and b["x"] > a["x"]) or b["y"] > a["y"], (
                f"Label '{name_b}' is not after '{name_a}'"
            )
        for locator in (self.geo_input, self.geo_go_button, self.map_container, self.zoom_in_button,
                        self.zoom_out_button, self.fullscreen_button, self.draggable_marker,
                        self.helper(td.MAP_HELPER), self.helper(td.MAP_HELPER_PRECISE),
                        self.active_checkbox, self.cancel_button, self.save_button):
            expect(locator).to_be_visible()
        for text in td.ATTRIBUTION:
            expect(self.attribution).to_contain_text(text)

    def verify_geo_matches(self, expected: tuple[float, float]):
        lat, lng = self.geo_tuple()
        assert abs(lat - expected[0]) < td.GEO_TOLERANCE and abs(lng - expected[1]) < td.GEO_TOLERANCE, (
            f"Geo Location {(lat, lng)} differs from {expected}"
        )

    def verify_marker_centred(self, tolerance: float = 0.2):
        box = self.map_container.bounding_box()
        dx, dy = self.marker_offset()
        assert abs(dx) < box["width"] * tolerance and abs(dy) < box["height"] * tolerance, (
            f"Marker is not in the middle of the map (offset {dx:.0f}, {dy:.0f})"
        )