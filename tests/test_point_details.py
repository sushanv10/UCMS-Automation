"""
Network Explorer - Point Details automation (TC_POINTDETAILS_001 .. 064).

* Region "Region-Point_Details_Test", network "Network-Point_Details_Test",
  row "Row-Point_Details_Test" and all scenario points are created ONLY if they
  do not already exist, and new points are placed at clear map spots via
  `find_clear_position`.
* Delete cases (TC_031, TC_032, TC_033, TC_040, TC_041) and TC_014 (point
  without a network cannot be created/rendered on map) are skipped.
* Known product defects from the sheet (TC_037, TC_055; and TC_028 if help
  fails) assert the real expected behaviour.
"""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from flows.point_details_flow import (
    DetailsCtx,
    chamber_names,
    ensure_second_cabinet,
    ensure_spec_point,
    isolated_counts,
    open_details_at_geo,
    open_point,
    prepare_details_ctx,
    read_stack,
)
from flows.point_flow import (
    close_stack_popup,
    open_stack_popup,
    read_isolated_count,
    show_isolated_points,
    watch_dialogs,
)
from modals.edit_point_details_modal import EditPointModal
from test_data import point_details_test_data as td
from utils.session import expect_session_rejected

pytestmark = [pytest.mark.point_details, pytest.mark.timeout(420)]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _open_standard_chamber(page, credentials) -> tuple[DetailsCtx, str, tuple[float, float]]:
    ctx = prepare_details_ctx(page, credentials)
    name, geo = open_point(ctx, td.CHAMBER)
    return ctx, name, geo


def _verify_empty_point_type(
    page,
    credentials,
    spec: td.PointSpec,
    *,
    expect_add_to_row: bool = False,
    expected_landmark: str = td.EM_DASH,
) -> None:
    ctx = prepare_details_ctx(page, credentials)
    name, _ = open_point(ctx, spec)
    ctx.point.verify_standard_point_details(
        name=name,
        type_label=td.TYPE_LABELS[spec.type_code],
        network_name=td.NETWORK_NAME,
        landmark=expected_landmark,
        expect_add_to_row=expect_add_to_row,
    )


def _assert_button_clickable(button, name: str) -> None:
    expect(button).to_be_visible()
    expect(button).to_be_enabled()
    box = button.bounding_box()
    assert box and box["width"] > 0 and box["height"] > 0, (
        f"{name} button has no clickable box"
    )


# ===========================================================================
# TC_001 - TC_006  Modal display, header, sub-header, Type
# ===========================================================================
def test_TC_POINTDETAILS_001_modal_opens_on_marker_click(page, credentials):
    ctx, name, _ = _open_standard_chamber(page, credentials)
    d = ctx.point
    d.verify_overlay_dims_page()
    d.verify_point_title(name)


def test_TC_POINTDETAILS_002_header_title_icons_and_matching_id(page, credentials):
    ctx, name, _ = _open_standard_chamber(page, credentials)
    d = ctx.point
    d.verify_point_title(name)
    point_id = d.verify_point_id_format()
    weight = d.modal_heading.evaluate("el => getComputedStyle(el).fontWeight")
    assert weight in ("600", "700", "800", "bold"), f"Expected bold heading, got {weight!r}"

    modal_box = d.modal_container.first.bounding_box()
    heading_box = d.modal_heading.bounding_box()
    assert modal_box and heading_box
    assert heading_box["x"] < modal_box["x"] + modal_box["width"] / 2

    d.verify_header_icons_order()
    expect(d.subheader_id).to_have_text(f"({point_id})")


