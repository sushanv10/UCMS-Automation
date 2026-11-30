"""
Catalog - Edit Network automation tests.

Test numbering follows the Edit Network test case sheet
(TC_NETWORK_EXPLORER_CATALOG_EDIT_NETWORK_001 ... _089):

    UI                       001 - 024
    Functional               025 - 049
    Validation               050 - 061
    Security                 062 - 065
    Error handling           066 - 074
    Hierarchy verification   075 - 084
    Details verification     085 - 089

Cases with Status FAIL in the sheet are marked `known_bug(...)` (xfail,
strict): the suite stays green while the bug exists, and a fix shows up as an
XPASS failure so the marker can be removed.
"""
import re
from dataclasses import dataclass, field

import pytest
from playwright.sync_api import Page, expect

from config.config import Config
from flows.auth_flow import login, login_and_open_coverage, open_coverage
from flows.coverage_flow import (
    CoveragePanel,
    create_network,
    ensure_network,
    ensure_region,
    expect_absent_after_reload,
    expect_visible_or_reload,
    reload_coverage,
)
from modals.add_network_modal import AddNetworkModal
from modals.edit_network_modal import EditNetworkModal
from modals.network_details_modal import NetworkDetailsModal
from pages.nav_bar import NavBar
from pages.network_explorer_page import NetworkExplorerPage
from test_data import edit_network_test_data as td
from utils.helpers import padded_name, unique
from utils.session import expect_session_rejected, expire_session_cookies

pytestmark = pytest.mark.edit_network  # all tests in this file are for Edit Network

def known_bug(reason: str, strict: bool = True):
    """xfail marker for cases whose Status is FAIL in the test case sheet."""
    return pytest.mark.xfail(reason=reason, strict=strict)


# ---------------------------------------------------------------------------
# Setup helpers
# ---------------------------------------------------------------------------
@dataclass
class NetSpec:
    """A network to create during setup."""
    prefix: str
    details: str = ""
    active: bool = True
    region: str = td.REGION_NAME


@dataclass
class Ctx:
    """Everything a test needs after setup."""
    page: Page
    explorer: NetworkExplorerPage
    tree: CoveragePanel
    modal: NetworkDetailsModal
    edit: EditNetworkModal
    region: str
    name: str                      # name of the primary network
    region_id: str = ""
    network_id: str = ""
    others: list[str] = field(default_factory=list)   # names of extra networks


def _open_coverage_modals(page: Page, credentials: tuple[str, str]):
    """Log in, open Coverage and return the page objects this suite works with."""
    explorer = login_and_open_coverage(page, credentials)
    return explorer, CoveragePanel(page), NetworkDetailsModal(page), EditNetworkModal(page)


def _reload_coverage(ctx: Ctx):
    """Reload, reopen Coverage and expand the original region."""
    reload_coverage(ctx)


def _create_network(
    page: Page,
    tree: CoveragePanel,
    explorer: NetworkExplorerPage,
    spec: NetSpec,
    name: str,
    refresh: bool,
):
    """Create a network (4-vertex polygon) via the region's '+' control."""
    create_network(
        page,
        tree,
        explorer,
        spec.region,
        name,
        details=spec.details,
        active=spec.active,
        polygon_points=td.POLYGON_POINTS,
        reload=refresh,  # the tree only shows new networks after a reload
        expand_region=True,
    )


def _prepare(
    page: Page,
    credentials: tuple[str, str],
    prefix: str,
    details: str = "",
    active: bool = True,
    open_edit: bool = True,
    others: tuple[NetSpec, ...] = (),
) -> Ctx:
    """
    Login -> ensure region -> create the network (+ optional extra networks)
    -> open Network Details -> (optionally) click Edit.

    When `prefix` is exactly td.DEFAULT_EDIT_NAME ("Edit_Network_Test") the
    network is created ONLY if it does not already exist (shared fixed
    network for the non-mutating UI cases). Every other prefix is wrapped
    with unique() so functional cases stay isolated across runs.
    """
    explorer, tree, modal, edit = _open_coverage_modals(page, credentials)

    primary = NetSpec(prefix, details, active)
    specs = [primary, *others]

    reuse_fixed = prefix == td.DEFAULT_EDIT_NAME
    names: list[str] = []
    for index, spec in enumerate(specs):
        if index == 0 and reuse_fixed:
            name = td.DEFAULT_EDIT_NAME
            ensure_region(page, tree, spec.region)
            ensure_network(
                page,
                tree,
                explorer,
                spec.region,
                name,
                details=spec.details,
                active=spec.active,
                polygon_points=td.POLYGON_POINTS,
                expand_region=True,
            )
        else:
            name = unique(spec.prefix)
            ensure_region(page, tree, spec.region)
            _create_network(
                page,
                tree,
                explorer,
                spec,
                name,
                refresh=index == len(specs) - 1,
            )
        names.append(name)

    # When only the fixed network was ensured (no unique creates), still expand.
    tree.expand_region(primary.region)

    network_id = tree.open_for_network(primary.region, names[0])
    ctx = Ctx(
        page=page,
        explorer=explorer,
        tree=tree,
        modal=modal,
        edit=edit,
        region=primary.region,
        name=names[0],
        region_id=tree.opened_region_id,
        network_id=network_id,
        others=names[1:],
    )

    if open_edit:
        modal.click_edit()
        edit.verify_modal_open()
    return ctx


# ---------------------------------------------------------------------------
# Action / assertion helpers
# ---------------------------------------------------------------------------
def _close_details(ctx: Ctx):
    """Close Network Details if it is still open behind the edit modal."""
    if ctx.modal.modal_heading.is_visible():
        ctx.modal.close_via_button()
        ctx.modal.verify_modal_closed()


def _open_details(ctx: Ctx, name: str):
    """
    Open Network Details for `name`. The Coverage tree is not always refreshed
    after an edit, so if the row is missing, reload once (re-expanding the
    region) and retry.
    """
    _close_details(ctx)
    try:
        return ctx.tree.open_for_network(ctx.region, name)
    except Exception as first_error:
        _reload_coverage(ctx)
        try:
            return ctx.tree.open_for_network(ctx.region, name)
        except Exception as retry_error:
            raise AssertionError(
                f"Could not open Network Details for {name!r} under "
                f"{ctx.region!r} after refreshing Coverage. "
                f"First error: {first_error}; retry error: {retry_error}"
            ) from retry_error


def _reopen_edit(ctx: Ctx, name: str):
    _open_details(ctx, name)
    ctx.modal.click_edit()
    ctx.edit.verify_modal_open()


def _edit_and_save(
    ctx: Ctx,
    name: str | None = None,
    details: str | None = None,
    active: bool | None = None,
):
    """Change the given fields, click Update Network and wait for the modal to close."""
    if name is not None:
        ctx.edit.fill_network_name(name)
    if details is not None:
        ctx.edit.fill_details(details)
    if active is not None:
        ctx.edit.set_active(active)
    ctx.edit.update()
    ctx.edit.verify_modal_closed()


def _expect_in_tree(ctx: Ctx, name: str):
    """
    Verify that a network is visible in Coverage. Wait briefly for the current
    tree to update; if the row is still missing, reload, re-expand the region
    and retry.
    """
    expect_visible_or_reload(
        lambda: ctx.tree.network_rows(ctx.region_id, name).first,
        lambda: _reload_coverage(ctx),
    )


def _expect_not_in_tree(ctx: Ctx, name: str):
    """Reload before asserting absence so the check uses server-backed tree data."""
    expect_absent_after_reload(
        lambda: ctx.tree.network_rows(ctx.region_id, name),
        lambda: _reload_coverage(ctx),
    )


def _expect_one_in_tree(ctx: Ctx, name: str):
    """Row exists exactly once (reload-aware)."""
    _expect_in_tree(ctx, name)
    expect(ctx.tree.network_rows(ctx.region_id, name)).to_have_count(1)


