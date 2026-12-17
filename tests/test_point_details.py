"""
Network Explorer - Point Details (TC_POINTDETAILS_001 .. 066) - follows the test case sheet.

* Region "Region-Point_Details_Test", network "Network-Point_Details_Test", row
  "Row-Point_Details_Test" and every point are created ONLY if missing; each
  point is found again by the map position it was created at.
* Delete cases (TC_031, 032, 033, 040, 041) are skipped, and so is TC_014: a point
  without a network is not drawn on the map, so it cannot be opened from a marker.
* TC_057 compares the Isolated points counters as a relation (Linked + Unlinked =
  total, Linked = cabinets, Unlinked >= 32 per cabinet) because the shared
  network also holds the other test points.
* TC_045 opens the point first and then narrows the window: after a resize the
  marker is no longer at (60%, 40%).
"""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from flows.point_details_flow import (
    DetailsCtx,
    chamber_names,
    isolated_counts,
    marker_at,
    open_cabinet_details,
    open_point_details,
    open_stack_popup,
    prepare_details_ctx,
    read_stack,
    set_category,
    wait_for_marker_gone,
)
from flows.point_flow import (
    close_stack_popup,
    watch_dialogs,
)
from test_data import point_details_test_data as td
from utils.session import LOGIN_URL_PATTERN

pytestmark = [pytest.mark.point_details, pytest.mark.timeout(300)]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _open(page, credentials, spec: td.PointSpec, *others: td.PointSpec) -> DetailsCtx:
    """Ensure `spec` (+ `others`) exist and open Point Details from the map marker."""
    ctx = prepare_details_ctx(page, credentials, spec, *others)
    open_point_details(ctx, spec)
    return ctx


def _open_cabinet(page, credentials, *others: td.PointSpec) -> tuple[DetailsCtx, str]:
    """Ensure the cabinet exists and open its Point Details; returns its system name."""
    ctx = prepare_details_ctx(page, credentials, td.CABINET, *others)
    return ctx, open_cabinet_details(ctx, td.CABINET)


def _reopen(ctx: DetailsCtx, spec: td.PointSpec) -> None:
    """Close Point Details if it is still open, then open it again from the marker."""
    if ctx.point.all_headings.count():
        ctx.point.close_via_x()
        ctx.point.verify_modal_closed()
    open_point_details(ctx, spec)


def _verify_values(d, *, type_label: str, landmark: str = td.EM_DASH, status: str = td.STATUS_ACTIVE):
    expect(d.type_value).to_have_text(type_label)
    expect(d.landmark_value).to_have_text(landmark)
    expect(d.associated_network_value).to_have_text(td.NETWORK_NAME)
    expect(d.status_value).to_have_text(status)


def _verify_full_details(d, spec: td.PointSpec, *, add_to_row_icon: bool) -> None:
    """Every field and section of a point that is not linked to a row (TC_049 .. 053)."""
    point_id = d.verify_point_id_format()
    d.verify_point_title(spec.name, point_id)
    _verify_values(
        d, type_label=td.TYPE_LABEL[spec.type_code], landmark=spec.landmark or td.EM_DASH
    )
    expect(d.linked_rows_value).to_contain_text(td.EM_DASH)
    expect(d.add_to_row_button).to_have_count(1 if add_to_row_icon else 0)
    assert d.status_badge_hue() == "green"
    d.verify_location_map_visible()
    d.verify_empty_connections()
    for button in (d.add_pipe_button, d.add_fiber_button, d.add_network_device_button):
        expect(button).to_be_visible()
    expect(d.footer_note).to_be_visible()


