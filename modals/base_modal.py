"""
Shared base classes for every modal Page Object.

The Catalog modals (Add/Edit Region|Network|Row and the three read-only
"Details" modals) all repeat the same plumbing: verify open/closed, the X
icon, Cancel, the Active checkbox, drawing a polygon on the Leaflet map,
probing the Tab order ... That behaviour lives here, ONCE.

What stays in each concrete modal: its own locators (selectors) and the
behaviour that is genuinely specific to that dialog.

Contract for subclasses
-----------------------
BaseModal     -> must set ``self.modal_heading`` and ``self.close_x``
                 (the X icon in the modal header).
FormModal     -> additionally ``self.cancel_button`` and ``self.submit_button``
                 (Edit modals alias their Save/Update button to it).
ActiveToggleMixin -> ``self.active_checkbox`` (Network and Row forms only).
DetailsModal  -> additionally ``self.close_button`` (footer "Close") and
                 ``self.edit_button``.

Subclasses tune the per-modal timeouts through the OPEN_TIMEOUT /
CLOSE_TIMEOUT class attributes (``None`` = the global expect() timeout).
"""
from __future__ import annotations

from playwright.sync_api import Locator, Page, expect


class BaseModal:
    """Behaviour shared by every modal Page Object."""

    # Timeout (ms) used by verify_modal_open / verify_modal_closed.
    # None -> Playwright's default expect() timeout (Config.DEFAULT_TIMEOUT).
    OPEN_TIMEOUT: int | None = None
    CLOSE_TIMEOUT: int | None = None

    def __init__(self, page: Page):
        self.page = page
        self._page = page

    # =================================================================
    # Open / close
    # =================================================================
    @staticmethod
    def _timeout(timeout: int | None) -> dict:
        """Only pass ``timeout=`` to expect() when one was configured."""
        return {} if timeout is None else {"timeout": timeout}

    def verify_modal_open(self):
        expect(self.modal_heading).to_be_visible(**self._timeout(self.OPEN_TIMEOUT))

    def verify_modal_closed(self):
        expect(self.modal_heading).to_be_hidden(**self._timeout(self.CLOSE_TIMEOUT))

    def close_via_x(self):
        self._click_when_visible(self.close_x)

    # =================================================================
    # Generic building blocks (visible -> act)
    # =================================================================
    @staticmethod
    def _click_when_visible(locator: Locator):
        expect(locator).to_be_visible()
        locator.click()

    @staticmethod
    def _fill_when_visible(locator: Locator, text: str):
        expect(locator).to_be_visible()
        locator.fill(text)

    @staticmethod
    def _set_checked(locator: Locator, checked: bool):
        expect(locator).to_be_visible()
        if checked:
            locator.check()
        else:
            locator.uncheck()

    @staticmethod
    def _expect_all_visible(*locators: Locator):
        for locator in locators:
            expect(locator).to_be_visible()

    def _text(self, value: str) -> Locator:
        """Element whose text is exactly `value`."""
        return self._page.get_by_text(value, exact=True)

    @staticmethod
    def _expect_focus_with_fallback(locator: Locator, message: str):
        """
        Prefer Playwright's focused assertion; fall back to an activeElement
        check where autofocus is delayed slightly.
        """
        try:
            expect(locator).to_be_focused(timeout=3000)
        except AssertionError:
            is_active = locator.evaluate("el => el === document.activeElement")
            assert is_active, message

    # =================================================================
    # Leaflet map helpers
    # =================================================================
    @staticmethod
    def _map_box(map_container: Locator, message: str = "Coverage map is not visible") -> dict:
        box = map_container.bounding_box()
        assert box, message
        return box

    def _click_in_box(self, box: dict, fx: float, fy: float):
        """Click at (fx, fy) - fractions 0..1 of the map width / height."""
        self.page.mouse.click(
            box["x"] + box["width"] * fx,
            box["y"] + box["height"] * fy,
        )

    def _draw_polygon(
        self,
        map_container: Locator,
        points: list[tuple[float, float]],
        *,
        settle_before: int = 300,
        step_wait: int = 250,
        settle_after: int = 400,
    ):
        """
        Click the given relative positions on a Leaflet map to draw a polygon.

        settle_before / settle_after (ms) let the map finish rendering before
        the first and after the last vertex (0 = skip); step_wait is the pause
        between vertices.
        """
        expect(map_container).to_be_visible()
        if settle_before:
            self.page.wait_for_timeout(settle_before)

        box = self._map_box(map_container)
        for rel_x, rel_y in points:
            self._click_in_box(box, rel_x, rel_y)
            self.page.wait_for_timeout(step_wait)
        if settle_after:
            # Allow Leaflet to finish the polygon after the last vertex.
            self.page.wait_for_timeout(settle_after)

    # =================================================================
    # Keyboard helpers
    # =================================================================
    def _tab_focus_order(self, known: dict[str, Locator], max_steps: int = 15) -> list[str]:
        """
        Focus the FIRST control in `known`, press Tab repeatedly and return the
        labels of the known controls in the order they received focus.
        """
        first_label, first_locator = next(iter(known.items()))
        first_locator.focus()
        order = [first_label]
        for _ in range(max_steps):
            self.page.keyboard.press("Tab")
            for label, locator in known.items():
                if locator.count() and locator.first.evaluate(
                    "el => el === document.activeElement"
                ):
                    order.append(label)
                    break
        return order


class FormModal(BaseModal):
    """Add / Edit modals: a form with Cancel, Submit and (usually) Active."""

    def cancel(self):
        self._click_when_visible(self.cancel_button)

    def click_outside_to_dismiss(self):
        """Click the dimmed backdrop outside the modal to dismiss it."""
        # Click near top-left of the page, away from the centered modal.
        self.page.mouse.click(10, 10)

    def verify_submit_disabled(self):
        expect(self.submit_button).to_be_disabled()

    def verify_submit_enabled(self):
        expect(self.submit_button).to_be_enabled()


class ActiveToggleMixin:
    """``set_active`` for forms that have an 'Active' checkbox."""

    def set_active(self, checked: bool = True):
        self._set_checked(self.active_checkbox, checked)


class DetailsModal(BaseModal):
    """Read-only Details modals: X icon, footer Close and an Edit hand-off."""

    def close_via_button(self):
        self._click_when_visible(self.close_button)

    def click_edit(self):
        self._click_when_visible(self.edit_button)
