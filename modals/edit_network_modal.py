import re

from playwright.sync_api import Page, expect

from modals.base_modal import ActiveToggleMixin, FormModal
from test_data import edit_network_test_data as td


class EditNetworkModal(ActiveToggleMixin, FormModal):
    """
    Page Object for the Catalog - Edit Network modal.

    Opened from Network Details via the Edit button
    (see NetworkDetailsModal.click_edit).
    """

    # OPEN_TIMEOUT = 15000
    # CLOSE_TIMEOUT = 10000

    def __init__(self, page: Page):
        super().__init__(page)

        # -----------------------------------------------------------
        # Modal chrome
        # -----------------------------------------------------------
        self.modal_heading = page.get_by_role("heading", name=td.MODAL_TITLE)
        self.close_button = page.get_by_title("Close").last
        self.close_x = self.close_button

        # -----------------------------------------------------------
        # Form fields (labels / inputs)
        # -----------------------------------------------------------
        self.network_name_label = page.get_by_text(
            re.compile(r"^\s*Network Name\s*\*?\s*$")
        ).first
        self.network_name_input = page.get_by_label("Network Name")

        self.details_label = page.get_by_text(
            re.compile(r"^\s*Details\s*\*?\s*$")
        ).first
        self.details_input = page.get_by_label("Details")

        self.active_checkbox = page.get_by_role("checkbox", name="Active", exact=True)

        # -----------------------------------------------------------
        # Coverage area (map inside the modal)
        # TODO: confirm accessible names of the expand icon / Clear button
        #       and the wording of the vertex-count caption.
        # -----------------------------------------------------------
        self.coverage_label = page.get_by_text("Coverage area", exact=True)
        self.map_container = page.locator(".leaflet-container").last
        self.zoom_in_button = page.locator("a.leaflet-control-zoom-in").last
        self.zoom_out_button = page.locator("a.leaflet-control-zoom-out").last
        self.polygon_shapes = self.map_container.locator("path.leaflet-interactive")
        self.expand_map_button = page.get_by_role(
            "button",
            name=re.compile(r"^(expand|enlarge|full ?screen|maximi[sz]e)", re.IGNORECASE),
        ).last
        self.clear_button = page.get_by_role("button", name="Clear", exact=True).last
        self.vertex_caption = page.get_by_text(
            re.compile(r"\d+\s+vert(ex|ices)", re.IGNORECASE)
        ).first

        # -----------------------------------------------------------
        # Actions (the submit button text changes to "Please wait..." while
        # loading, so both labels are matched)
        # -----------------------------------------------------------
        self.update_button = page.get_by_role(
            "button", name=re.compile(r"^(Update Network|Please wait)", re.IGNORECASE)
        )
        self.submit_button = self.update_button
        self.cancel_button = page.get_by_role("button", name=td.CANCEL_BUTTON_LABEL)

        # -----------------------------------------------------------
        # Validation errors
        # -----------------------------------------------------------
        self.name_required_error = page.get_by_text(
            re.compile(re.escape(td.NETWORK_NAME_REQUIRED), re.IGNORECASE)
        ).first
        self.duplicate_name_error = page.get_by_text(td.DUPLICATE_ERROR_PATTERN).first
        self.name_too_long_error = page.get_by_text(td.NETWORK_NAME_TOO_LONG).first
        self.details_too_long_error = page.get_by_text(td.DETAILS_TOO_LONG_PATTERN).first

        # -----------------------------------------------------------
        # Notifications
        # -----------------------------------------------------------
        self.success_toast = page.get_by_text(td.SUCCESS_PATTERN).first
        self.unauthenticated_error_toast = page.get_by_text(
            td.UNAUTHENTICATED_MESSAGE, exact=True
        )
        self.server_unreachable_error_toast = page.get_by_text(
            td.SERVER_UNREACHABLE_MESSAGE, exact=True
        )
        self.no_network_connection_error_toast = page.get_by_text(
            td.NO_NETWORK_CONNECTION, exact=True
        )
        self.error_toast = page.get_by_role("alert")
        # "an error showed up" - exact toast or any alert
        self.error_notification = self.server_unreachable_error_toast.or_(
            self.no_network_connection_error_toast
        ).first
        self.permission_error = page.get_by_text(td.NO_PERMISSIONS_MESSAGE, exact=True)
        

    # =================================================================
    # Form actions
    # =================================================================
    def fill_network_name(self, name: str):
        self._fill_when_visible(self.network_name_input, name)

    def clear_network_name(self):
        self.network_name_input.fill("")

    def type_into_network_name(self, text: str):
        """Type at the end of the existing value (does not clear first)."""
        expect(self.network_name_input).to_be_visible()
        self.network_name_input.click()
        self.network_name_input.press("End")
        self.network_name_input.press_sequentially(text)

    def press_enter_on_name(self):
        self.network_name_input.press("Enter")

    def fill_details(self, text: str):
        self._fill_when_visible(self.details_input, text)

    def update(self):
        self._click_when_visible(self.update_button)

    def add_polygon_vertex(self, point: tuple[float, float] = td.NEW_VERTEX_POINT):
        """Click the map to add one vertex (relative position in the map)."""
        self._click_in_box(self._map_box(self.map_container), point[0], point[1])

    def focus_order(self, max_steps: int = 15) -> list[str]:
        """
        Start in Network Name, press Tab repeatedly and return the labels of
        the known controls in the order they received focus.
        """
        return self._tab_focus_order(
            {
                "name": self.network_name_input,
                "details": self.details_input,
                "active": self.active_checkbox,
                "zoom_in": self.zoom_in_button,
                "zoom_out": self.zoom_out_button,
                "cancel": self.cancel_button,
                "update": self.update_button,
            },
            max_steps,
        )

    # =================================================================
    # Assertions
    # =================================================================
    def verify_network_name_value(self, expected: str):
        expect(self.network_name_input).to_have_value(expected)

    def verify_details_value(self, expected: str):
        expect(self.details_input).to_have_value(expected)

    def verify_vertex_count(self, count: int):
        expect(
            self.page.get_by_text(
                re.compile(rf"\b{count}\s+vert(ex|ices)", re.IGNORECASE)
            ).first
        ).to_be_visible()

    def verify_update_enabled(self):
        self.verify_submit_enabled()

    def verify_update_disabled(self):
        self.verify_submit_disabled()

    def verify_elements_visible(self):
        """Every element listed in TC_003."""
        self._expect_all_visible(
            self.modal_heading,
            self.close_button,
            self.network_name_label,
            self.network_name_input,
            self.details_label,
            self.details_input,
            self.coverage_label,
            self.map_container,
            self.zoom_in_button,
            self.zoom_out_button,
            self.expand_map_button,
            self.clear_button,
            self.vertex_caption,
            self.active_checkbox,
            self.cancel_button,
            self.update_button,
        )