# ===========================================================================
# TC_001 - TC_006  Header, summary bar, Type
# ===========================================================================
def test_TC_POINTDETAILS_001_modal_opens_from_marker(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.verify_modal_open()
    d.verify_overlay_dims_page()
    expect(d.modal_heading).to_have_text(
        re.compile(rf"^{re.escape(td.HEADER_PREFIX + td.CHAMBER.name)} \({td.POINT_ID_PATTERN}\)$")
    )


def test_TC_POINTDETAILS_002_header_name_and_id(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    point_id = d.verify_point_id_format()
    expect(d.modal_heading).to_have_text(f"{td.HEADER_PREFIX}{td.CHAMBER.name} ({point_id})")
    d.verify_header_title_position()
    d.verify_header_actions_visible()
    d.verify_header_icon_order()
    expect(d.point_summary(td.CHAMBER.name, point_id)).to_be_visible()


def test_TC_POINTDETAILS_003_header_matches_clicked_point(page, credentials):
    ctx = prepare_details_ctx(page, credentials, td.CHAMBER, td.RMU)
    open_point_details(ctx, td.RMU)
    d = ctx.point
    d.verify_point_title(td.RMU.name, d.point_id_from_header())
    expect(d.type_value).to_have_text(td.TYPE_LABEL[td.TYPE_RMU])
    expect(d.modal_container).not_to_contain_text(td.CHAMBER.name)


def test_TC_POINTDETAILS_004_summary_bar_name_and_id(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    point_id = d.point_id_from_header()
    expect(d.point_summary(td.CHAMBER.name, point_id)).to_be_visible()
    family = d.id_font_family(point_id)
    assert re.search(r"mono|courier|consolas|menlo", family, re.I), (
        f"ID is not in a monospaced font: {family}"
    )


def test_TC_POINTDETAILS_005_type_chamber(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    expect(d.type_value).to_have_text(td.CHAMBER_TYPE_LABEL)


def test_TC_POINTDETAILS_006_type_for_each_point_type(page, credentials):
    ctx = prepare_details_ctx(page, credentials, *td.ALL_TYPES_ORDER)
    d = ctx.point
    for spec in td.ALL_TYPES_ORDER:
        if spec is td.CABINET:
            open_cabinet_details(ctx, spec)
        else:
            open_point_details(ctx, spec)
        expect(d.type_value).to_have_text(td.TYPE_LABEL[spec.type_code])
        d.close_via_x()
        d.verify_modal_closed()


# ===========================================================================
# TC_007 - TC_016  Landmark, Linked row(s), Associated network, Status
# ===========================================================================
def test_TC_POINTDETAILS_007_landmark_dash_when_blank(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    expect(d.landmark_value).to_have_text(td.EM_DASH)
    expect(d.landmark_value).not_to_contain_text(re.compile(r"null|undefined", re.I))


def test_TC_POINTDETAILS_008_landmark_text_shown(page, credentials):
    d = _open(page, credentials, td.POP).point
    expect(d.landmark_value).to_have_text(td.POP.landmark)


def test_TC_POINTDETAILS_009_linked_rows_dash_when_unlinked(page, credentials):
    ctx = _open(page, credentials, td.CHAMBER)
    d = ctx.point
    expect(d.linked_rows_value).to_contain_text(td.EM_DASH)
    d.close_via_x()
    d.verify_modal_closed()

    # Unlinked (C2): shown with Unlinked only, hidden with Linked only
    set_category(page, "Linked", False)
    assert marker_at(page, td.CHAMBER.pos), "Unlinked point is not shown under Unlinked (C2)"
    set_category(page, "Linked", True)
    set_category(page, "Unlinked", False)
    wait_for_marker_gone(page, td.CHAMBER.pos)


def test_TC_POINTDETAILS_010_add_to_row_icon_visible(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    expect(d.add_to_row_button).to_be_visible()
    expect(d.add_to_row_button).to_be_enabled()


def test_TC_POINTDETAILS_011_add_to_row_tooltip(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.add_to_row_button.hover()
    page.wait_for_timeout(1000)
    tooltip = page.get_by_role("tooltip").filter(has_text=td.ADD_TO_ROW_TOOLTIP)
    if tooltip.count():
        expect(tooltip).to_be_visible()
    else:  # native browser tooltip: it comes from the title attribute
        expect(d.add_to_row_button).to_have_attribute("title", td.ADD_TO_ROW_TOOLTIP)


def test_TC_POINTDETAILS_012_add_to_row_opens_manage_row_placement(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.add_to_row_button.click()
    expect(d.manage_row_dialog).to_be_visible()


def test_TC_POINTDETAILS_013_associated_network_name(page, credentials):
    ctx = _open(page, credentials, td.CHAMBER)
    d = ctx.point
    expect(d.associated_network_value).to_have_text(td.NETWORK_NAME)
    expect(d.associated_network_value).not_to_contain_text(ctx.network_id)


@pytest.mark.skip(
    reason="A point without a network is not drawn on the map (isolated points follow the "
    "selected network), so Point Details cannot be opened from its marker"
)
def test_TC_POINTDETAILS_014_associated_network_dash_without_network():
    pass


def test_TC_POINTDETAILS_015_status_active(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    expect(d.status_value).to_have_text(td.STATUS_ACTIVE)
    assert d.status_badge_hue() == "green"


def test_TC_POINTDETAILS_016_status_inactive(page, credentials):
    d = _open(page, credentials, td.CHAMBER_INACTIVE).point
    expect(d.status_value).to_have_text(td.STATUS_INACTIVE)
    assert d.status_badge_hue() != "green", "Inactive badge looks like the green Active badge"


# ===========================================================================
# TC_017 - TC_024  Connected points, Pipes, Fiber cables, Devices, footer
# ===========================================================================
def test_TC_POINTDETAILS_017_connected_points_empty_state(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    expect(d.no_connected_points_message).to_be_visible()
    assert d.accent_hue(d.connected_points_section) == td.ACCENT_CONNECTED


def test_TC_POINTDETAILS_018_pipes_empty_state(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.verify_empty_columns(d.pipes_scope)
    assert d.accent_hue(d.pipes_section) == td.ACCENT_PIPES


def test_TC_POINTDETAILS_019_pipes_plus_icon(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.verify_plus_at_right_end(d.add_pipe_button, d.pipes_section)


def test_TC_POINTDETAILS_020_fiber_cables_empty_state(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.verify_empty_columns(d.fiber_cables_scope)
    assert d.accent_hue(d.fiber_cables_section) == td.ACCENT_FIBER


def test_TC_POINTDETAILS_021_fiber_cables_plus_icon(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.verify_plus_at_right_end(d.add_fiber_button, d.fiber_cables_section)


def test_TC_POINTDETAILS_022_network_devices_empty_state(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    expect(d.network_devices_scope.get_by_text(td.NONE_TEXT, exact=True)).to_have_count(1)
    assert d.accent_hue(d.network_devices_section) == td.ACCENT_DEVICES


def test_TC_POINTDETAILS_023_network_devices_plus_icon(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.verify_plus_at_right_end(d.add_network_device_button, d.network_devices_section)


def test_TC_POINTDETAILS_024_footer_note(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.footer_note.scroll_into_view_if_needed()
    expect(d.footer_note).to_have_text(d.FOOTER_NOTE)


# ===========================================================================
# TC_025 - TC_030  Thumbnail and header actions
# ===========================================================================
def test_TC_POINTDETAILS_025_map_thumbnail_shows_point(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.verify_location_map_visible()
    expect(d.location_map.locator("img.leaflet-tile").first).to_be_attached()
    box, marker = d.location_map.bounding_box(), d.location_marker.first.bounding_box()
    assert abs((marker["x"] + marker["width"] / 2) - (box["x"] + box["width"] / 2)) < box["width"] * 0.2, (
        "Thumbnail marker is not horizontally centred"
    )
    assert abs((marker["y"] + marker["height"] / 2) - (box["y"] + box["height"] / 2)) < box["height"] * 0.35, (
        "Thumbnail marker is not vertically centred"
    )


def test_TC_POINTDETAILS_026_close_via_x(page, credentials):
    ctx = _open(page, credentials, td.CHAMBER)
    ctx.point.close_via_x()
    ctx.point.verify_modal_closed()
    ctx.explorer.verify_page_loaded()
    assert marker_at(page, td.CHAMBER.pos), "Marker moved or disappeared after closing"


def test_TC_POINTDETAILS_027_escape_closes(page, credentials):
    ctx = _open(page, credentials, td.CHAMBER)
    ctx.point.close_with_escape()
    ctx.point.verify_modal_closed()
    ctx.explorer.verify_page_loaded()
    assert marker_at(page, td.CHAMBER.pos), "Marker moved or disappeared after Escape"


def test_TC_POINTDETAILS_028_help_icon(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    pages_before = len(page.context.pages)
    text_before = page.locator("body").inner_text()
    d.help_button.click()
    page.wait_for_timeout(500)
    assert (
        d.help_tooltip.count()
        or len(page.context.pages) > pages_before
        or page.locator("body").inner_text() != text_before
    ), "Help icon did nothing"
    expect(page.get_by_role("alert")).to_have_count(0)
    expect(d.modal_heading).to_be_visible()  # modal stays usable
    expect(d.header_close_button).to_be_enabled()


def test_TC_POINTDETAILS_029_link_icon_opens_core_port_mapping(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.core_port_mapping_button.click()
    expect(d.core_port_mapping_dialog).to_be_visible()
    expect(d.core_port_mapping_dialog).to_contain_text(td.CHAMBER.name)


def test_TC_POINTDETAILS_030_edit_icon_opens_prefilled_form(page, credentials):
    ctx = _open(page, credentials, td.CHAMBER)
    d = ctx.point
    d.open_edit_form()
    expect(d.edit_point_name_input).to_have_value(td.CHAMBER.name)
    expect(d.edit_point_type_select.locator("option:checked")).to_have_text(td.CHAMBER_TYPE_LABEL)
    expect(d.edit_point_network_select.locator("option:checked")).to_have_text(
        re.compile(rf"{re.escape(ctx.network_id)}\s*[-·]\s*{re.escape(td.NETWORK_NAME)}")
    )
    expect(d.edit_point_landmark_input).to_have_value("")
    expect(d.edit_point_active_checkbox).to_be_checked()


# ===========================================================================
# TC_031 - TC_033, TC_040, TC_041  Delete cases (not automated)
# ===========================================================================
@pytest.mark.skip(reason="Delete case, not automated (TC_031)")
def test_TC_POINTDETAILS_031_delete_icon_requires_confirmation():
    pass


@pytest.mark.skip(reason="Delete case, not automated (TC_032)")
def test_TC_POINTDETAILS_032_cancel_delete_keeps_point():
    pass


@pytest.mark.skip(reason="Delete case, not automated (TC_033)")
def test_TC_POINTDETAILS_033_confirm_delete_removes_point():
    pass


@pytest.mark.skip(reason="Delete case needing a second session, not automated (TC_040)")
def test_TC_POINTDETAILS_040_network_deleted_elsewhere():
    pass


@pytest.mark.skip(reason="Delete case needing a second session, not automated (TC_041)")
def test_TC_POINTDETAILS_041_point_deleted_by_other_session():
    pass


# ===========================================================================
# TC_034 - TC_039  Styling, payloads, long values, read-only, edit, switching
# ===========================================================================
def test_TC_POINTDETAILS_034_labels_distinct_from_values(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    pairs = (
        ("Type", d.type_label, d.type_value, True),
        ("Landmark", d.landmark_label, d.landmark_value, False),
        ("Linked row(s)", d.linked_rows_label, d.linked_rows_value, False),
        ("Associated network", d.associated_network_label, d.associated_network_value, True),
        ("Status", d.status_label, d.status_value, False),
    )
    for name, label, value, strict in pairs:
        d.verify_label_distinct_from_value(label, value, name, strict=strict)


def test_TC_POINTDETAILS_035_script_payload_rendered_as_text(page, credentials):
    dialogs = watch_dialogs(page)
    d = _open(page, credentials, td.CHAMBER_SCRIPT).point
    point_id = d.point_id_from_header()
    expect(d.modal_heading).to_have_text(f"{td.HEADER_PREFIX}{td.SCRIPT_TAG_PAYLOAD} ({point_id})")
    expect(d.point_summary(td.SCRIPT_TAG_PAYLOAD, point_id)).to_be_visible()
    expect(page.locator("script", has_text="alert(1)")).to_have_count(0)
    assert not dialogs, f"Script payload was executed: {dialogs}"
    d.verify_details_visible()


def test_TC_POINTDETAILS_036_long_name_and_landmark_keep_layout(page, credentials):
    d = _open(page, credentials, td.CHAMBER_LONG).point
    assert d.point_name_from_header() == td.CHAMBER_LONG.name
    for name, locator in (
        ("Header", d.modal_heading),
        ("Summary bar", d.point_summary_bar),
        ("Landmark", d.landmark_value),
    ):
        d.assert_inside_modal(locator, name)
    expect(d.landmark_value).to_contain_text(td.CHAMBER_LONG.landmark[:20])
    d.verify_header_actions_visible()
    d.verify_details_visible()
    d.assert_modal_inside_viewport()


def test_TC_POINTDETAILS_037_fields_are_read_only(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    values = (d.type_value, d.landmark_value, d.associated_network_value, d.status_value)
    before = [d.field_text(v) for v in values]
    for value in values:
        value.click()
        page.keyboard.type(td.TYPED_TEXT)
    d.landmark_value.click()
    page.keyboard.press("Backspace")
    page.keyboard.press("Control+V")
    d.verify_modal_has_no_editable_fields()
    assert [d.field_text(v) for v in values] == before, "A field value changed"


def test_TC_POINTDETAILS_038_details_reflect_edit(page, credentials):
    ctx = _open(page, credentials, td.CHAMBER_EDIT)
    d = ctx.point
    expect(d.landmark_value).to_have_text(td.EM_DASH)
    expect(d.status_value).to_have_text(td.STATUS_ACTIVE)
    changed = False
    try:
        d.edit_and_save(landmark=td.EDIT_LANDMARK, active=False)
        changed = True
        _reopen(ctx, td.CHAMBER_EDIT)
        expect(d.landmark_value).to_have_text(td.EDIT_LANDMARK)
        expect(d.status_value).to_have_text(td.STATUS_INACTIVE)
    finally:
        if changed:  # put the shared point back so the case can run again
            _reopen(ctx, td.CHAMBER_EDIT)
            d.edit_and_save(landmark="", active=True)


def test_TC_POINTDETAILS_039_switching_points_keeps_no_old_data(page, credentials):
    ctx = prepare_details_ctx(page, credentials, td.CHAMBER, td.POP)
    d = ctx.point
    open_point_details(ctx, td.CHAMBER)
    expect(d.type_value).to_have_text(td.CHAMBER_TYPE_LABEL)
    d.close_via_x()
    d.verify_modal_closed()

    open_point_details(ctx, td.POP)
    d.verify_point_title(td.POP.name, d.point_id_from_header())
    _verify_values(d, type_label=td.TYPE_LABEL[td.TYPE_POP], landmark=td.POP.landmark)
    expect(d.modal_container).not_to_contain_text(td.CHAMBER.name)


# ===========================================================================
# TC_042 - TC_048  Session, keyboard, viewport, linked rows, backdrop, SQL
# ===========================================================================
def test_TC_POINTDETAILS_042_session_cleared_while_open(page, credentials):
    ctx = _open(page, credentials, td.CHAMBER)
    ctx.explorer.clear_session_data()
    ctx.point.click_edit()
    for _ in range(16):  # up to ~8 s for a redirect to Login or the session message
        if re.search(r"/login", page.url or "") or ctx.point.unauthenticated_message.count():
            return
        page.wait_for_timeout(500)
    page.reload(wait_until="domcontentloaded")
    expect(page).to_have_url(LOGIN_URL_PATTERN, timeout=15000)


def test_TC_POINTDETAILS_043_keyboard_accessible(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.modal_heading.click()
    order = d.tab_through(td.TAB_PRESSES_FOR_ORDER)
    assert order == list(d.tab_stops), f"Focus order was {order}"
    d.close_with_enter()
    d.verify_modal_closed()


def test_TC_POINTDETAILS_044_focus_trapped_in_modal(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.modal_heading.click()
    for _ in range(td.TAB_PRESSES_TO_LAST_CONTROL):
        page.keyboard.press("Tab")
        assert d.focus_inside_modal(), "Focus left the Point Details modal"
        if d.is_focused(d.add_network_device_button):
            break
    else:
        pytest.fail("The last '+' icon never received focus")

    returned_to_header = False
    for _ in range(td.TAB_PRESSES_PAST_LAST):
        page.keyboard.press("Tab")
        assert d.focus_inside_modal(), "Focus moved to the page behind the modal"
        returned_to_header |= any(d.is_focused(b) for b in d.header_action_buttons)
    assert returned_to_header, "Focus did not cycle back to the first controls"


def test_TC_POINTDETAILS_045_narrow_viewport(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.set_viewport(td.NARROW_VIEWPORT)
    d.verify_details_visible()
    d.verify_header_actions_visible()
    d.assert_modal_inside_viewport()
    parts = [
        ("Type", d.type_label), ("Landmark", d.landmark_label),
        ("Linked row(s)", d.linked_rows_label),
        ("Associated network", d.associated_network_label), ("Status", d.status_label),
        ("Map thumbnail", d.location_map),
        ("Connected points", d.connected_points_section), ("Pipes", d.pipes_section),
        ("Fiber cables", d.fiber_cables_section),
        ("Network Devices & Equipment", d.network_devices_section),
        ("Footer note", d.footer_note),
    ]
    for name, locator in parts:
        d.assert_inside_viewport(locator, name)
    d.assert_no_overlap(parts)


def test_TC_POINTDETAILS_046_linked_and_unlinked_points(page, credentials):
    ctx = prepare_details_ctx(page, credentials, td.CABINET, td.CHAMBER)
    d = ctx.point
    open_cabinet_details(ctx, td.CABINET)
    expect(d.linked_row(td.ROW_NAME)).to_be_visible()
    expect(d.linked_rows_value).not_to_contain_text(td.EM_DASH)
    link_style = d.text_style(d.linked_row(td.ROW_NAME))
    assert link_style["b"] > link_style["r"], "Row name is not shown as a blue link"
    d.close_via_x()
    d.verify_modal_closed()

    open_point_details(ctx, td.CHAMBER)
    expect(d.linked_rows_value).to_contain_text(td.EM_DASH)
    expect(d.add_to_row_button).to_be_visible()


def test_TC_POINTDETAILS_047_backdrop_click_closes_single_modal(page, credentials):
    ctx = _open(page, credentials, td.CHAMBER, td.RMU)
    d = ctx.point
    expect(d.all_headings).to_have_count(1)
    page.mouse.click(5, 5)
    for _ in range(5):
        assert d.all_headings.count() <= 1, "More than one Point Details modal is shown"
        page.wait_for_timeout(100)
    d.verify_modal_closed()


def test_TC_POINTDETAILS_048_sql_landmark_rendered_as_text(page, credentials):
    d = _open(page, credentials, td.CHAMBER_SQL_LANDMARK).point
    expect(d.landmark_value).to_have_text(td.SQL_QUOTE_PAYLOAD)
    d.verify_point_title(td.CHAMBER_SQL_LANDMARK.name, d.point_id_from_header())
    d.verify_details_visible()
    expect(page.get_by_role("alert")).to_have_count(0)


# ===========================================================================
# TC_049 - TC_054  Full details per point type
# ===========================================================================
def test_TC_POINTDETAILS_049_details_chamber(page, credentials):
    _verify_full_details(_open(page, credentials, td.CHAMBER).point, td.CHAMBER, add_to_row_icon=True)


def test_TC_POINTDETAILS_050_details_rmu(page, credentials):
    _verify_full_details(_open(page, credentials, td.RMU).point, td.RMU, add_to_row_icon=False)


def test_TC_POINTDETAILS_051_details_pole(page, credentials):
    _verify_full_details(_open(page, credentials, td.POLE).point, td.POLE, add_to_row_icon=False)


def test_TC_POINTDETAILS_052_details_household(page, credentials):
    _verify_full_details(
        _open(page, credentials, td.HOUSEHOLD).point, td.HOUSEHOLD, add_to_row_icon=False
    )


def test_TC_POINTDETAILS_053_details_pop(page, credentials):
    # A POP shows its landmark and no "+" icon next to Linked row(s).
    _verify_full_details(_open(page, credentials, td.POP).point, td.POP, add_to_row_icon=False)


def test_TC_POINTDETAILS_054_details_box_system_name(page, credentials):
    d = _open(page, credentials, td.BOX).point
    name = d.point_name_from_header()
    assert re.fullmatch(td.BOX_NAME_PATTERN, name), f"Box name {name!r} is not BOX-<6 digits>"
    d.verify_point_title(name, d.verify_point_id_format())
    _verify_values(d, type_label=td.TYPE_LABEL[td.TYPE_BOX])
    expect(d.linked_rows_value).to_contain_text(td.EM_DASH)
    d.verify_details_visible()


# ===========================================================================
# TC_055 - TC_064  Cabinet and its chambers
# ===========================================================================
def test_TC_POINTDETAILS_055_details_cabinet(page, credentials):
    ctx, cabinet = _open_cabinet(page, credentials)
    d = ctx.point
    assert re.fullmatch(td.CABINET_NAME_PATTERN, cabinet), f"Cabinet name {cabinet!r}"
    d.verify_point_title(cabinet, d.verify_point_id_format())
    _verify_values(d, type_label=td.CABINET_TYPE_LABEL)
    expect(d.linked_row(td.ROW_NAME)).to_be_visible()
    expect(d.linked_rows_value).not_to_contain_text(td.EM_DASH)
    for icon in (d.view_row_points_button, d.reorder_point_button, d.detach_from_rows_button):
        expect(icon).to_be_visible()


def test_TC_POINTDETAILS_056_cabinet_marker_lists_points_at_spot(page, credentials):
    ctx = prepare_details_ctx(page, credentials, td.CABINET)
    popup = open_stack_popup(ctx, td.CABINET)
    total, cabinet, entries = read_stack(popup)
    expect(popup).to_contain_text(f"{td.CABINET_STACK_SIZE} points at this spot")
    assert total == len(entries) == td.CABINET_STACK_SIZE
    assert entries[0] == (cabinet, td.CABINET_TYPE_LABEL)
    for name, kind in entries[1:]:
        assert kind == td.CHAMBER_TYPE_LABEL and re.fullmatch(rf"{cabinet}_CH_\d+", name), (name, kind)
    popup.get_by_text(entries[-1][0], exact=True).scroll_into_view_if_needed()
    close_stack_popup(popup)


def test_TC_POINTDETAILS_057_isolated_point_counters(page, credentials):
    prepare_details_ctx(page, credentials, td.CABINET)
    cabinets = sum(1 for s in (td.CABINET, td.CABINET_SECOND) if marker_at(page, s.pos))

    both, linked_only, unlinked_only = isolated_counts(page)
    assert linked_only >= cabinets, f"Linked (C1) should hold the {cabinets} cabinet(s)"
    assert unlinked_only >= td.CHAMBERS_PER_CABINET * cabinets, "Cabinet chambers are not Unlinked (C2)"
    assert both == linked_only + unlinked_only


def test_TC_POINTDETAILS_058_chambers_section_header(page, credentials):
    ctx, cabinet = _open_cabinet(page, credentials)
    d = ctx.point
    expect(d.chambers_section).to_be_visible()
    expect(d.chamber_badge(cabinet)).to_have_text(
        f"{cabinet} · {td.CHAMBERS_PER_CABINET} / {td.CHAMBERS_PER_CABINET}"
    )
    expect(d.assign_existing_chamber_button).to_be_visible()
    expect(d.add_chamber_button).to_be_visible()


def test_TC_POINTDETAILS_059_chamber_usage_summary(page, credentials):
    ctx, cabinet = _open_cabinet(page, credentials)
    d = ctx.point
    names = chamber_names(cabinet)
    expect(d.chamber_capacity).to_be_visible()
    expect(d.chamber_usage_text(td.CHAMBERS_PER_CABINET, 0, td.CHAMBERS_PER_CABINET)).to_be_visible()
    expect(d.chamber_range(names[0], names[-1])).to_be_visible()


def test_TC_POINTDETAILS_060_chamber_limit_message(page, credentials):
    ctx, cabinet = _open_cabinet(page, credentials)
    expect(ctx.point.cabinet_chamber_limit_message(cabinet)).to_be_visible()


def test_TC_POINTDETAILS_061_add_chamber_disabled_at_limit(page, credentials):
    ctx, cabinet = _open_cabinet(page, credentials)
    d = ctx.point
    expect(d.add_chamber_button).to_be_disabled()
    d.add_chamber_button.click(force=True)
    expect(d.chamber_badge(cabinet)).to_contain_text(
        f"{td.CHAMBERS_PER_CABINET} / {td.CHAMBERS_PER_CABINET}"
    )
    expect(d.chamber_names(cabinet)).to_have_count(td.CHAMBERS_PER_CABINET)


def test_TC_POINTDETAILS_062_chamber_grid(page, credentials):
    ctx, cabinet = _open_cabinet(page, credentials)
    d = ctx.point
    expect(d.linked_chamber_legend).to_be_visible()
    expect(d.empty_slot_legend).to_be_visible()
    assert d.chamber_names(cabinet).all_inner_texts() == chamber_names(cabinet)

    boxes = [d.chamber_names(cabinet).nth(i).bounding_box() for i in range(td.CHAMBERS_PER_GRID_ROW + 1)]
    first_row, next_item = boxes[:-1], boxes[-1]
    assert len({round(b["y"]) for b in first_row}) == 1, "First grid row is not 5 chambers wide"
    assert next_item["y"] > first_row[0]["y"], "Sixth chamber is not on the next grid row"


def test_TC_POINTDETAILS_063_chamber_opens_its_own_details(page, credentials):
    ctx, cabinet = _open_cabinet(page, credentials)
    d = ctx.point
    chamber = chamber_names(cabinet)[0]
    d.chamber_name(chamber).click()
    expect(d.point_title(chamber)).to_be_visible()
    d.verify_point_title(chamber, d.verify_point_id_format())
    _verify_values(d, type_label=td.CHAMBER_TYPE_LABEL)
    expect(d.linked_rows_value).to_contain_text(td.EM_DASH)
    expect(d.chambers_section).to_have_count(0)


def test_TC_POINTDETAILS_064_second_cabinet_next_number(page, credentials):
    ctx = prepare_details_ctx(page, credentials, td.CABINET, td.CABINET_SECOND)
    d = ctx.point
    first = open_cabinet_details(ctx, td.CABINET)
    first_chambers = chamber_names(first)
    expect(d.chamber_range(first_chambers[0], first_chambers[-1])).to_be_visible()
    d.close_via_x()
    d.verify_modal_closed()

    second = open_cabinet_details(ctx, td.CABINET_SECOND)
    number = lambda name: int(re.search(r"\d+", name).group())  # noqa: E731
    assert number(second) > number(first), f"{second} was not numbered after {first}"
    second_chambers = chamber_names(second)
    expect(d.chamber_range(second_chambers[0], second_chambers[-1])).to_be_visible()
    expect(d.chamber_badge(second)).to_contain_text(
        f"{td.CHAMBERS_PER_CABINET} / {td.CHAMBERS_PER_CABINET}"
    )


# ===========================================================================
# TC_065 - TC_066  ID format, order of fields and sections
# ===========================================================================
def test_TC_POINTDETAILS_065_point_id_format(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    point_id = d.point_id_from_header()
    assert re.fullmatch(td.POINT_ID_PATTERN, point_id), f"Point ID {point_id!r}"
    expect(d.point_summary(td.CHAMBER.name, point_id)).to_be_visible()


def test_TC_POINTDETAILS_066_order_of_fields_and_sections(page, credentials):
    d = _open(page, credentials, td.CHAMBER).point
    d.verify_field_order()
    d.verify_section_order()