def test_TC_POINTDETAILS_003_modal_matches_clicked_not_nearby_point(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    ensure_spec_point(ctx, td.CHAMBER)
    rmu_name, _ = open_point(ctx, td.RMU)
    d = ctx.point
    d.verify_point_title(rmu_name)
    expect(d.subheader_name).to_have_text(rmu_name)
    expect(d.type_value).to_have_text(td.TYPE_LABELS[td.TYPE_RMU])
    expect(d.modal_container).not_to_contain_text(td.CHAMBER.name)


def test_TC_POINTDETAILS_004_subheader_bar_shows_name_and_monospace_id(page, credentials):
    ctx, name, _ = _open_standard_chamber(page, credentials)
    d = ctx.point
    point_id = d.verify_point_id_format()
    expect(d.subheader_name).to_have_text(name)
    expect(d.subheader_id).to_have_text(f"({point_id})")
    font_family = d.subheader_id.evaluate("el => getComputedStyle(el).fontFamily")
    assert "mono" in font_family.lower() or "monospace" in d.subheader_id.evaluate(
        "el => el.className"
    ).lower(), f"Expected monospaced ID style, got {font_family!r}"


def test_TC_POINTDETAILS_005_type_field_shows_chamber(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    expect(ctx.point.type_value).to_have_text(td.TYPE_LABELS[td.TYPE_CHAMBER])


def test_TC_POINTDETAILS_006_type_field_for_all_seven_types(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    specs_by_type = {
        td.TYPE_CABINET: td.CABINET,
        td.TYPE_CHAMBER: td.CHAMBER,
        td.TYPE_RMU: td.RMU,
        td.TYPE_POLE: td.POLE,
        td.TYPE_BOX: td.BOX,
        td.TYPE_HOUSEHOLD: td.HOUSEHOLD,
        td.TYPE_POP: td.POP,
    }
    prepared: list[tuple[td.PointSpec, str, tuple[float, float]]] = []
    for type_code in td.ALL_POINT_TYPES_ORDER:
        spec = specs_by_type[type_code]
        name, geo = ensure_spec_point(ctx, spec)
        prepared.append((spec, name, geo))

    for spec, name, geo in prepared:
        opened = open_details_at_geo(
            ctx, geo, name=name, prefer_stack=(spec.type_code == td.TYPE_CABINET)
        )
        assert opened == name
        expect(ctx.point.type_value).to_have_text(td.TYPE_LABELS[spec.type_code])
        ctx.point.close_via_x()
        ctx.point.verify_modal_closed()


# ===========================================================================
# TC_007 - TC_016  Landmark, Linked row(s), Associated network, Status
# ===========================================================================
def test_TC_POINTDETAILS_007_landmark_em_dash_when_blank(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    expect(ctx.point.landmark_value).to_have_text(td.EM_DASH)


def test_TC_POINTDETAILS_008_landmark_displays_saved_text(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    open_point(ctx, td.POP)
    expect(ctx.point.landmark_value).to_have_text(td.LANDMARK_RESTAURANT)


def test_TC_POINTDETAILS_009_linked_rows_em_dash_when_unlinked(page, credentials):
    ctx, _, geo = _open_standard_chamber(page, credentials)
    expect(ctx.point.linked_rows_value).to_contain_text(td.EM_DASH)
    ctx.point.close_via_x()
    ctx.point.verify_modal_closed()
    show_isolated_points(page, True)
    assert read_isolated_count(page) >= 1
    assert any(
        pt.get("label") == td.CHAMBER.name for pt in ctx.isolated_unlinked
    ), f"{td.CHAMBER.name} not found in Unlinked (C2) isolated points"


def test_TC_POINTDETAILS_010_add_to_row_plus_icon_visible(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    d = ctx.point
    dash_box = d.linked_rows_value.bounding_box()
    plus_box = d.add_to_row_button.bounding_box()
    _assert_button_clickable(d.add_to_row_button, "Add to row")
    assert dash_box and plus_box and plus_box["x"] >= dash_box["x"]


def test_TC_POINTDETAILS_011_add_to_row_tooltip_on_hover(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    btn = ctx.point.add_to_row_button
    expect(btn).to_have_attribute("title", td.ADD_TO_ROW_TOOLTIP)
    btn.hover()
    page.wait_for_timeout(1000)
    expect(btn).to_have_attribute("title", td.ADD_TO_ROW_TOOLTIP)


def test_TC_POINTDETAILS_012_clicking_plus_opens_manage_row_placement(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    ctx.point.click_add_to_row()
    expect(ctx.point.manage_row_heading).to_be_visible(timeout=10000)


def test_TC_POINTDETAILS_013_associated_network_displays_name(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    expect(ctx.point.associated_network_value).to_have_text(td.NETWORK_NAME)


@pytest.mark.skip(
    reason="Network is disabled/mandatory in Add Point and points without a network "
    "are not drawn on the map (TC_POINTDETAILS_014)"
)
def test_TC_POINTDETAILS_014_point_without_network():
    pass


def test_TC_POINTDETAILS_015_status_displays_active_green_pill(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    pill = ctx.point.status_pill
    expect(pill).to_have_text(td.STATUS_ACTIVE)
    bg = pill.evaluate("el => getComputedStyle(el).backgroundColor")
    cls = pill.evaluate("el => el.className")
    assert "green" in cls or bg != "rgba(0, 0, 0, 0)", f"Unexpected Active pill style: {cls!r}, {bg}"


def test_TC_POINTDETAILS_016_status_displays_inactive_badge(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    open_point(ctx, td.INACTIVE_CHAMBER)
    pill = ctx.point.status_pill
    expect(pill).to_have_text(td.STATUS_INACTIVE)
    cls = pill.evaluate("el => el.className")
    assert "green" not in cls, f"Inactive badge should not use green pill styling: {cls!r}"


# ===========================================================================
# TC_017 - TC_025  Sections, '+' icons, footer note, map thumbnail
# ===========================================================================
def test_TC_POINTDETAILS_017_connected_points_empty_state(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    d = ctx.point
    expect(d.connected_points_title).to_be_visible()
    expect(d.connected_points_empty).to_be_visible()
    accent_cls = d.section_accent_bar("Connected points").evaluate("el => el.className")
    assert "green" in accent_cls or "emerald" in accent_cls


def test_TC_POINTDETAILS_018_pipes_empty_state_three_columns(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    d = ctx.point
    sec = d.section_container("Pipes")
    expect(sec).to_be_visible()
    assert "blue" in d.section_accent_bar("Pipes").evaluate("el => el.className")
    for col in td.COLUMNS_ORDER:
        badge = sec.get_by_text(col, exact=True)
        expect(badge).to_be_visible()
        expect(badge.locator("xpath=ancestor::div[1]//p[normalize-space()='None']")).to_be_visible()


def test_TC_POINTDETAILS_019_pipes_plus_icon_visible(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    _assert_button_clickable(ctx.point.add_pipe_button, "Add Pipe")


def test_TC_POINTDETAILS_020_fiber_cables_empty_state_three_columns(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    d = ctx.point
    sec = d.section_container("Fiber cables")
    expect(sec).to_be_visible()
    accent_cls = d.section_accent_bar("Fiber cables").evaluate("el => el.className")
    assert "amber" in accent_cls or "orange" in accent_cls
    for col in td.COLUMNS_ORDER:
        badge = sec.get_by_text(col, exact=True)
        expect(badge).to_be_visible()
        expect(badge.locator("xpath=ancestor::div[1]//p[normalize-space()='None']")).to_be_visible()


def test_TC_POINTDETAILS_021_fiber_cables_plus_icon_visible(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    _assert_button_clickable(ctx.point.add_fiber_button, "Add Fiber")


def test_TC_POINTDETAILS_022_network_devices_empty_state(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    d = ctx.point
    sec = d.section_container("Network Devices & Equipment")
    expect(sec).to_be_visible()
    assert "purple" in d.section_accent_bar("Network Devices & Equipment").evaluate(
        "el => el.className"
    )
    expect(sec.get_by_text(td.NONE_TEXT, exact=True)).to_be_visible()


def test_TC_POINTDETAILS_023_network_devices_plus_icon_visible(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    _assert_button_clickable(ctx.point.add_device_button, "Add Network Device or Equipment")


def test_TC_POINTDETAILS_024_footer_helper_note(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    ctx.point.footer_note.scroll_into_view_if_needed()
    expect(ctx.point.footer_note).to_be_visible()


def test_TC_POINTDETAILS_025_map_thumbnail_renders_location(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    d = ctx.point
    d.verify_location_map_visible()
    expect(d.map_container.locator("img.leaflet-tile-loaded").first).to_be_visible(
        timeout=15000
    )


# ===========================================================================
# TC_026 - TC_033  Close, Escape, Help, Link, Edit, Delete (skipped)
# ===========================================================================
def test_TC_POINTDETAILS_026_modal_closes_via_x_icon(page, credentials):
    ctx, name, geo = _open_standard_chamber(page, credentials)
    ctx.point.close_via_x()
    ctx.point.verify_modal_closed()
    ctx.explorer.verify_page_loaded()
    assert open_details_at_geo(ctx, geo, name=name) == name


def test_TC_POINTDETAILS_027_modal_dismissible_via_escape(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    ctx.point.press_escape()
    ctx.point.verify_modal_closed()


def test_TC_POINTDETAILS_028_help_icon_opens_help(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    d = ctx.point

    # Click the Help icon
    d.click_help()

    # Verify the Help modal is displayed
    expect(d.help_modal).to_be_visible(timeout=10000)
    expect(d.help_heading).to_be_visible(timeout=10000)


def test_TC_POINTDETAILS_029_link_icon_opens_core_port_mapping(page, credentials):
    ctx, name, _ = _open_standard_chamber(page, credentials)
    ctx.point.click_link()
    expect(ctx.point.core_port_heading).to_be_visible(timeout=10000)
    expect(ctx.point.core_port_heading).to_contain_text(name)


def test_TC_POINTDETAILS_030_edit_icon_opens_prefilled_form(page, credentials):
    ctx, name, _ = _open_standard_chamber(page, credentials)
    ctx.point.click_edit()
    edit = EditPointModal(page)
    edit.verify_open_for()
    edit.verify_form(
        name=name,
        type_label=td.TYPE_LABELS[td.TYPE_CHAMBER],
        network_id=ctx.network_id,
        network_name=td.NETWORK_NAME,
        landmark="",
        active=True,
    )


@pytest.mark.skip(reason="Delete case - skipped per suite policy (TC_POINTDETAILS_031)")
def test_TC_POINTDETAILS_031_delete_requires_confirmation():
    pass


@pytest.mark.skip(reason="Delete case - skipped per suite policy (TC_POINTDETAILS_032)")
def test_TC_POINTDETAILS_032_cancel_delete_keeps_point():
    pass


@pytest.mark.skip(reason="Delete case - skipped per suite policy (TC_POINTDETAILS_033)")
def test_TC_POINTDETAILS_033_confirm_delete_removes_point():
    pass


# ===========================================================================
# TC_034 - TC_046  Visual hierarchy, XSS/SQL, long text, read-only,
#                  freshness, session, keyboard, narrow viewport, stacking
# ===========================================================================
def test_TC_POINTDETAILS_034_labels_visually_distinguished_from_values(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    d = ctx.point
    pairs = (
        (d.type_label, d.type_value, "Type"),
        (d.landmark_label, d.landmark_value, "Landmark"),
        (d.linked_rows_label, d.linked_rows_value, "Linked row(s)"),
        (d.associated_network_label, d.associated_network_value, "Associated network"),
        (d.status_label, d.status_pill, "Status"),
    )
    for lbl, val, name in pairs:
        ls = d.text_style(lbl)
        vs = d.text_style(val)
        assert ls["luminance"] > vs["luminance"] or ls["fontSize"] <= vs["fontSize"], (
            f"Label {name!r} is not lighter/smaller than value: {ls} vs {vs}"
        )


def test_TC_POINTDETAILS_035_script_payload_in_name_renders_safely(page, credentials):
    dialogs = watch_dialogs(page)
    ctx = prepare_details_ctx(page, credentials)
    name, _ = open_point(ctx, td.SCRIPT_CHAMBER)
    d = ctx.point
    d.verify_point_title(name)
    expect(d.subheader_name).to_have_text(td.SCRIPT_TAG_PAYLOAD)
    expect(d.landmark_value).to_have_text(td.EM_DASH)
    assert dialogs == [], f"Unexpected alert dialog triggered: {dialogs}"
    script_matches = page.evaluate(
        "() => [...document.querySelectorAll('script')].filter(s => s.textContent.includes('alert(1)')).length"
    )
    assert script_matches == 0, "Script payload rendered inside a <script> element"


def test_TC_POINTDETAILS_036_sql_payload_in_landmark_renders_safely(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    name, _ = open_point(ctx, td.SQL_LANDMARK_CHAMBER)
    ctx.point.verify_point_title(name)
    expect(ctx.point.landmark_value).to_have_text(td.SQL_QUOTE_PAYLOAD)
    ctx.point.verify_header_icons_order()


def test_TC_POINTDETAILS_037_very_long_name_and_landmark_do_not_break_layout(
    page, credentials
):
    # Known defect in sheet (FAIL): long values overflow the modal container.
    ctx = prepare_details_ctx(page, credentials)
    open_point(ctx, td.LONG_CHAMBER)
    d = ctx.point
    d.verify_header_icons_order()
    d.assert_inside_modal(d.modal_heading, "Modal header")
    d.assert_inside_modal(d.subheader_bar, "Sub-header bar")
    d.assert_inside_modal(d.landmark_value, "Landmark value")


def test_TC_POINTDETAILS_038_modal_fields_are_read_only(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    d = ctx.point
    for loc in (d.type_value, d.landmark_value, d.associated_network_value, d.status_pill):
        d.try_typing_into(loc, td.READONLY_TYPED_TEXT)
    expect(d.modal_container.locator("input, textarea, select")).to_have_count(0)
    expect(d.type_value).to_have_text(td.TYPE_LABELS[td.TYPE_CHAMBER])
    expect(d.landmark_value).to_have_text(td.EM_DASH)
    expect(d.associated_network_value).to_have_text(td.NETWORK_NAME)
    expect(d.status_pill).to_have_text(td.STATUS_ACTIVE)


def test_TC_POINTDETAILS_039_opens_fresh_for_different_point(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    ch_name, ch_geo = ensure_spec_point(ctx, td.CHAMBER)
    pop_name, pop_geo = ensure_spec_point(ctx, td.POP)

    open_details_at_geo(ctx, ch_geo, name=ch_name)
    expect(ctx.point.type_value).to_have_text(td.TYPE_LABELS[td.TYPE_CHAMBER])
    expect(ctx.point.landmark_value).to_have_text(td.EM_DASH)
    ctx.point.close_via_x()
    ctx.point.verify_modal_closed()

    open_details_at_geo(ctx, pop_geo, name=pop_name)
    ctx.point.verify_point_title(pop_name)
    expect(ctx.point.type_value).to_have_text(td.TYPE_LABELS[td.TYPE_POP])
    expect(ctx.point.landmark_value).to_have_text(td.LANDMARK_RESTAURANT)
    expect(ctx.point.modal_container).not_to_contain_text(ch_name)


@pytest.mark.skip(
    reason="Delete case (deletes network in another session) - skipped per suite policy (TC_POINTDETAILS_040)"
)
def test_TC_POINTDETAILS_040_associated_network_deleted_elsewhere():
    pass


@pytest.mark.skip(
    reason="Delete case (deletes point in another session) - skipped per suite policy (TC_POINTDETAILS_041)"
)
def test_TC_POINTDETAILS_041_point_deleted_mid_view_by_other_session():
    pass


def test_TC_POINTDETAILS_042_session_cleared_while_open(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    ctx.explorer.clear_session_data()
    ctx.point.click_edit()
    try:
        expect_session_rejected(
            page,
            page.get_by_text(td.UNAUTHENTICATED_MESSAGE, exact=True),
            toast_timeout=5000,
            redirect_timeout=4000,
        )
    except AssertionError:
        page.reload()
        expect_session_rejected(
            page,
            page.get_by_text(td.UNAUTHENTICATED_MESSAGE, exact=True),
        )


def test_TC_POINTDETAILS_043_keyboard_accessible(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    d = ctx.point
    d.modal_heading.click()

    targets = {
        "help": d.help_button,
        "link": d.link_button,
        "edit": d.edit_icon,
        "delete": d.delete_button,
        "close": d.close_icon,
        "add_to_row": d.add_to_row_button,
        "add_pipe": d.add_pipe_button,
        "add_fiber": d.add_fiber_button,
        "add_device": d.add_device_button,
    }
    visited: list[str] = []
    for _ in range(td.TAB_MAX_PRESSES):
        page.keyboard.press("Tab")
        for key, loc in targets.items():
            if d.is_focused(loc):
                if not visited or visited[-1] != key:
                    visited.append(key)
                assert d.focus_ring_visible(), f"No focus indicator visible on {key!r}"
                break

    for expected in targets:
        assert expected in visited, f"Tab never reached {expected!r}; visited={visited}"

    d.close_icon.focus()
    assert d.is_focused(d.close_icon)
    page.keyboard.press("Enter")
    d.verify_modal_closed()


def test_TC_POINTDETAILS_044_narrow_viewport_renders_cleanly(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    name, geo = ensure_spec_point(ctx, td.CHAMBER)
    page.set_viewport_size(td.NARROW_VIEWPORT)
    open_details_at_geo(ctx, geo, name=name)
    d = ctx.point
    d.assert_modal_inside_viewport()
    for title in td.HEADER_ICON_TITLES:
        d.assert_inside_viewport(d.modal_container.get_by_title(title).first, title)
    d.assert_inside_viewport(d.map_container, "Map thumbnail")
    d.assert_no_overlap([
        ("Fields", d.type_value),
        ("Thumbnail", d.map_container),
    ])
    for title in td.SECTIONS_ORDER:
        sec = d.section_title(title)
        sec.scroll_into_view_if_needed()
        expect(sec).to_be_visible()


def test_TC_POINTDETAILS_045_reachable_for_linked_cabinet_and_unlinked_chamber(
    page, credentials
):
    ctx = prepare_details_ctx(page, credentials)
    cab_name, cab_geo = ensure_spec_point(ctx, td.CABINET)
    ch_name, ch_geo = ensure_spec_point(ctx, td.CHAMBER)

    open_details_at_geo(ctx, cab_geo, name=cab_name, prefer_stack=True)
    expect(ctx.point.linked_row(td.ROW_NAME)).to_be_visible()
    ctx.point.close_via_x()
    ctx.point.verify_modal_closed()

    open_details_at_geo(ctx, ch_geo, name=ch_name)
    expect(ctx.point.linked_rows_value).to_contain_text(td.EM_DASH)
    expect(ctx.point.add_to_row_button).to_be_visible()


def test_TC_POINTDETAILS_046_backdrop_click_closes_and_never_stacks(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    expect(ctx.point.all_headings).to_have_count(1)
    ctx.point.click_backdrop()
    ctx.point.verify_modal_closed()
    expect(ctx.point.all_headings).to_have_count(0)


# ===========================================================================
# TC_047 - TC_053  Full Point Details for all 7 point types
# ===========================================================================
def test_TC_POINTDETAILS_047_details_chamber(page, credentials):
    _verify_empty_point_type(page, credentials, td.CHAMBER, expect_add_to_row=True)


def test_TC_POINTDETAILS_048_details_rmu(page, credentials):
    _verify_empty_point_type(page, credentials, td.RMU, expect_add_to_row=False)


def test_TC_POINTDETAILS_049_details_pole(page, credentials):
    _verify_empty_point_type(page, credentials, td.POLE, expect_add_to_row=False)


def test_TC_POINTDETAILS_050_details_household(page, credentials):
    _verify_empty_point_type(page, credentials, td.HOUSEHOLD, expect_add_to_row=False)


def test_TC_POINTDETAILS_051_details_pop(page, credentials):
    _verify_empty_point_type(
        page,
        credentials,
        td.POP,
        expect_add_to_row=False,
        expected_landmark=td.LANDMARK_RESTAURANT,
    )


def test_TC_POINTDETAILS_052_details_box(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    box_name, _ = open_point(ctx, td.BOX)
    assert re.fullmatch(td.BOX_NAME_PATTERN, box_name), f"Unexpected Box name: {box_name!r}"
    ctx.point.verify_standard_point_details(
        name=box_name,
        type_label=td.TYPE_LABELS[td.TYPE_BOX],
        network_name=td.NETWORK_NAME,
        expect_add_to_row=False,
    )


def test_TC_POINTDETAILS_053_details_cabinet(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    cab_name, _ = open_point(ctx, td.CABINET)
    assert re.fullmatch(td.CABINET_NAME_PATTERN, cab_name)
    ctx.point.verify_standard_point_details(
        name=cab_name,
        type_label=td.TYPE_LABELS[td.TYPE_CABINET],
        network_name=td.NETWORK_NAME,
        linked_row_name=td.ROW_NAME,
    )
    expect(ctx.point.linked_row_action_icons().first).to_be_visible()


# ===========================================================================
# TC_054 - TC_062  Cabinet stack, Isolated categories, Chambers grid & numbering
# ===========================================================================
def test_TC_POINTDETAILS_054_cabinet_marker_opens_33_point_stack(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    cab_name, cab_geo = ensure_spec_point(ctx, td.CABINET)
    ctx.placement_geo = cab_geo
    popup = open_stack_popup(ctx)
    total, found_cab, entries = read_stack(popup)
    assert total == td.CABINET_STACK_SIZE, f"Expected {td.CABINET_STACK_SIZE}, got {total}"
    assert entries[0] == (cab_name, td.TYPE_LABELS[td.TYPE_CABINET])
    expected_chambers = [(ch, td.TYPE_LABELS[td.TYPE_CHAMBER]) for ch in chamber_names(found_cab)]
    assert entries[1:] == expected_chambers
    close_stack_popup(popup)


def test_TC_POINTDETAILS_055_isolated_panel_cabinet_and_chamber_counts(page, credentials):
    # Known defect in sheet (FAIL HIGH): isolated points counter does not change on toggle.
    ctx = prepare_details_ctx(page, credentials)
    ensure_spec_point(ctx, td.CABINET)
    both, c1_only, c2_only = isolated_counts(page)
    assert c1_only < both and c2_only < both, (
        f"Isolated points counter did not change when toggling C1/C2: "
        f"both={both}, c1_only={c1_only}, c2_only={c2_only}"
    )
    assert c1_only + c2_only == both


def test_TC_POINTDETAILS_056_cabinet_chambers_section_header_and_buttons(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    cab_name, _ = open_point(ctx, td.CABINET)
    d = ctx.point
    expect(d.chambers_section).to_be_visible()
    expect(d.chamber_badge(cab_name)).to_have_text(
        f"{cab_name} · {td.CHAMBERS_PER_CABINET} / {td.CHAMBERS_PER_CABINET}"
    )
    expect(d.assign_existing_chamber_button).to_be_visible()
    expect(d.add_chamber_button).to_be_visible()


def test_TC_POINTDETAILS_057_cabinet_chamber_usage_summary(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    cab_name, _ = open_point(ctx, td.CABINET)
    d = ctx.point
    names = chamber_names(cab_name)
    expect(d.chamber_progress_bar()).to_be_visible()
    expect(d.chamber_usage_text(td.CHAMBERS_PER_CABINET, 0, td.CHAMBERS_PER_CABINET)).to_be_visible()
    expect(d.chamber_range(names[0], names[-1])).to_be_visible()


def test_TC_POINTDETAILS_058_cabinet_chamber_limit_message(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    cab_name, _ = open_point(ctx, td.CABINET)

    msg = ctx.point.chamber_limit_alert(cab_name)

    expect(msg).to_be_visible()
    expect(msg).to_have_text(td.chamber_limit_message(cab_name))

    classes = msg.get_attribute("class")

    assert "border-[var(--color-error)]/20" in classes
    assert "bg-[var(--color-error-muted)]" in classes
    assert "text-[var(--color-error-foreground)]" in classes


def test_TC_POINTDETAILS_059_add_chamber_disabled_at_limit(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    cab_name, _ = open_point(ctx, td.CABINET)
    d = ctx.point
    expect(d.add_chamber_button).to_be_disabled()
    d.add_chamber_button.click(force=True)
    expect(d.chamber_badge(cab_name)).to_contain_text(
        f"{td.CHAMBERS_PER_CABINET} / {td.CHAMBERS_PER_CABINET}"
    )


def test_TC_POINTDETAILS_060_cabinet_chamber_grid_order_and_legend(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    cab_name, _ = open_point(ctx, td.CABINET)
    d = ctx.point
    expect(d.chamber_legend_item(td.LEGEND_LINKED_CHAMBER)).to_be_visible()
    expect(d.chamber_legend_item(td.LEGEND_EMPTY_SLOT)).to_be_visible()

    expected = chamber_names(cab_name)
    buttons = d.chamber_names(cab_name)
    expect(buttons).to_have_count(td.CHAMBERS_PER_CABINET)
    assert buttons.all_inner_texts() == expected

    # Verify 5 columns per row on the first row
    first_row_ys = [buttons.nth(i).bounding_box()["y"] for i in range(td.CHAMBER_GRID_COLUMNS)]
    sixth_y = buttons.nth(td.CHAMBER_GRID_COLUMNS).bounding_box()["y"]
    assert max(first_row_ys) - min(first_row_ys) < 4
    assert sixth_y > first_row_ys[0] + 4


def test_TC_POINTDETAILS_061_clicking_cabinet_chamber_opens_its_details(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    cab_name, _ = open_point(ctx, td.CABINET)
    first_chamber = chamber_names(cab_name)[0]
    ctx.point.chamber_name(first_chamber).click()
    expect(ctx.point.point_title(first_chamber)).to_be_visible(timeout=15000)

    d = ctx.point
    d.verify_point_title(first_chamber)
    expect(d.type_value).to_have_text(td.TYPE_LABELS[td.TYPE_CHAMBER])
    expect(d.landmark_value).to_have_text(td.EM_DASH)
    expect(d.linked_rows_value).to_contain_text(td.EM_DASH)
    expect(d.associated_network_value).to_have_text(td.NETWORK_NAME)
    expect(d.status_pill).to_have_text(td.STATUS_ACTIVE)
    expect(d.chambers_section).to_have_count(0)


def test_TC_POINTDETAILS_062_second_cabinet_gets_next_number(page, credentials):
    ctx = prepare_details_ctx(page, credentials)
    cab1, geo1, cab2, geo2 = ensure_second_cabinet(ctx)
    assert int(cab2[3:]) == int(cab1[3:]) + 1, f"Expected consecutive cabinets, got {cab1}, {cab2}"

    open_details_at_geo(ctx, geo1, name=cab1, prefer_stack=True)
    names1 = chamber_names(cab1)
    expect(ctx.point.chamber_range(names1[0], names1[-1])).to_be_visible()
    ctx.point.close_via_x()
    ctx.point.verify_modal_closed()

    open_details_at_geo(ctx, geo2, name=cab2, prefer_stack=True)
    names2 = chamber_names(cab2)
    expect(ctx.point.chamber_range(names2[0], names2[-1])).to_be_visible()
    expect(ctx.point.chamber_badge(cab2)).to_have_text(
        f"{cab2} · {td.CHAMBERS_PER_CABINET} / {td.CHAMBERS_PER_CABINET}"
    )


# ===========================================================================
# TC_063 - TC_064  Point ID format and Field / Section ordering
# ===========================================================================
def test_TC_POINTDETAILS_063_point_id_format(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    ctx.point.verify_point_id_format()


def test_TC_POINTDETAILS_064_order_of_fields_and_sections(page, credentials):
    ctx, _, _ = _open_standard_chamber(page, credentials)
    d = ctx.point

    field_ys = [d.field_label(lbl).bounding_box()["y"] for lbl in td.FIELD_LABELS_ORDER]
    assert field_ys == sorted(field_ys) and len(set(field_ys)) == len(field_ys), (
        f"Fields not in expected vertical order: {list(zip(td.FIELD_LABELS_ORDER, field_ys))}"
    )

    section_locs = [d.section_title(title) for title in td.SECTIONS_ORDER] + [d.footer_note]
    section_ys = []
    for loc in section_locs:
        loc.scroll_into_view_if_needed()
        section_ys.append(loc.bounding_box()["y"])
    assert section_ys == sorted(section_ys) and len(set(section_ys)) == len(section_ys), (
        f"Sections/footer not in expected vertical order: {section_ys}"
    )