def _assert_edit_values(
    ctx: Ctx,
    name: str,
    details: str = "",
    active: bool | None = True,
    vertices: int | None = None,
):
    """Reopen Edit Network for `name`, verify the saved values, then cancel."""
    _reopen_edit(ctx, name)
    edit = ctx.edit
    edit.verify_network_name_value(name)
    edit.verify_details_value(details)
    if active is not None:
        expect(edit.active_checkbox).to_be_checked(checked=active)
    if vertices:
        edit.verify_vertex_count(vertices)
    edit.cancel()
    edit.verify_modal_closed()


def _assert_details_modal(ctx: Ctx, name: str, status: str = td.STATUS_ACTIVE):
    _open_details(ctx, name)
    ctx.modal.verify_network_details(
        ctx.region, name, status,
        region_id=ctx.tree.opened_region_id,
        network_id=ctx.tree.opened_network_id,
    )


def _assert_over_limit_rejected(ctx: Ctx, value: str):
    """A name longer than 255 chars is blocked in the field or rejected on submit."""
    edit = ctx.edit
    edit.fill_network_name(value)
    if len(edit.network_name_input.input_value()) <= td.MAX_NAME_LENGTH:
        return  # field blocks typing beyond the limit
    edit.update()
    edit.verify_modal_open()
    expect(edit.name_too_long_error).to_be_visible()
    edit.cancel()
    edit.verify_modal_closed()
    _expect_in_tree(ctx, ctx.name)


def _try_save(ctx: Ctx, new_name: str) -> bool:
    """Fill the name and submit. Returns True if the modal closed (saved)."""
    ctx.edit.fill_network_name(new_name)
    ctx.edit.update()
    try:
        ctx.edit.verify_modal_closed()
        return True
    except AssertionError:
        return False


def _track_update_requests(page: Page) -> list[str]:
    """Record every non-GET request that hits the update-network API route."""
    requests: list[str] = []
    page.on(
        "request",
        lambda request: requests.append(request.url)
        if request.method != "GET"
        and re.search(td.UPDATE_NETWORK_API_ROUTE_PATTERN, request.url)
        else None,
    )
    return requests


def _login_again(ctx: Ctx, credentials: tuple[str, str]):
    """Log in again after the session was cleared / signed out."""
    login(ctx.page, credentials)
    open_coverage(ctx.explorer)
    expect(ctx.tree.region_rows(ctx.region).first).to_be_visible(timeout=15000)
    refreshed_region_id = ctx.tree.get_region_id(ctx.region)
    assert refreshed_region_id == ctx.region_id, (
        f"Region ID changed after login. Expected: {ctx.region_id}, "
        f"Actual: {refreshed_region_id}"
    )
    ctx.tree.expand_region(ctx.region)


def _network_row_texts(page: Page) -> list[str]:
    """Text of every network row currently rendered in the Coverage tree."""
    rows = page.locator("button").filter(
        has_text=re.compile(r"^(?:Network:\s+)?G\d+-\S+\s+-\s+")
    )
    return [text.strip() for text in rows.all_inner_texts()]


def _second_session(browser, credentials: tuple[str, str]):
    """Open a second browser context logged in as the same user."""
    context = browser.new_context(viewport=Config.VIEWPORT)
    page = context.new_page()
    explorer, tree, modal, edit = _open_coverage_modals(page, credentials)
    explorer.verify_page_loaded()
    explorer.verify_coverage_panel_open()
    return context, page, tree, modal, edit


# ===========================================================================
# UI (001 - 024)
# ===========================================================================

def test_TC_EDIT_NETWORK_001_edit_modal_opens_from_network_details(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME, open_edit=False)

    ctx.modal.verify_modal_open()
    expect(ctx.modal.edit_button).to_be_visible()
    expect(ctx.modal.close_button).to_be_visible()

    ctx.modal.click_edit()

    edit = ctx.edit
    edit.verify_modal_open()
    edit.verify_network_name_value(ctx.name)
    expect(edit.network_name_input).to_be_editable()
    expect(edit.details_input).to_be_editable()
    expect(edit.map_container).to_be_visible()
    expect(edit.active_checkbox).to_be_enabled()
    expect(edit.cancel_button).to_be_visible()
    expect(edit.update_button).to_be_visible()



def test_TC_EDIT_NETWORK_002_modal_title_displays_correctly(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)
    edit = ctx.edit

    expect(edit.modal_heading).to_have_text(td.MODAL_TITLE)
    expect(edit.close_button).to_be_visible()

    weight = edit.modal_heading.evaluate("el => getComputedStyle(el).fontWeight")
    assert weight == "bold" or int(weight) >= 600, f"Header is not bold (weight={weight})"

    heading_box = edit.modal_heading.bounding_box()
    close_box = edit.close_button.bounding_box()
    assert heading_box["x"] < close_box["x"], "Header should be left of the X icon"



def test_TC_EDIT_NETWORK_003_all_form_elements_displayed(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)

    ctx.edit.verify_elements_visible()



def test_TC_EDIT_NETWORK_004_form_is_prepopulated(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page, credentials, td.NAME_PREFILL, details=td.DETAILS_PREFILL, open_edit=False
    )

    ctx.modal.click_edit()
    edit = ctx.edit
    edit.verify_modal_open()

    edit.verify_network_name_value(ctx.name)
    edit.verify_details_value(td.DETAILS_PREFILL)
    expect(edit.active_checkbox).to_be_checked()
    expect(edit.polygon_shapes.first).to_be_visible()
    edit.verify_vertex_count(td.POLYGON_VERTEX_COUNT)



def test_TC_EDIT_NETWORK_005_network_name_is_editable(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)
    edit = ctx.edit

    expect(edit.network_name_input).to_be_editable()
    edit.type_into_network_name(td.TYPED_INPUT)
    assert edit.network_name_input.input_value().endswith(td.TYPED_INPUT)

    for _ in td.TYPED_INPUT:
        edit.network_name_input.press("Backspace")
    edit.verify_network_name_value(ctx.name)



def test_TC_EDIT_NETWORK_006_details_empty_when_saved_without_details(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)

    # Genuinely empty: no 'null' / 'undefined' / whitespace-only content.
    ctx.edit.verify_details_value("")



def test_TC_EDIT_NETWORK_007_edit_opens_correct_data_for_different_networks(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page,
        credentials,
        td.DEFAULT_EDIT_NAME,
        others=(NetSpec(td.NAME_OTHER, details=td.DETAILS_OTHER),),
    )
    edit = ctx.edit
    other_name = ctx.others[0]

    edit.verify_network_name_value(ctx.name)
    edit.verify_details_value("")
    expect(edit.active_checkbox).to_be_checked()
    edit.verify_vertex_count(td.POLYGON_VERTEX_COUNT)
    edit.cancel()
    edit.verify_modal_closed()

    _reopen_edit(ctx, other_name)

    # No data from the previously opened network.
    edit.verify_network_name_value(other_name)
    edit.verify_details_value(td.DETAILS_OTHER)
    expect(edit.active_checkbox).to_be_checked()
    edit.verify_vertex_count(td.POLYGON_VERTEX_COUNT)


@known_bug("Sheet 008 FAIL: required 'Network Name' label has no asterisk (*)")

def test_TC_EDIT_NETWORK_008_required_asterisk_on_network_name(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)

    expect(ctx.edit.network_name_label).to_contain_text("*")
    expect(ctx.edit.details_label).not_to_contain_text("*")



def test_TC_EDIT_NETWORK_009_button_labels_and_styling(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)
    edit = ctx.edit

    expect(edit.cancel_button).to_have_text("Cancel")
    expect(edit.update_button).to_have_text("Update Network")

    update_bg = edit.update_button.evaluate("el => getComputedStyle(el).backgroundColor")
    cancel_bg = edit.cancel_button.evaluate("el => getComputedStyle(el).backgroundColor")
    assert update_bg != "rgba(0, 0, 0, 0)", "Update Network should be a filled primary button"
    assert update_bg != cancel_bg, "Primary and secondary buttons look identical"


@known_bug("Sheet 010 FAIL: Network Name input is not auto-focused when Edit opens")

