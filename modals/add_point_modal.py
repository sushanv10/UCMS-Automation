"""Page object for the Network Explorer - Add Point modal (Single + Bulk)."""
import re

from playwright.sync_api import Page, expect

from modals.base_modal import ActiveToggleMixin, FormModal
from test_data import add_point_test_data as td


class AddPointModal(ActiveToggleMixin, FormModal):
    """Opened by activating placement mode and clicking the map."""

    OPEN_TIMEOUT = 15000
    CLOSE_TIMEOUT = 10000

    def __init__(self, page: Page):
        super().__init__(page)
        self.modal_heading = page.get_by_role("heading", name=td.MODAL_TITLE)
        self.close_button = page.get_by_label("Close").last
        self.close_x = self.close_button
        self.single_tab = page.get_by_role("button", name="Single")
        self.bulk_tab = page.get_by_role("button", name="Bulk")

        # Single tab
        self.point_name_input = page.get_by_placeholder(td.POINT_NAME_PLACEHOLDER)
        self.type_select = page.get_by_label("Type")
        self.network_input = page.get_by_role("combobox", name="Network")
        self.network_helper = page.get_by_text(td.NETWORK_HELPER).first
        self.network_optional_helper = page.get_by_text(td.NETWORK_OPTIONAL_HELPER).first
        self.row_select = page.get_by_role("combobox", name="Row")
        self.cabinet_helper = page.get_by_text(td.CABINET_HELPER).first
        self.landmark_input = page.get_by_placeholder(td.LANDMARK_PLACEHOLDER)
        self.geo_input = page.get_by_placeholder(td.GEO_PLACEHOLDER)
        self.geo_go_button = page.get_by_role("button", name="Go")
        self.map_container = page.locator(".leaflet-container").last
        self.zoom_in_button = self.map_container.get_by_label("Zoom in")
        self.zoom_out_button = self.map_container.get_by_label("Zoom out")
        self.fullscreen_button = page.get_by_label(
            re.compile(r"(?:Enter|Exit) fullscreen", re.I))
        self.active_checkbox = page.get_by_role("checkbox", name="Active", exact=True)
        self.create_button = page.get_by_role(
            "button", name=re.compile(r"^(Create|Please wait)", re.I))
        self.submit_button = self.create_button
        self.cancel_button = page.get_by_role("button", name=td.CANCEL_BUTTON_LABEL)

        # Validation and toasts
        self.name_required_error = page.get_by_text(td.POINT_NAME_REQUIRED).first
        self.type_required_error = page.get_by_text(td.TYPE_REQUIRED).first
        self.name_too_long_error = page.get_by_text(td.NAME_TOO_LONG).first
        self.validation_alert = page.get_by_role("alert").first
        self.success_toast = page.get_by_text(td.SUCCESS_PATTERN).first
        self.unauthenticated_error_toast = page.get_by_text(
            td.UNAUTHENTICATED_MESSAGE, exact=True)
        self.server_unreachable_error_toast = page.get_by_text(td.NO_NETWORK_CONNECTION)
        self.create_failed_toast = page.get_by_text(td.CREATE_FAILED).first
        self.network_invalid_error = page.get_by_text(td.NETWORK_INVALID).first
        self.permission_error = page.get_by_text(td.PERMISSION_PATTERN).first

        # Bulk tab
        self.bulk_network_helper = page.get_by_text(td.BULK_NETWORK_HELPER).first
        self.csv_textarea = page.get_by_placeholder(re.compile(r"label,type,lat,lng", re.I))
        self.csv_required_hint = page.get_by_text(td.CSV_REQUIRED_COLUMNS).first
        self.upload_csv_button = page.get_by_role("button", name="Upload CSV")
        self.load_example_button = page.get_by_role("button", name="Load example")
        self.rows_ready_text = page.get_by_text(re.compile(r"\d+\s+rows?\s+ready", re.I))
        self.import_button = page.get_by_role("button", name=td.IMPORT_BUTTON_LABEL)
        self.file_input = page.locator('input[type="file"]')

    # Actions
    def open_bulk_tab(self):
        self._click_when_visible(self.bulk_tab)

    def fill_point_name(self, name: str):
        self._fill_when_visible(self.point_name_input, name)

    def select_type(self, type_code: str):
        expect(self.type_select).to_be_visible()
        self.type_select.select_option(type_code)

    def fill_landmark(self, text: str):
        self._fill_when_visible(self.landmark_input, text)

    def go_to_geo(self, lat_lng: str):
        self._fill_when_visible(self.geo_input, lat_lng)
        self._click_when_visible(self.geo_go_button)

    def geo_value(self) -> str:
        return self.geo_input.input_value()

    def selected_network(self) -> str:
        return self.network_input.locator("option:checked").inner_text()

    def clear_network(self):
        self.network_input.select_option(value="")

    def select_network_option(self, text_fragment: str):
        expect(self.network_input).to_be_visible()
        option = self.network_input.locator("option").filter(has_text=text_fragment).first
        expect(option).to_be_attached()
        self.network_input.select_option(value=option.get_attribute("value"))

    def create(self):
        self._click_when_visible(self.create_button)

    def import_points(self):
        self._click_when_visible(self.import_button)

    def fill_csv(self, csv_text: str):
        self._fill_when_visible(self.csv_textarea, csv_text)
        self.page.wait_for_timeout(300)

    def load_example(self):
        self._click_when_visible(self.load_example_button)

    def upload_csv_file(self, path: str):
        self.file_input.set_input_files(path)
        self.page.wait_for_timeout(500)

    def expect_rows_ready(self, count: int):
        expect(self.rows_ready_text).to_contain_text(
            re.compile(rf"\b{count}\s+rows?\s+ready", re.I))

    # Assertions
    def verify_elements_visible_default(self):
        self._expect_all_visible(
            self.modal_heading, self.single_tab, self.bulk_tab, self.point_name_input,
            self.type_select, self.network_input, self.landmark_input, self.geo_input,
            self.map_container, self.active_checkbox, self.cancel_button,
            self.create_button, self.close_button)

    def verify_cabinet_layout(self):
        expect(self.point_name_input).to_have_count(0)
        expect(self.network_input).to_have_count(0)
        self._expect_all_visible(self.row_select, self.type_select)

    def verify_box_layout(self):
        expect(self.point_name_input).to_have_count(0)
        self._expect_all_visible(self.network_input, self.type_select)

    def verify_named_type_layout(self):
        self._expect_all_visible(self.point_name_input, self.network_input)
        expect(self.row_select).to_have_count(0)

    def verify_type_options(self):
        expect(self.type_select.locator("option")).to_have_text(td.TYPE_OPTIONS)

    def verify_bulk_layout(self):
        self._expect_all_visible(
            self.network_input, self.csv_textarea, self.upload_csv_button,
            self.load_example_button, self.rows_ready_text, self.cancel_button,
            self.import_button)
        expect(self.point_name_input).to_be_hidden()