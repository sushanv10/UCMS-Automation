import re

from playwright.sync_api import Page, Locator, expect

from modals.base_modal import DetailsModal
from test_data import network_details_test_data as td


# Reads the loaded tile zoom levels from the modal's Leaflet map.
_ZOOM_REACHED_JS = r"""
(target) => {
    const zooms = [...document.querySelectorAll(
        '.leaflet-container img.leaflet-tile-loaded'
    )]
        .map(img => (img.src.match(/\/(\d+)\/\d+\/\d+/) || [])[1])
        .filter(Boolean)
        .map(Number);

    return zooms.length > 0 && Math.max(...zooms) === target;
}
"""

_CURRENT_ZOOM_JS = r"""
() => {
    const zooms = [...document.querySelectorAll(
        '.leaflet-container img.leaflet-tile-loaded'
    )]
        .map(img => (img.src.match(/\/(\d+)\/\d+\/\d+/) || [])[1])
        .filter(Boolean)
        .map(Number);

    return zooms.length > 0 ? Math.max(...zooms) : null;
}
"""


class NetworkDetailsModal(DetailsModal):
    """
    Page object for the Network Details modal ONLY.

    Locating / expanding regions and networks in the Coverage tree and
    opening this modal from it belong to the Coverage panel
    (see flows.coverage_flow.CoveragePanel).

    The region / network IDs shown in the modal are read from the tree by
    the caller and either passed to `verify_network_details` or stored in
    `opened_region_id` / `opened_network_id`.
    """

    def __init__(self, page: Page):
        super().__init__(page)

        self.opened_region_id: str | None = None
        self.opened_network_id: str | None = None

        # -----------------------------------------------------------
        # Modal chrome
        # -----------------------------------------------------------
        self.modal_heading = self.heading_locator(page)

        self.close_icon = page.get_by_title("Close")
        self.close_x = self.close_icon
        self.close_button = page.get_by_text("Close", exact=True)

        self.edit_button = page.get_by_role(
            "button",
            name="Edit",
            exact=True
        )

        # -----------------------------------------------------------
        # Field labels
        # -----------------------------------------------------------
        self.id_label = page.get_by_text("ID", exact=True)
        self.label_label = page.get_by_text("Label", exact=True)
        self.region_label = page.get_by_text("Region", exact=True)
        self.status_label = page.get_by_text("Status", exact=True)

        # -----------------------------------------------------------
        # Coverage area (Leaflet map inside the modal)
        # -----------------------------------------------------------
        self.map = page.locator(".leaflet-container")

        self.zoom_in_button = self.map.locator(
            ".leaflet-control-zoom-in"
        )

        self.zoom_out_button = self.map.locator(
            ".leaflet-control-zoom-out"
        )

        self.polygon_shapes = self.map.locator(
            "path.leaflet-interactive"
        )

        self.polygon_info = page.get_by_text(
            re.compile(td.POLYGON_INFO_PATTERN)
        )

        self.no_polygon_message = page.get_by_text(
            td.NO_POLYGON_MESSAGE,
            exact=True
        )

        # -----------------------------------------------------------
        # Edit hand-off
        # -----------------------------------------------------------
        self.edit_modal_heading = page.get_by_role(
            "heading",
            name=re.compile(re.escape(td.EDIT_MODAL_TITLE))
        )

        self.edit_network_name_input = page.locator(
            "#edit-network-label"
        )

    @staticmethod
    def heading_locator(page: Page) -> Locator:
        """The 'Network Details' heading (also used by the Coverage panel to wait for the modal)."""
        return page.get_by_role("heading", name=td.MODAL_TITLE)

    # =================================================================
    # Field value locators
    # =================================================================

    def path_text(
        self,
        region_id: str,
        region_name: str,
        network_id: str,
        network_name: str,
    ) -> Locator:
        """
        Format:
        Path: {RegionID} - {Region} / {NetworkID} - {Network}
        """
        return self._page.get_by_text(
            f"Path: {region_id} - {region_name} / "
            f"{network_id} - {network_name}",
            exact=True
        )

    def id_value(self, network_id: str) -> Locator:
        return self._text(network_id)

    def label_value(self, network_name: str) -> Locator:
        return self._text(network_name)

    def region_value(self, region_id: str) -> Locator:
        return self._text(region_id)

    def status_badge(self, status: str) -> Locator:
        return self._text(status)

    # =================================================================
    # Modal actions
    # =================================================================

    def try_typing_into(
        self,
        locator: Locator,
        text: str
    ):
        """
        Click a field and try to type into it (read-only checks).
        """

        locator.click()
        self._page.keyboard.type(text)

    # =================================================================
    # Map actions
    # =================================================================

    def zoom_in(self, times: int = 1):
        for _ in range(times):
            self.zoom_in_button.click()

    def zoom_out(self, times: int = 1):
        for _ in range(times):
            self.zoom_out_button.click()

    def click_map_center(self):
        box = self._map_box(
            self.map, "Could not determine the Leaflet map bounding box."
        )
        self._click_in_box(box, 0.5, 0.5)

    def current_zoom(self) -> int:
        expect(
            self.map.locator(
                "img.leaflet-tile-loaded"
            ).first
        ).to_be_visible()

        zoom = self._page.evaluate(_CURRENT_ZOOM_JS)

        assert zoom is not None, (
            "Could not determine the current Leaflet zoom level."
        )

        return int(zoom)

    # =================================================================
    # Assertions
    # =================================================================

    def verify_network_details(
        self,
        region_name: str,
        network_name: str,
        status: str = td.STATUS_ACTIVE,
        *,
        region_id: str | None = None,
        network_id: str | None = None,
    ):
        """
        Verify every field of the Network Details modal.

        region_id / network_id default to `opened_region_id` /
        `opened_network_id` (set by the caller after opening the modal).
        """

        region_id = region_id or self.opened_region_id
        network_id = network_id or self.opened_network_id

        assert region_id and network_id, (
            "Region / network ID unknown: pass region_id and network_id "
            "(or set opened_region_id / opened_network_id)."
        )

        expect(
            self.path_text(
                region_id,
                region_name,
                network_id,
                network_name
            )
        ).to_be_visible()

        expect(self.id_label).to_be_visible()
        expect(self.id_value(network_id)).to_be_visible()

        expect(self.label_label).to_be_visible()
        expect(self.label_value(network_name)).to_be_visible()

        expect(self.region_label).to_be_visible()
        expect(self.region_value(region_id)).to_be_visible()

        expect(self.status_label).to_be_visible()
        expect(self.status_badge(status)).to_be_visible()

        expect(self.edit_button).to_be_visible()
        expect(self.close_button).to_be_visible()

    def verify_no_editable_focus(self):
        expect(
            self._page.locator(
                'input:focus, textarea:focus, '
                '[contenteditable="true"]:focus'
            )
        ).to_have_count(0)

    def verify_edit_modal_open(self):
        expect(
            self.edit_modal_heading
        ).to_be_visible()

    def verify_zoom_level(self, expected_zoom: int):
        self._page.wait_for_function(
            _ZOOM_REACHED_JS,
            arg=expected_zoom
        )

    # =================================================================
    # Long text overflow verification
    # =================================================================

    def verify_long_path_fits(
        self,
        path_locator: Locator,
        label_locator: Locator,
    ):
        """
        Verify that long Path and Label text do not overflow the modal.
        """

        for locator, field_name in (
            (path_locator, "Path"),
            (label_locator, "Label"),
        ):
            expect(locator).to_be_visible()

            dimensions = locator.evaluate(
                """el => ({
                    scrollWidth: el.scrollWidth,
                    clientWidth: el.clientWidth,
                    scrollHeight: el.scrollHeight,
                    clientHeight: el.clientHeight
                })"""
            )

            assert (
                dimensions["scrollWidth"]
                <= dimensions["clientWidth"] + 1
            ), (
                f"{field_name} text overflows horizontally: "
                f"scrollWidth={dimensions['scrollWidth']}, "
                f"clientWidth={dimensions['clientWidth']}"
            )

            assert (
                dimensions["scrollHeight"]
                <= dimensions["clientHeight"] + 1
            ), (
                f"{field_name} text overflows vertically: "
                f"scrollHeight={dimensions['scrollHeight']}, "
                f"clientHeight={dimensions['clientHeight']}"
            )

        # Verify modal controls remain visible and enabled.
        for control in (
            self.close_icon,
            self.edit_button,
            self.close_button
        ):
            expect(control).to_be_visible()
            expect(control).to_be_enabled()
            expect(control).to_be_in_viewport()