def test_TC_EDIT_NETWORK_010_default_focus_on_network_name(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)

    expect(ctx.edit.network_name_input).to_be_focused()


@known_bug(
    "Sheet 011 FAIL: placeholder is not shown when the field is cleared "
    "(attribute may still exist, so non-strict)",
    strict=False,
)

def test_TC_EDIT_NETWORK_011_placeholder_behavior(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)
    edit = ctx.edit

    edit.clear_network_name()
    expect(edit.network_name_input).to_have_attribute(
        "placeholder", td.NETWORK_NAME_PLACEHOLDER
    )
    edit.verify_network_name_value("")
    assert edit.network_name_input.evaluate("el => el.matches(':placeholder-shown')"), (
        "Placeholder is not displayed while the field is empty"
    )

    edit.type_into_network_name(td.PLACEHOLDER_TYPED_CHAR)
    edit.verify_network_name_value(td.PLACEHOLDER_TYPED_CHAR)
    assert not edit.network_name_input.evaluate("el => el.matches(':placeholder-shown')")



def test_TC_EDIT_NETWORK_012_active_checkbox_reflects_saved_status(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page,
        credentials,
        td.NAME_ACTIVE_SAVED,
        active=True,
        others=(NetSpec(td.NAME_INACTIVE_SAVED, active=False),),
    )

    expect(ctx.edit.active_checkbox).to_be_checked()
    ctx.edit.cancel()
    ctx.edit.verify_modal_closed()

    _reopen_edit(ctx, ctx.others[0])
    expect(ctx.edit.active_checkbox).not_to_be_checked()



def test_TC_EDIT_NETWORK_013_active_checkbox_toggles(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)
    edit = ctx.edit

    expect(edit.active_checkbox).to_be_checked()
    edit.active_checkbox.click()
    expect(edit.active_checkbox).not_to_be_checked()
    edit.active_checkbox.click()
    expect(edit.active_checkbox).to_be_checked()



def test_TC_EDIT_NETWORK_014_close_via_x_discards_changes(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)
    edit = ctx.edit

    edit.fill_network_name(td.CLOSE_ICON_NAME)
    edit.fill_details(td.CLOSE_ICON_DETAILS)
    edit.set_active(False)
    edit.close_via_x()
    edit.verify_modal_closed()

    _expect_in_tree(ctx, ctx.name)
    _expect_not_in_tree(ctx, td.CLOSE_ICON_NAME)
    _assert_details_modal(ctx, ctx.name)
    _assert_edit_values(ctx, ctx.name, details="", active=True)


def test_TC_EDIT_NETWORK_015_escape_closes_without_saving(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)

    ctx.edit.fill_network_name(td.ESCAPE_NAME)
    page.keyboard.press("Escape")
    ctx.edit.verify_modal_closed()

    _expect_in_tree(ctx, ctx.name)
    _expect_not_in_tree(ctx, td.ESCAPE_NAME)



def test_TC_EDIT_NETWORK_016_backdrop_click_never_saves(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)

    ctx.edit.fill_network_name(td.BACKDROP_NAME)
    page.mouse.click(10, 10)
    page.wait_for_timeout(500)

    # The modal may close or stay open by design - the change must never be saved.
    if ctx.edit.modal_heading.is_visible():
        ctx.edit.cancel()
        ctx.edit.verify_modal_closed()

    _expect_in_tree(ctx, ctx.name)
    _expect_not_in_tree(ctx, td.BACKDROP_NAME)



def test_TC_EDIT_NETWORK_017_cancel_discards_all_unsaved_edits(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)
    edit = ctx.edit

    edit.fill_network_name(td.CANCEL_NAME)
    edit.fill_details(td.CANCEL_DETAILS)
    edit.add_polygon_vertex()          # 4 -> 5 vertices
    edit.set_active(False)
    edit.cancel()
    edit.verify_modal_closed()

    _expect_not_in_tree(ctx, td.CANCEL_NAME)
    _assert_edit_values(
        ctx, ctx.name, details="", active=True, vertices=td.POLYGON_VERTEX_COUNT
    )



def test_TC_EDIT_NETWORK_018_close_without_changes_has_no_side_effects(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)

    ctx.edit.cancel()

    ctx.edit.verify_modal_closed()
    expect(ctx.edit.error_notification).to_have_count(0)
    _expect_in_tree(ctx, ctx.name)



def test_TC_EDIT_NETWORK_019_reopen_after_cancel_shows_saved_values(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)

    ctx.edit.fill_network_name(td.DISCARDED_NAME)
    ctx.edit.fill_details(td.DISCARDED_DETAILS)
    ctx.edit.cancel()
    ctx.edit.verify_modal_closed()

    _assert_edit_values(ctx, ctx.name, details="")



def test_TC_EDIT_NETWORK_020_keyboard_tab_order(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)

    order = ctx.edit.focus_order()
    first_seen = [label for i, label in enumerate(order) if label not in order[:i]]

    for label in ("name", "details", "active", "cancel", "update"):
        assert label in first_seen, f"{label} never received focus. Order: {first_seen}"

    position = {label: first_seen.index(label) for label in first_seen}
    assert (
        position["name"]
        < position["details"]
        < position["active"]
        < position["cancel"]
        < position["update"]
    ), f"Unexpected tab order: {first_seen}"
    # Focus must stay inside the modal while tabbing.
    expect(ctx.edit.modal_heading).to_be_visible()



def test_TC_EDIT_NETWORK_021_enter_key_submits_form(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.ENTER_ORIGINAL)
    new_name = unique(td.ENTER_NEW)
    update_requests = _track_update_requests(page)

    ctx.edit.fill_network_name(new_name)
    ctx.edit.press_enter_on_name()

    ctx.edit.verify_modal_closed()
    assert len(update_requests) == 1, f"Expected 1 update request, got {update_requests}"
    _expect_in_tree(ctx, new_name)
    _expect_not_in_tree(ctx, ctx.name)



def test_TC_EDIT_NETWORK_022_edit_button_activated_by_keyboard(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME, open_edit=False)
    edit_button = ctx.modal.edit_button

    ctx.modal.modal_heading.click()
    reached = False
    for _ in range(15):
        page.keyboard.press("Tab")
        if edit_button.evaluate("el => el === document.activeElement"):
            reached = True
            break
    assert reached, "Edit button was not reached with the Tab key"

    expect(edit_button).to_be_focused()
    page.keyboard.press("Enter")

    ctx.edit.verify_modal_open()



def test_TC_EDIT_NETWORK_023_layout_at_different_zoom_levels(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)
    edit = ctx.edit

    for width, height in td.ZOOM_VIEWPORTS:
        page.set_viewport_size({"width": width, "height": height})
        edit.verify_modal_open()

        for control in (edit.network_name_input, edit.cancel_button, edit.update_button):
            control.scroll_into_view_if_needed()
            expect(control).to_be_visible()
            expect(control).to_be_in_viewport()

        box = edit.network_name_input.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width + 1, (
            f"Network Name field is cut off at {width}x{height}"
        )



def test_TC_EDIT_NETWORK_024_details_textarea_resizes(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DEFAULT_EDIT_NAME)
    edit = ctx.edit

    edit.details_input.scroll_into_view_if_needed()
    before = edit.details_input.bounding_box()
    handle_x = before["x"] + before["width"] - 4
    handle_y = before["y"] + before["height"] - 4

    page.mouse.move(handle_x, handle_y)
    page.mouse.down()
    page.mouse.move(handle_x, handle_y + 60, steps=5)
    page.mouse.up()

    after = edit.details_input.bounding_box()
    assert after["height"] > before["height"], "Details textarea did not resize"

    for control in (edit.network_name_input, edit.cancel_button, edit.update_button):
        control.scroll_into_view_if_needed()
        expect(control).to_be_visible()


# ===========================================================================
# Functional (025 - 049)
# ===========================================================================

