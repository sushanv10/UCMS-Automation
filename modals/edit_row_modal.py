"""Page object for the Catalog - Edit Row modal."""
import re

from playwright.sync_api import Page, expect

from modals.base_modal import ActiveToggleMixin, FormModal
from test_data import edit_row_test_data as td


class EditRowModal(ActiveToggleMixin, FormModal):
    """Opened from Row Details via the Edit button."""

    # OPEN_TIMEOUT = 15000
    # CLOSE_TIMEOUT = 10000

    def __init__(self, page: Page):
        super().__init__(page)

        self.modal_heading = page.get_by_role("heading", name=td.MODAL_TITLE)
        self.close_button = page.get_by_title("Close").last
        self.close_x = self.close_button

        self.network_label = page.get_by_text("Network", exact=True)
        self.network_input = page.get_by_role("textbox", name="Network")

        self.row_name_label = page.get_by_text(re.compile(r"^\s*Row Name\s*\*?\s*$")).first
        self.row_name_input = page.get_by_role("textbox", name="Row Name")

        self.details_label = page.get_by_text(re.compile(r"^\s*Details\s*\*?\s*$")).first
        self.details_input = page.get_by_role("textbox", name="Details")

        self.remarks_label = page.get_by_text("Remarks").first
        self.remarks_input = page.get_by_role("textbox", name="Remarks")

        self.active_checkbox = page.get_by_role("checkbox", name="Active", exact=True)

        self.coverage_label = page.get_by_text(td.COVERAGE_AREA_LABEL, exact=True)
        self.map_container = page.locator(".leaflet-container").last
        self.zoom_in_button = page.get_by_label("Zoom in")
        self.zoom_out_button = page.get_by_label("Zoom out")
        self.fullscreen_button = page.get_by_label("Enter fullscreen")
        self.clear_button = page.get_by_role("button", name="Clear", exact=True).last
        self.map_caption = page.get_by_text(td.MAP_CAPTION_TEXT)
        self.polygon_shapes = self.map_container.locator("path.leaflet-interactive")
        self.vertex_caption = page.get_by_text(
            re.compile(r"\d+\s+vert(ex|ices)", re.IGNORECASE)
        ).first

        self.update_button = page.get_by_role(
            "button", name=re.compile(r"^(Update Row|Please wait)", re.IGNORECASE)
        )
        self.submit_button = self.update_button
        self.cancel_button = page.get_by_role("button", name=td.CANCEL_BUTTON_LABEL)

        self.name_required_error = page.get_by_text(
            re.compile(re.escape(td.ROW_NAME_REQUIRED), re.IGNORECASE)
        ).first
        self.duplicate_name_error = page.get_by_text(td.DUPLICATE_PATTERN).first
        self.name_too_long_error = page.get_by_text(td.ROW_NAME_TOO_LONG).first
        self.validation_alert = page.get_by_role("alert").first
        self.success_toast = page.get_by_text(td.SUCCESS_PATTERN).first
        self.unauthenticated_error_toast = page.get_by_text(
            td.UNAUTHENTICATED_MESSAGE, exact=True
        )
        self.server_unreachable_error_toast = page.get_by_text(td.NO_NETWORK_CONNECTION)
        self.permission_error = page.get_by_text(td.PERMISSION_ERROR).first

    def fill_row_name(self, name: str):
        self._fill_when_visible(self.row_name_input, name)

    def clear_row_name(self):
        expect(self.row_name_input).to_be_visible()
        self.row_name_input.fill("")

    def fill_details(self, text: str):
        self._fill_when_visible(self.details_input, text)

    def clear_details(self):
        self.details_input.fill("")

    def fill_remarks(self, text: str):
        self._fill_when_visible(self.remarks_input, text)

    def clear_remarks(self):
        self.remarks_input.fill("")

    def update(self):
        self._click_when_visible(self.update_button)

    def click_map(self, point: tuple[float, float]):
        self._click_in_box(self._map_box(self.map_container), point[0], point[1])

    def draw_polygon(self, points: list[tuple[float, float]]):
        self._draw_polygon(self.map_container, points)

    def drag_vertex(self, start: tuple[float, float], end: tuple[float, float]):
        box = self._map_box(self.map_container)
        sx = box["x"] + box["width"] * start[0]
        sy = box["y"] + box["height"] * start[1]
        ex = box["x"] + box["width"] * end[0]
        ey = box["y"] + box["height"] * end[1]
        self.page.mouse.move(sx, sy)
        self.page.mouse.down()
        self.page.mouse.move(ex, ey, steps=8)
        self.page.mouse.up()

    def right_click_map(self, point: tuple[float, float]):
        box = self._map_box(self.map_container)
        self.page.mouse.click(
            box["x"] + box["width"] * point[0],
            box["y"] + box["height"] * point[1],
            button="right",
        )

    def right_click_vertex(self, index: int = 3):
        """Right-click a rendered SVG path used as a polygon vertex handle."""
        handle = self.page.locator("g").locator("path").nth(index)
        expect(handle).to_be_visible()
        handle.click(button="right")

    def verify_row_name_value(self, expected: str):
        expect(self.row_name_input).to_have_value(expected)

    def verify_details_value(self, expected: str):
        expect(self.details_input).to_have_value(expected)

    def verify_remarks_value(self, expected: str):
        expect(self.remarks_input).to_have_value(expected)

    def verify_polygon_visible(self):
        expect(self.polygon_shapes.first).to_be_visible(timeout=8000)

    def verify_no_polygon(self):
        expect(self.map_caption).to_be_visible()

    def verify_elements_visible(self):
        self._expect_all_visible(
            self.modal_heading,
            self.close_button,
            self.network_label,
            self.row_name_label,
            self.row_name_input,
            self.details_label,
            self.details_input,
            self.remarks_label,
            self.remarks_input,
            self.active_checkbox,
            self.coverage_label,
            self.map_container,
            self.zoom_in_button,
            self.zoom_out_button,
            self.cancel_button,
            self.update_button,
        )