def test_TC_EDIT_NETWORK_025_update_network_name_only(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.NAME_ONLY_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = unique(td.NAME_ONLY_NEW)

    _edit_and_save(ctx, name=new_name)

    _expect_in_tree(ctx, new_name)
    _expect_not_in_tree(ctx, ctx.name)
    _assert_edit_values(
        ctx, new_name, details=td.DETAILS_ORIGINAL, active=True,
        vertices=td.POLYGON_VERTEX_COUNT,
    )



def test_TC_EDIT_NETWORK_026_update_details_only(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page, credentials, td.DETAILS_ONLY_ORIGINAL, details=td.DETAILS_ORIGINAL
    )

    _edit_and_save(ctx, details=td.DETAILS_ONLY_NEW)

    _expect_in_tree(ctx, ctx.name)
    _assert_edit_values(
        ctx, ctx.name, details=td.DETAILS_ONLY_NEW, active=True,
        vertices=td.POLYGON_VERTEX_COUNT,
    )


@known_bug(
    "Sheet 027 FAIL: Network Details 'Status' badge still shows Active after "
    "saving Inactive (see Add Network 033/034)"
)

def test_TC_EDIT_NETWORK_027_update_active_status_only(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page, credentials, td.ACTIVE_ONLY_ORIGINAL, details=td.DETAILS_ORIGINAL
    )

    _edit_and_save(ctx, active=False)

    # Name, Details, polygon unchanged and Active saved as unchecked ...
    _assert_edit_values(
        ctx, ctx.name, details=td.DETAILS_ORIGINAL, active=False,
        vertices=td.POLYGON_VERTEX_COUNT,
    )
    # ... and the Status badge (the part that currently fails) shows Inactive.
    _open_details(ctx, ctx.name)
    expect(ctx.modal.status_badge(td.STATUS_INACTIVE)).to_be_visible()



def test_TC_EDIT_NETWORK_028_update_multiple_fields_together(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.MULTI_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = unique(td.MULTI_NEW)

    _edit_and_save(ctx, name=new_name, details=td.MULTI_DETAILS_NEW, active=False)

    _expect_in_tree(ctx, new_name)
    _expect_not_in_tree(ctx, ctx.name)
    # Active badge display is tracked separately (027).
    _assert_edit_values(ctx, new_name, details=td.MULTI_DETAILS_NEW, active=False)



def test_TC_EDIT_NETWORK_029_edit_with_valid_name_succeeds(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.VALID_SAVE_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = unique(td.VALID_SAVE_NEW)

    _edit_and_save(ctx, name=new_name, details=td.VALID_SAVE_DETAILS)

    _expect_in_tree(ctx, new_name)
    _assert_details_modal(ctx, new_name)



def test_TC_EDIT_NETWORK_030_success_notification_displayed(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.NOTIFICATION_ORIGINAL, details=td.DETAILS_ORIGINAL)

    ctx.edit.fill_network_name(unique(td.NOTIFICATION_NEW))
    ctx.edit.update()

    toast = ctx.edit.success_toast
    expect(toast).to_be_visible(timeout=5000)

    # Displayed at the bottom-right corner of the viewport.
    box = toast.bounding_box()
    viewport = page.viewport_size
    assert box is not None, "Success toast has no bounding box"
    assert box["x"] + box["width"] / 2 > viewport["width"] / 2, "Toast is not on the right side"
    assert box["y"] + box["height"] / 2 > viewport["height"] / 2, "Toast is not at the bottom"

    expect(toast).to_be_hidden(timeout=15000)   # auto-dismisses



def test_TC_EDIT_NETWORK_031_modal_closes_after_save(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.MODAL_CLOSE_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = unique(td.MODAL_CLOSE_NEW)

    _edit_and_save(ctx, name=new_name)

    _expect_in_tree(ctx, new_name)
    _expect_not_in_tree(ctx, ctx.name)



def test_TC_EDIT_NETWORK_032_save_without_changes(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.NO_CHANGE_ORIGINAL, details=td.DETAILS_ORIGINAL)
    edit = ctx.edit

    if edit.update_button.is_enabled():
        edit.update()
        edit.verify_modal_closed()
        expect(edit.duplicate_name_error).to_have_count(0)
    else:
        edit.verify_update_disabled()   # disabled until something changes
        edit.cancel()

    _expect_one_in_tree(ctx, ctx.name)



def test_TC_EDIT_NETWORK_033_revert_to_original_name(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.REVERT_ORIGINAL, details=td.DETAILS_ORIGINAL)
    temp_name = unique(td.REVERT_TEMP)

    # Step 1: rename to the temporary name and make sure the API call succeeded.
    with page.expect_response(
        lambda response: (
            re.search(td.UPDATE_NETWORK_API_ROUTE_PATTERN, response.url)
            and response.request.method != "GET"
        ),
        timeout=15000,
    ) as response_info:
        _edit_and_save(ctx, name=temp_name)

    response = response_info.value
    assert response.ok, (
        f"Network update failed. HTTP {response.status} for {response.url}: "
        f"{response.text()}"
    )
    _expect_in_tree(ctx, temp_name)

    # Step 2: Network Details > Edit again, revert to the original name.
    _reopen_edit(ctx, temp_name)
    _edit_and_save(ctx, name=ctx.name)

    # Step 3: original name in hierarchy and Network Details, ID unchanged.
    _expect_in_tree(ctx, ctx.name)
    _expect_not_in_tree(ctx, temp_name)
    _assert_details_modal(ctx, ctx.name)
    assert ctx.tree.opened_network_id == ctx.network_id, (
        "Network ID changed after reverting the network name"
    )


def test_TC_EDIT_NETWORK_034_multiple_consecutive_edits(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.CONSECUTIVE_ORIGINAL, details=td.DETAILS_ORIGINAL)
    names = [unique(name) for name in td.CONSECUTIVE_NAMES]

    current = ctx.name
    for new_name in names:
        if current != ctx.name:
            _reopen_edit(ctx, current)
        _edit_and_save(ctx, name=new_name)
        _expect_in_tree(ctx, new_name)
        current = new_name

    _expect_in_tree(ctx, names[-1])
    for old_name in [ctx.name, *names[:-1]]:
        _expect_not_in_tree(ctx, old_name)
    _assert_details_modal(ctx, names[-1])



def test_TC_EDIT_NETWORK_035_reopen_edit_after_save_shows_saved_values(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.REOPEN_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = unique(td.REOPEN_NEW)

    _edit_and_save(ctx, name=new_name, details=td.REOPEN_DETAILS_NEW, active=False)

    _assert_edit_values(ctx, new_name, details=td.REOPEN_DETAILS_NEW, active=False)



def test_TC_EDIT_NETWORK_036_minimum_length_name(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.MIN_LENGTH_ORIGINAL, details=td.DETAILS_ORIGINAL)

    _edit_and_save(ctx, name=td.MIN_LENGTH_NEW)

    _expect_in_tree(ctx, td.MIN_LENGTH_NEW)
    _assert_details_modal(ctx, td.MIN_LENGTH_NEW)



def test_TC_EDIT_NETWORK_037_maximum_length_name_255(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.MAX_255_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = padded_name(td.MAX_255_FILLER * td.MAX_NAME_LENGTH, td.MAX_NAME_LENGTH)
    assert len(new_name) == td.MAX_NAME_LENGTH

    _edit_and_save(ctx, name=new_name)

    _expect_in_tree(ctx, new_name)
    _assert_details_modal(ctx, new_name)   # full value shown in Network Details



def test_TC_EDIT_NETWORK_038_boundary_max_length_minus_one_254(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.MAX_254_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = padded_name(td.MAX_254_FILLER * td.MAX_254_LENGTH, td.MAX_254_LENGTH)
    assert len(new_name) == td.MAX_254_LENGTH

    _edit_and_save(ctx, name=new_name)

    _expect_in_tree(ctx, new_name)



def test_TC_EDIT_NETWORK_039_numeric_name(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.NUMERIC_ORIGINAL, details=td.DETAILS_ORIGINAL)

    _edit_and_save(ctx, name=td.NUMERIC_NEW)

    _expect_in_tree(ctx, td.NUMERIC_NEW)
    _assert_details_modal(ctx, td.NUMERIC_NEW)



def test_TC_EDIT_NETWORK_040_alphanumeric_name(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.ALPHANUMERIC_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = unique(td.ALPHANUMERIC_NEW)

    _edit_and_save(ctx, name=new_name)

    _expect_in_tree(ctx, new_name)
    _assert_details_modal(ctx, new_name)



def test_TC_EDIT_NETWORK_041_special_characters_name(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.SPECIAL_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = unique(td.SPECIAL_NEW)

    _edit_and_save(ctx, name=new_name)

    _expect_in_tree(ctx, new_name)
    expect(ctx.tree.network_rows(ctx.region_id, new_name).first).not_to_contain_text("&amp;")
    _assert_details_modal(ctx, new_name)



def test_TC_EDIT_NETWORK_042_unicode_nepali_name(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.UNICODE_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = unique(td.UNICODE_NEW)

    _edit_and_save(ctx, name=new_name)

    _expect_in_tree(ctx, new_name)
    _assert_details_modal(ctx, new_name)

    _reload_coverage(ctx)
    _expect_in_tree(ctx, new_name)



def test_TC_EDIT_NETWORK_043_case_only_change(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.CASE_ORIGINAL, details=td.DETAILS_ORIGINAL)
    upper_name = ctx.name.upper()

    _edit_and_save(ctx, name=upper_name)   # must not be blocked as duplicate of itself

    _expect_in_tree(ctx, upper_name)
    _assert_details_modal(ctx, upper_name)



def test_TC_EDIT_NETWORK_044_leading_trailing_spaces_trimmed(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.TRIM_ORIGINAL, details=td.DETAILS_ORIGINAL)
    trimmed = unique(td.TRIM_BASE)

    _edit_and_save(ctx, name=f" {trimmed} ")

    _expect_in_tree(ctx, trimmed)
    _assert_details_modal(ctx, trimmed)
    _assert_edit_values(ctx, trimmed, details=td.DETAILS_ORIGINAL)



def test_TC_EDIT_NETWORK_045_details_multiline_preserved(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.MULTILINE_DETAILS_ORIGINAL)

    _edit_and_save(ctx, details=td.MULTILINE_DETAILS_NEW)

    _assert_edit_values(ctx, ctx.name, details=td.MULTILINE_DETAILS_NEW)



def test_TC_EDIT_NETWORK_046_details_special_and_unicode_characters(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.SPECIAL_DETAILS_ORIGINAL)

    _edit_and_save(ctx, details=td.SPECIAL_DETAILS_NEW)

    _assert_edit_values(ctx, ctx.name, details=td.SPECIAL_DETAILS_NEW)



def test_TC_EDIT_NETWORK_047_clear_existing_details(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page, credentials, td.CLEAR_DETAILS_ORIGINAL, details=td.CLEAR_DETAILS_TEXT
    )

    _edit_and_save(ctx, details="")

    _assert_edit_values(ctx, ctx.name, details="")



def test_TC_EDIT_NETWORK_048_update_button_loading_state(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.LOADING_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = unique(td.LOADING_NEW)

    def _delay_update_only(route):
        if route.request.method != "GET":
            page.wait_for_timeout(td.LOADING_DELAY_MS)
        route.continue_()

    page.route(re.compile(td.UPDATE_NETWORK_API_ROUTE_PATTERN), _delay_update_only)

    ctx.edit.fill_network_name(new_name)
    ctx.edit.update()

    expect(ctx.edit.update_button).to_be_disabled(timeout=5000)
    expect(ctx.edit.update_button).to_contain_text(td.LOADING_BUTTON_TEXT, timeout=5000)

    ctx.edit.verify_modal_closed()
    _expect_in_tree(ctx, new_name)



def test_TC_EDIT_NETWORK_049_double_click_update_sends_one_request(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DOUBLE_CLICK_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = unique(td.DOUBLE_CLICK_NEW)
    update_requests = _track_update_requests(page)

    ctx.edit.fill_network_name(new_name)
    ctx.edit.update_button.dblclick()
    ctx.edit.verify_modal_closed()

    assert len(update_requests) == 1, f"Expected 1 update request, got {update_requests}"
    _expect_one_in_tree(ctx, new_name)
    _expect_not_in_tree(ctx, ctx.name)


# ===========================================================================
# Validation (050 - 061)
# ===========================================================================

def test_TC_EDIT_NETWORK_050_empty_network_name_blocked(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.EMPTY_NAME_ORIGINAL, details=td.DETAILS_ORIGINAL)

    ctx.edit.clear_network_name()
    ctx.edit.update()

    ctx.edit.verify_modal_open()
    expect(ctx.edit.name_required_error).to_be_visible(timeout=5000)
    _expect_in_tree(ctx, ctx.name)



def test_TC_EDIT_NETWORK_051_whitespace_only_name_blocked(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page, credentials, td.WHITESPACE_NAME_ORIGINAL, details=td.DETAILS_ORIGINAL
    )

    ctx.edit.fill_network_name(td.WHITESPACE_NAME)
    ctx.edit.update()

    ctx.edit.verify_modal_open()
    expect(ctx.edit.name_required_error).to_be_visible(timeout=5000)
    _expect_in_tree(ctx, ctx.name)


@known_bug("Sheet 052 FAIL: validation error is not removed once a valid name is typed")

def test_TC_EDIT_NETWORK_052_validation_message_auto_clears(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page, credentials, td.VALIDATION_CLEAR_ORIGINAL, details=td.DETAILS_ORIGINAL
    )

    ctx.edit.clear_network_name()
    ctx.edit.update()
    expect(ctx.edit.name_required_error).to_be_visible(timeout=5000)

    ctx.edit.fill_network_name(unique(td.VALIDATION_CLEAR_NEW))

    expect(ctx.edit.name_required_error).to_be_hidden(timeout=5000)



def test_TC_EDIT_NETWORK_053_name_exceeding_max_length_rejected(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.EXCEEDED_ORIGINAL, details=td.DETAILS_ORIGINAL)

    _assert_over_limit_rejected(ctx, td.OVER_MAX_NAME_K)



def test_TC_EDIT_NETWORK_054_pasted_long_name_truncated_or_rejected(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.PASTE_LONG_ORIGINAL, details=td.DETAILS_ORIGINAL)

    _assert_over_limit_rejected(ctx, td.PASTE_LONG_NAME)


@known_bug("Sheet 055 FAIL: Details has no length limit (limit to be confirmed)")

def test_TC_EDIT_NETWORK_055_details_exceeding_max_length_rejected(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.LONG_DETAILS_ORIGINAL, details=td.DETAILS_ORIGINAL)
    edit = ctx.edit

    edit.fill_details(td.OVER_MAX_DETAILS)
    if len(edit.details_input.input_value()) < len(td.OVER_MAX_DETAILS):
        return  # field blocks typing beyond the limit

    edit.update()
    edit.verify_modal_open()
    expect(edit.details_too_long_error).to_be_visible(timeout=5000)



def test_TC_EDIT_NETWORK_056_duplicate_name_in_same_region_is_allowed(
    page: Page, credentials: tuple[str, str]
):
    """Per the sheet, renaming to another network's name in the same region is NOT blocked."""
    ctx = _prepare(
        page,
        credentials,
        td.DUP_EXACT_ORIGINAL,
        details=td.DETAILS_ORIGINAL,
        others=(NetSpec(td.DUP_EXACT_EXISTING),),
    )
    shared_name = ctx.others[0]

    ctx.edit.fill_network_name(shared_name)
    ctx.edit.update()

    ctx.edit.verify_modal_closed()
    _reload_coverage(ctx)
    expect(ctx.tree.network_rows(ctx.region_id, shared_name)).to_have_count(2)
    expect(ctx.tree.network_rows(ctx.region_id, ctx.name)).to_have_count(0)



def test_TC_EDIT_NETWORK_057_same_name_in_different_region_allowed(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page,
        credentials,
        td.CROSS_REGION_ORIGINAL,
        details=td.DETAILS_ORIGINAL,
        others=(NetSpec(td.CROSS_REGION_EXISTING, region=td.OTHER_REGION_NAME),),
    )
    shared_name = ctx.others[0]

    _edit_and_save(ctx, name=shared_name)

    _expect_in_tree(ctx, shared_name)
    _expect_not_in_tree(ctx, ctx.name)



def test_TC_EDIT_NETWORK_058_emoji_in_name_handled_gracefully(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.EMOJI_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = unique(td.EMOJI_NEW)

    if _try_save(ctx, new_name):
        _expect_in_tree(ctx, new_name)
        _assert_details_modal(ctx, new_name)
    else:
        expect(ctx.edit.error_notification).to_be_visible()   # clear validation message



def test_TC_EDIT_NETWORK_059_special_characters_only_name(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.SPECIAL_ONLY_ORIGINAL, details=td.DETAILS_ORIGINAL)

    _edit_and_save(ctx, name=td.SPECIAL_ONLY_NEW)

    _expect_in_tree(ctx, td.SPECIAL_ONLY_NEW)



def test_TC_EDIT_NETWORK_060_multiline_text_in_name_does_not_break_form(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page,
        credentials,
        td.MULTILINE_NAME_ORIGINAL,
        details=td.DETAILS_ORIGINAL,
    )
    edit = ctx.edit

    multiline_name = unique(td.MULTILINE_NAME_NEW)

    edit.fill_network_name(multiline_name)

    # Verify that the input normalizes multiline text into one line.
    entered_name = edit.network_name_input.input_value()

    assert "\n" not in entered_name, (
        f"Line break found in network name input: {entered_name!r}"
    )
    assert "\r" not in entered_name, (
        f"Carriage return found in network name input: {entered_name!r}"
    )

    edit.update()

    try:
        edit.verify_modal_closed()

    except AssertionError:
        expect(edit.error_notification).to_be_visible()
        return

    _reload_coverage(ctx)

    network_rows = _network_row_texts(page)

    matching_rows = [
        text for text in network_rows
        if multiline_name.replace("\n", " ").replace("\r", " ") in text
    ]

    assert matching_rows, (
        f"Updated network name not found: {multiline_name!r}"
    )

    for row_text in matching_rows:
        # Remove the tree node type and network ID.
        saved_name = row_text.split("\n", 1)[-1].strip()

        saved_name = re.sub(
            r"^G\d+-D\d+\s*-\s*",
            "",
            saved_name,
        )

        assert "\n" not in saved_name and "\r" not in saved_name, (
            f"Line break found in saved network name: {saved_name!r}"
        )



def test_TC_EDIT_NETWORK_061_validation_failure_keeps_data_unchanged(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page, credentials, td.VALIDATION_FAILURE_ORIGINAL, details=td.DETAILS_ORIGINAL
    )

    ctx.edit.clear_network_name()
    ctx.edit.update()
    expect(ctx.edit.name_required_error).to_be_visible(timeout=5000)

    ctx.edit.cancel()
    ctx.edit.verify_modal_closed()

    _expect_in_tree(ctx, ctx.name)
    _assert_details_modal(ctx, ctx.name)
    _assert_edit_values(
        ctx, ctx.name, details=td.DETAILS_ORIGINAL, active=True,
        vertices=td.POLYGON_VERTEX_COUNT,
    )


# ===========================================================================
# Security (062 - 065)
# ===========================================================================

def test_TC_EDIT_NETWORK_062_script_injection_in_name(
    page: Page, credentials: tuple[str, str]
):
    dialogs: list[str] = []
    page.on("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))

    ctx = _prepare(page, credentials, td.XSS_NAME_ORIGINAL, details=td.DETAILS_ORIGINAL)
    payload = f"{td.XSS_NAME_PAYLOAD}{unique('')}"

    if _try_save(ctx, payload):
        _expect_in_tree(ctx, payload)          # shown literally as plain text
        _assert_details_modal(ctx, payload)

    assert not dialogs, f"JavaScript dialog triggered - payload executed: {dialogs}"
    expect(page.locator("script", has_text="alert('test')")).to_have_count(0)



def test_TC_EDIT_NETWORK_063_html_script_injection_in_details(
    page: Page, credentials: tuple[str, str]
):
    dialogs: list[str] = []
    page.on("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))

    ctx = _prepare(page, credentials, td.XSS_DETAILS_ORIGINAL)

    _edit_and_save(ctx, details=td.XSS_DETAILS_PAYLOAD)

    _assert_edit_values(ctx, ctx.name, details=td.XSS_DETAILS_PAYLOAD)   # plain text
    _assert_details_modal(ctx, ctx.name)

    assert not dialogs, f"JavaScript dialog triggered - payload executed: {dialogs}"
    expect(page.locator("img[src='x']")).to_have_count(0)



def test_TC_EDIT_NETWORK_064_html_tags_in_name_rendered_as_text(
    page: Page, credentials: tuple[str, str]
):
    dialogs: list[str] = []
    page.on("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))

    ctx = _prepare(page, credentials, td.HTML_NAME_ORIGINAL, details=td.DETAILS_ORIGINAL)
    payload = f"{td.HTML_NAME_PAYLOAD}{unique('')}"

    _edit_and_save(ctx, name=payload)

    _expect_in_tree(ctx, payload)
    _assert_details_modal(ctx, payload)

    assert not dialogs, f"JavaScript dialog triggered - payload executed: {dialogs}"
    expect(page.locator("b", has_text="Bold")).to_have_count(0)
    expect(page.locator("img[src='x']")).to_have_count(0)



def test_TC_EDIT_NETWORK_065_user_without_role_cannot_edit(
    page: Page,
    credentials: tuple[str, str],
    restricted_credentials: tuple[str, str],
):
    # Setup as admin, then switch to the restricted (no-role) user.
    ctx = _prepare(page, credentials, td.PERMISSION_ORIGINAL, open_edit=False)
    ctx.explorer.clear_session_data()
    _login_again(ctx, restricted_credentials)
    _open_details(ctx, ctx.name)

    try:
        expect(ctx.modal.edit_button).to_be_visible(timeout=5000)
    except AssertionError:
        return  # Edit is not offered to this user -> cannot edit
    if ctx.modal.edit_button.is_disabled():
        return

    ctx.modal.click_edit()
    ctx.edit.fill_network_name(unique(td.PERMISSION_NEW))
    ctx.edit.update()

    # A clear message is shown and nothing is saved.
    expect(ctx.edit.permission_error).to_be_visible(timeout=8000)
    ctx.edit.cancel()
    _expect_in_tree(ctx, ctx.name)


# ===========================================================================
# Error handling (066 - 074)
# ===========================================================================

def test_TC_EDIT_NETWORK_066_update_without_internet(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.OFFLINE_ORIGINAL, details=td.DETAILS_ORIGINAL)
    ctx.edit.fill_network_name(td.OFFLINE_NEW)

    page.context.set_offline(True)
    try:
        ctx.edit.update()
        expect(ctx.edit.no_network_connection_error_toast).to_be_visible(timeout=10000)
        ctx.edit.verify_modal_open()
        ctx.edit.verify_network_name_value(td.OFFLINE_NEW)
    finally:
        page.context.set_offline(False)

    _expect_not_in_tree(ctx, td.OFFLINE_NEW)
    _expect_in_tree(ctx, ctx.name)



def test_TC_EDIT_NETWORK_067_server_error_500(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.SERVER_ERROR_ORIGINAL, details=td.DETAILS_ORIGINAL)

    def _fail_update_only(route):
        if route.request.method == "GET":
            route.continue_()
        else:
            route.fulfill(status=500, body="Internal Server Error")

    page.route(re.compile(td.UPDATE_NETWORK_API_ROUTE_PATTERN), _fail_update_only)

    ctx.edit.fill_network_name(td.SERVER_ERROR_NEW)
    ctx.edit.update()

    expect(ctx.edit.error_notification).to_be_visible(timeout=10000)
    ctx.edit.verify_modal_open()
    ctx.edit.verify_network_name_value(td.SERVER_ERROR_NEW)
    ctx.edit.verify_update_enabled()
    expect(page.get_by_text(td.RAW_SERVER_ERROR_PATTERN)).to_have_count(0)
    _expect_not_in_tree(ctx, td.SERVER_ERROR_NEW)


def test_TC_EDIT_NETWORK_068_slow_network_timeout(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.TIMEOUT_ORIGINAL, details=td.DETAILS_ORIGINAL)

    def _timeout_update_only(route):
        if route.request.method == "GET":
            route.continue_()
            return
        page.wait_for_timeout(td.TIMEOUT_DELAY_MS)
        route.abort("timedout")

    page.route(re.compile(td.UPDATE_NETWORK_API_ROUTE_PATTERN), _timeout_update_only)

    ctx.edit.fill_network_name(td.TIMEOUT_NEW)
    ctx.edit.update()

    expect(ctx.edit.update_button).to_contain_text(td.LOADING_BUTTON_TEXT, timeout=2000)
    expect(ctx.edit.error_notification).to_be_visible(timeout=15000)
    ctx.edit.verify_update_enabled()
    ctx.edit.verify_modal_open()
    _expect_not_in_tree(ctx, td.TIMEOUT_NEW)



def test_TC_EDIT_NETWORK_069_backend_validation_message_displayed(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page, credentials, td.BACKEND_VALIDATION_ORIGINAL, details=td.DETAILS_ORIGINAL
    )

    def _reject_update_only(route):
        if route.request.method == "GET":
            route.continue_()
            return
        route.fulfill(
            status=422,
            content_type="application/json",
            body=(
                '{"message":"%s","errors":{"label":["%s"]}}'
                % (td.NETWORK_NAME_TOO_LONG, td.NETWORK_NAME_TOO_LONG)
            ),
        )

    page.route(re.compile(td.UPDATE_NETWORK_API_ROUTE_PATTERN), _reject_update_only)

    ctx.edit.fill_network_name(td.BACKEND_VALIDATION_NAME)
    ctx.edit.update()

    expect(ctx.edit.name_too_long_error).to_be_visible(timeout=5000)
    ctx.edit.verify_modal_open()
    ctx.edit.cancel()
    _expect_in_tree(ctx, ctx.name)



def test_TC_EDIT_NETWORK_070_update_after_session_data_cleared(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.SESSION_CLEARED_ORIGINAL, details=td.DETAILS_ORIGINAL)

    ctx.edit.fill_network_name(td.SESSION_CLEARED_NEW)
    ctx.explorer.clear_session_data()
    ctx.edit.update()

    expect_session_rejected(page, ctx.edit.unauthenticated_error_toast)

    _login_again(ctx, credentials)
    _expect_in_tree(ctx, ctx.name)
    _expect_not_in_tree(ctx, td.SESSION_CLEARED_NEW)



def test_TC_EDIT_NETWORK_071_update_with_expired_session(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.EXPIRED_SESSION_ORIGINAL, details=td.DETAILS_ORIGINAL)

    ctx.edit.fill_network_name(td.EXPIRED_SESSION_NEW)

    # Invalidate the token: keep the cookies but replace their values.
    expire_session_cookies(page)

    ctx.edit.update()

    expect_session_rejected(page, ctx.edit.unauthenticated_error_toast)

    page.context.clear_cookies()
    _login_again(ctx, credentials)
    _expect_in_tree(ctx, ctx.name)
    _expect_not_in_tree(ctx, td.EXPIRED_SESSION_NEW)



def test_TC_EDIT_NETWORK_072_page_refresh_discards_unsaved_changes(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.REFRESH_ORIGINAL, details=td.DETAILS_ORIGINAL)

    ctx.edit.fill_network_name(td.REFRESH_NEW)
    _reload_coverage(ctx)

    _expect_in_tree(ctx, ctx.name)
    _expect_not_in_tree(ctx, td.REFRESH_NEW)
    _assert_details_modal(ctx, ctx.name)



@pytest.mark.skip(
    reason="Sheet 073 (Not Executed): needs a second session that DELETES the "
    "network - no delete flow/endpoint to automate yet. Expected message: "
    "'Network not found.' and no new network created."
)
def test_TC_EDIT_NETWORK_073_network_deleted_or_modified_while_editing(
    page: Page, credentials: tuple[str, str]
):
    pass



def test_TC_EDIT_NETWORK_074_concurrent_edit_by_two_users(
    page: Page, browser, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.CONCURRENT_ORIGINAL, details=td.DETAILS_ORIGINAL)
    name_a = unique(td.CONCURRENT_NAME_A)
    name_b = unique(td.CONCURRENT_NAME_B)

    context_b, page_b, tree_b, modal_b, edit_b = _second_session(browser, credentials)
    try:
        # User B opens Edit Network for the same network.
        tree_b.open_for_network(ctx.region, ctx.name)
        modal_b.click_edit()
        edit_b.verify_modal_open()

        # User A saves first, then User B saves.
        _edit_and_save(ctx, name=name_a)

        edit_b.fill_network_name(name_b)
        edit_b.update()
        try:
            edit_b.verify_modal_closed()
            b_saved = True      # latest save wins
        except AssertionError:
            b_saved = False     # conflict / error shown to User B

        # Either 'Edited By B' wins, or B was rejected and 'Edited By A' stays.
        expected, other = (name_b, name_a) if b_saved else (name_a, name_b)

        # Refresh both sessions: same final name everywhere, no corruption.
        for session_page, session_tree, explorer in (
            (page, ctx.tree, ctx.explorer),
            (page_b, tree_b, NetworkExplorerPage(page_b)),
        ):
            session_page.reload(wait_until="domcontentloaded")
            explorer.verify_page_loaded()
            explorer.open_coverage_panel()
            explorer.verify_coverage_panel_open()

            expect(session_tree.region_rows(ctx.region).first).to_be_visible(timeout=15000)
            region_id = session_tree.get_region_id(ctx.region)
            assert region_id == ctx.region_id, (
                f"Region ID changed in concurrent session. "
                f"Expected {ctx.region_id}, got {region_id}"
            )
            session_tree.expand_region(ctx.region)

            expect(session_tree.network_rows(region_id, expected).first).to_be_visible(
                timeout=15000
            )
            expect(session_tree.network_rows(region_id, expected)).to_have_count(1)
            expect(session_tree.network_rows(region_id, other)).to_have_count(0)
    finally:
        context_b.close()


# ===========================================================================
# Hierarchy verification (075 - 084)
# ===========================================================================
def test_TC_EDIT_NETWORK_075_hierarchy_reflects_update_immediately(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page, credentials, td.HIERARCHY_UPDATE_ORIGINAL, details=td.DETAILS_ORIGINAL
    )
    new_name = unique(td.HIERARCHY_UPDATE_NEW)

    _edit_and_save(ctx, name=new_name, details=td.HIERARCHY_UPDATE_DETAILS)


    new_row = ctx.tree.network_rows(ctx.region_id, new_name).first
    for _ in range(20):
        ctx.tree.expand_region(ctx.region)
        if new_row.is_visible():
            break
        page.wait_for_timeout(500)

    expect(new_row).to_be_visible(timeout=1000)
    expect(ctx.tree.network_rows(ctx.region_id, ctx.name)).to_have_count(0)
    _assert_details_modal(ctx, new_name)


def test_TC_EDIT_NETWORK_076_hierarchy_persists_after_refresh(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.REFRESH_PERSIST_ORIGINAL)
    new_name = unique(td.REFRESH_PERSIST_NEW)

    _edit_and_save(ctx, name=new_name)
    _reload_coverage(ctx)

    _expect_in_tree(ctx, new_name)
    _expect_not_in_tree(ctx, ctx.name)



def test_TC_EDIT_NETWORK_077_network_id_and_parent_region_unchanged(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.ID_UNCHANGED_ORIGINAL)
    new_name = unique(td.ID_UNCHANGED_NEW)

    _edit_and_save(ctx, name=new_name)

    _expect_in_tree(ctx, new_name)
    assert ctx.tree.get_network_id(ctx.region_id, new_name) == ctx.network_id
    _expect_one_in_tree(ctx, new_name)
    _expect_not_in_tree(ctx, ctx.name)



def test_TC_EDIT_NETWORK_078_old_name_removed_from_hierarchy(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.OLD_REMOVED_ORIGINAL)
    new_name = unique(td.OLD_REMOVED_NEW)

    _edit_and_save(ctx, name=new_name)

    _expect_in_tree(ctx, new_name)
    _expect_not_in_tree(ctx, ctx.name)
    expect(page.get_by_text(ctx.name)).to_have_count(0)



def test_TC_EDIT_NETWORK_079_other_networks_unaffected(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(
        page,
        credentials,
        td.ISOLATION_ORIGINAL,
        others=(NetSpec(td.ISOLATION_OTHER, details=td.ISOLATION_OTHER_DETAILS),),
    )
    new_name = unique(td.ISOLATION_NEW)
    rows_before = set(_network_row_texts(page))

    _edit_and_save(ctx, name=new_name)
    _expect_in_tree(ctx, new_name)   # reloads (and re-expands the region) if the tree is stale
    rows_after = set(_network_row_texts(page))

    assert len(rows_before - rows_after) == 1, "More than one row disappeared"
    assert len(rows_after - rows_before) == 1, "More than one row appeared"
    assert any(new_name in row for row in rows_after - rows_before)
    _expect_in_tree(ctx, ctx.others[0])

    # The other network keeps its details, status and polygon.
    _assert_edit_values(
        ctx, ctx.others[0], details=td.ISOLATION_OTHER_DETAILS, active=True,
        vertices=td.POLYGON_VERTEX_COUNT,
    )



def test_TC_EDIT_NETWORK_080_long_name_displays_properly(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.LONG_DISPLAY_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = padded_name(td.LONG_DISPLAY_BASE, td.LONG_DISPLAY_LENGTH)
    assert len(new_name) == td.LONG_DISPLAY_LENGTH

    _edit_and_save(ctx, name=new_name)

    _expect_in_tree(ctx, new_name)
    assert not page.evaluate(
        "() => document.documentElement.scrollWidth > document.documentElement.clientWidth"
    ), "Long name caused horizontal overflow"
    _open_details(ctx, new_name)
    expect(ctx.modal.label_value(new_name)).to_be_visible()   # complete name in details



def test_TC_EDIT_NETWORK_081_special_characters_rendered_as_text(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.SPECIAL_DISPLAY_ORIGINAL, details=td.DETAILS_ORIGINAL)
    new_name = unique(td.SPECIAL_DISPLAY_NEW)

    _edit_and_save(ctx, name=new_name)

    _expect_in_tree(ctx, new_name)
    expect(ctx.tree.network_rows(ctx.region_id, new_name).first).not_to_contain_text("&amp;")



def test_TC_EDIT_NETWORK_082_updated_name_visible_to_other_users(
    page: Page, browser, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.OTHER_USER_ORIGINAL)
    new_name = unique(td.OTHER_USER_NEW)
    _edit_and_save(ctx, name=new_name)

    context_b, page_b, tree_b, _, _ = _second_session(browser, credentials)
    try:
        expect(tree_b.region_rows(ctx.region).first).to_be_visible(timeout=15000)
        region_id = tree_b.get_region_id(ctx.region)
        assert region_id == ctx.region_id, (
            f"Region ID differs between sessions: {ctx.region_id} != {region_id}"
        )
        tree_b.expand_region(ctx.region)
        expect(tree_b.network_rows(region_id, new_name).first).to_be_visible(timeout=15000)
        expect(tree_b.network_rows(region_id, ctx.name)).to_have_count(0)
    finally:
        context_b.close()



def test_TC_EDIT_NETWORK_083_updated_name_persists_after_logout_login(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.LOGOUT_LOGIN_ORIGINAL)
    new_name = unique(td.LOGOUT_LOGIN_NEW)
    _edit_and_save(ctx, name=new_name)
    _close_details(ctx)

    nav_bar = NavBar(page)
    nav_bar.open_account_menu()
    nav_bar.click_sign_out()
    expect(page).to_have_url(Config.LOGIN_URL, timeout=15000)

    _login_again(ctx, credentials)

    _expect_in_tree(ctx, new_name)
    _expect_not_in_tree(ctx, ctx.name)



def test_TC_EDIT_NETWORK_084_old_name_can_be_reused_after_rename(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.OLD_REUSE_ORIGINAL)
    old_name = ctx.name
    new_name = unique(td.OLD_REUSE_NEW)
    _edit_and_save(ctx, name=new_name)
    _close_details(ctx)

    add_network = AddNetworkModal(page)
    ctx.tree.open_add_network(ctx.region)
    add_network.verify_modal_open()
    add_network.fill_network_name(old_name)
    add_network.draw_coverage_polygon(td.POLYGON_POINTS)
    add_network.submit()
    add_network.verify_modal_closed()

    _reload_coverage(ctx)
    _expect_in_tree(ctx, old_name)
    _expect_in_tree(ctx, new_name)
    assert (
        ctx.tree.get_network_id(ctx.region_id, old_name)
        != ctx.tree.get_network_id(ctx.region_id, new_name)
    ), "Both networks must have different IDs"


# ===========================================================================
# Network Details verification (085 - 089)
# ===========================================================================

def test_TC_EDIT_NETWORK_085_network_details_shows_updated_name(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DETAILS_NAME_ORIGINAL)
    new_name = unique(td.DETAILS_NAME_NEW)

    _edit_and_save(ctx, name=new_name)
    _assert_details_modal(ctx, new_name)

    expect(ctx.modal.label_value(ctx.name)).to_have_count(0)



def test_TC_EDIT_NETWORK_086_network_id_unchanged_in_details(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DETAILS_ID_ORIGINAL)
    new_name = unique(td.DETAILS_ID_NEW)

    _edit_and_save(ctx, name=new_name)
    _open_details(ctx, new_name)

    expect(ctx.modal.id_value(ctx.network_id)).to_be_visible()



def test_TC_EDIT_NETWORK_087_path_updated_in_details(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DETAILS_PATH_ORIGINAL)
    new_name = unique(td.DETAILS_PATH_NEW)

    _edit_and_save(ctx, name=new_name)
    _open_details(ctx, new_name)

    expect(
        ctx.modal.path_text(ctx.region_id, ctx.region, ctx.network_id, new_name)
    ).to_be_visible()
    expect(
        ctx.modal.path_text(ctx.region_id, ctx.region, ctx.network_id, ctx.name)
    ).to_have_count(0)


@known_bug("Sheet 088 FAIL: saved Details text is not displayed in Network Details")

def test_TC_EDIT_NETWORK_088_details_text_shown_in_network_details(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.DETAILS_TEXT_ORIGINAL)

    _edit_and_save(ctx, details=td.DETAILS_TEXT_NEW)
    _open_details(ctx, ctx.name)

    expect(page.get_by_text(td.DETAILS_TEXT_NEW, exact=True)).to_be_visible()


@known_bug(
    "Sheet 089 FAIL: Status badge does not switch to Inactive after saving "
    "Active unchecked"
)

def test_TC_EDIT_NETWORK_089_status_badge_matches_saved_active_state(
    page: Page, credentials: tuple[str, str]
):
    ctx = _prepare(page, credentials, td.STATUS_BADGE_ORIGINAL, details=td.DETAILS_ORIGINAL)

    _edit_and_save(ctx, active=False)
    _open_details(ctx, ctx.name)
    expect(ctx.modal.status_badge(td.STATUS_INACTIVE)).to_be_visible()

    ctx.modal.click_edit()
    ctx.edit.verify_modal_open()
    _edit_and_save(ctx, active=True)
    _open_details(ctx, ctx.name)
    expect(ctx.modal.status_badge(td.STATUS_ACTIVE)).to_be_visible()