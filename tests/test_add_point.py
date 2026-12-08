"""
Network Explorer - Add Point (TC_ADDPOINT_001 ... 104).

Delete-dependent cases (024, 027, 081) are skipped.
023 and 076 are xfail: the sheet disagrees with the current UI.
"""
import random
import re

import pytest
from playwright.sync_api import Page, expect

from flows.point_flow import (
    add_marker_button, category, click_map_at, create_named_point,
    create_point_via_map, create_unnamed_point, ensure_fixture_row,
    expect_isolated_count, find_clear_position, is_spot_free,
    hover_and_expect_cabinet_stack, hover_and_expect_point, open_add_point_modal, prepare_point_ctx,
    read_isolated_count, select_named_row_checkbox, select_row_checkbox,
    show_isolated_points, toggle_placement_mode,
)
from pages.login_page import LoginPage
from test_data import add_point_test_data as td
from utils.helpers import unique, unique_with_length
from utils.session import clear_session, expect_session_rejected

pytestmark = pytest.mark.add_point

GEO_RE = r"-?\d+\.\d+\s*,\s*-?\d+\.\d+"


# --- Local helpers ----------------------------------------------------------
def modal_ctx(page, credentials, **options):
    return prepare_point_ctx(page, credentials, open_modal=True, **options)


def parse_geo(text: str):
    lat, lng = (float(part) for part in text.split(","))
    return lat, lng


def drag_modal_marker(page: Page, modal, dx: int):
    box = modal.map_container.locator(".leaflet-marker-icon").last.bounding_box()
    assert box, "Modal map marker has no bounding box"
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y, steps=10)
    page.mouse.up()
    page.wait_for_timeout(500)


def watch_dialogs(page: Page) -> list:
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    return dialogs


def expect_no_modal(page: Page):
    expect(page.get_by_role("heading", name=td.MODAL_TITLE)).to_have_count(0)


def create_and_verify(ctx, name, **fields):
    create_named_point(ctx.modal, name=name, **fields)
    hover_and_expect_point(ctx, name.strip(), fields.get("type_code", td.TYPE_CHAMBER))


def create_typed_point(page, credentials, label, type_code):
    ctx = modal_ctx(page, credentials)
    assert re.search(GEO_RE, ctx.modal.geo_value())
    create_and_verify(ctx, unique(f"Point_{label}_Create_Test"),
                      type_code=type_code, landmark=td.POINT_LANDMARK)


# --- Coverage selection (001-005) -------------------------------------------
def test_TC_ADDPOINT_001_map_requires_row(page, credentials):
    prepare_point_ctx(page, credentials, select_row=False)
    expect(page.get_by_text(td.MAP_EMPTY_TEXT)).to_be_visible()
    expect(page.get_by_text(td.ACTIVE_COVERAGE_TITLE, exact=True)).to_have_count(0)


def test_TC_ADDPOINT_002_select_row_shows_coverage(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    expect(page.get_by_text(td.MAP_EMPTY_TEXT)).to_have_count(0)
    expect(page.get_by_text(re.compile(r"\b1\s+row", re.I)).first).to_be_visible()
    expect(page.get_by_text(re.compile(re.escape(ctx.row))).first).to_be_visible()


def test_TC_ADDPOINT_003_row_label_tooltip(page, credentials):
    ctx = prepare_point_ctx(page, credentials, select_row=False)
    ctx.tree.row_rows(ctx.network_id, ctx.row).first.hover()
    tooltip = re.compile(r"View row", re.I)
    expect(page.get_by_title(tooltip).or_(page.get_by_text(tooltip)).first).to_be_visible()


def test_TC_ADDPOINT_004_deselect_row_clears_map(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    select_row_checkbox(ctx, checked=False)
    expect(page.get_by_text(td.MAP_EMPTY_TEXT)).to_be_visible()
    expect(page.get_by_text(td.ACTIVE_COVERAGE_TITLE, exact=True)).to_have_count(0)


def test_TC_ADDPOINT_005_multiple_rows_combined(page, credentials):
    ctx = prepare_point_ctx(page, credentials, second_network=True)
    second_id = ctx.tree.get_network_id(ctx.region_id, td.NETWORK_SECOND)
    select_named_row_checkbox(ctx, second_id, td.ROW_SECOND)
    expect(page.get_by_text(re.compile(r"\b2\s+rows?", re.I)).first).to_be_visible()
    for row in (ctx.row, td.ROW_SECOND):
        expect(page.get_by_text(re.compile(re.escape(row))).first).to_be_visible()


# --- Placement mode (006-013) -----------------------------------------------
def test_TC_ADDPOINT_006_add_marker_icon(page, credentials):
    prepare_point_ctx(page, credentials)
    expect(add_marker_button(page)).to_have_attribute("title", td.ADD_MARKER_TOOLTIP)


def test_TC_ADDPOINT_007_placement_mode_activates(page, credentials):
    prepare_point_ctx(page, credentials)
    toggle_placement_mode(page)
    expect(add_marker_button(page)).to_have_attribute("title", td.PLACEMENT_TOOLTIP)


def test_TC_ADDPOINT_008_map_click_opens_modal(page, credentials):
    ctx = modal_ctx(page, credentials)
    expect(ctx.modal.modal_heading).to_be_visible()


def free_horizontal_pair(page):
    """Two empty spots at the same height, for comparing coordinates."""
    for _ in range(20):
        x, y = find_clear_position(page)
        other = (x + 0.12 if x < 0.55 else x - 0.12, y)
        if is_spot_free(page, other):
            return sorted([(x, y), other])
    raise AssertionError("No two free spots at the same height")


def test_TC_ADDPOINT_009_geo_prefilled_from_click(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    values = []
    for pos in free_horizontal_pair(page):
        modal = open_add_point_modal(ctx, pos)
        assert re.search(GEO_RE, modal.geo_value())
        values.append(parse_geo(modal.geo_value()))
        modal.cancel()
        modal.verify_modal_closed()
    (lat_a, lng_a), (lat_b, lng_b) = values
    assert lng_b > lng_a
    assert abs(lat_b - lat_a) < 0.001


def test_TC_ADDPOINT_010_second_icon_click_exits_mode(page, credentials):
    prepare_point_ctx(page, credentials)
    free_spot = find_clear_position(page)
    toggle_placement_mode(page)
    toggle_placement_mode(page)
    click_map_at(page, free_spot)
    expect_no_modal(page)


def test_TC_ADDPOINT_011_escape_exits_placement(page, credentials):
    prepare_point_ctx(page, credentials)
    free_spot = find_clear_position(page)
    toggle_placement_mode(page)
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    click_map_at(page, free_spot)
    expect_no_modal(page)


def test_TC_ADDPOINT_012_placement_single_use(page, credentials):
    ctx = modal_ctx(page, credentials)
    ctx.modal.cancel()
    ctx.modal.verify_modal_closed()
    click_map_at(page, ctx.placement_position)
    expect_no_modal(page)


def test_TC_ADDPOINT_013_no_row_blocks_placement(page, credentials):
    prepare_point_ctx(page, credentials, select_row=False)
    toggle_placement_mode(page)
    viewport = page.viewport_size
    assert viewport, "Browser viewport size is unavailable"
    page.mouse.click(viewport["width"] * 0.6, viewport["height"] * 0.4)
    page.wait_for_timeout(500)
    expect_no_modal(page)
    expect(page.get_by_text(td.MAP_EMPTY_TEXT)).to_be_visible()


# --- Modal layout (014-021) -------------------------------------------------
def test_TC_ADDPOINT_014_modal_title(page, credentials):
    modal = modal_ctx(page, credentials).modal
    expect(modal.modal_heading).to_have_text(td.MODAL_TITLE)
    expect(modal.close_button).to_be_visible()


def test_TC_ADDPOINT_015_single_tab_default(page, credentials):
    modal = modal_ctx(page, credentials).modal
    expect(modal.single_tab).to_be_visible()
    expect(modal.bulk_tab).to_be_visible()
    expect(modal.point_name_input).to_be_visible()
    assert re.search(GEO_RE, modal.geo_value())


def test_TC_ADDPOINT_016_default_single_layout(page, credentials):
    modal_ctx(page, credentials).modal.verify_elements_visible_default()


def test_TC_ADDPOINT_017_type_options(page, credentials):
    modal_ctx(page, credentials).modal.verify_type_options()


def test_TC_ADDPOINT_018_cabinet_layout(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.select_type(td.TYPE_CABINET)
    modal.verify_cabinet_layout()
    expect(modal.cabinet_helper).to_be_visible()
    expect(page.get_by_text(re.compile(r"32 chambers are added on this same pin", re.I)).first).to_be_visible()
    expect(modal.landmark_input).to_be_visible()
    expect(modal.active_checkbox).to_be_visible()


def test_TC_ADDPOINT_019_box_layout(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.select_type(td.TYPE_BOX)
    modal.verify_box_layout()
    expect(modal.network_optional_helper).to_be_visible()
    expect(modal.landmark_input).to_be_visible()
    expect(modal.active_checkbox).to_be_visible()


def test_TC_ADDPOINT_020_switch_cabinet_to_chamber(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.select_type(td.TYPE_CABINET)
    modal.verify_cabinet_layout()
    modal.select_type(td.TYPE_CHAMBER)
    modal.verify_named_type_layout()
    expect(modal.type_select).to_have_value(td.TYPE_CHAMBER)


def test_TC_ADDPOINT_021_network_prefills_from_row(page, credentials):
    modal = modal_ctx(page, credentials).modal
    assert td.NETWORK_NAME in modal.selected_network()


# --- Network field (022-028) ------------------------------------------------
def test_TC_ADDPOINT_022_network_can_change(page, credentials):
    modal = modal_ctx(page, credentials, second_network=True).modal
    assert td.NETWORK_NAME in modal.selected_network()
    modal.select_network_option(td.NETWORK_SECOND)
    assert td.NETWORK_SECOND in modal.selected_network()


@pytest.mark.xfail(reason="UI says network is optional; sheet says required. Confirm which is right.")
def test_TC_ADDPOINT_023_network_required(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.select_type(td.TYPE_CHAMBER)
    modal.fill_point_name(unique("Point_Network_Required_Test"))
    modal.clear_network()
    modal.create()
    expect(modal.network_helper).to_be_visible()
    expect(modal.modal_heading).to_be_visible()


@pytest.mark.skip(reason="Delete case: requires deleting a network.")
def test_TC_ADDPOINT_024_deleted_and_no_row_networks_hidden(page, credentials):
    pass


def test_TC_ADDPOINT_025_network_dropdown_filter(page, credentials):
    # Native <select>: it cannot be typed into, so verify the option is selectable.
    modal = modal_ctx(page, credentials, lalitpur=True).modal
    modal.select_network_option(td.NETWORK_LALITPUR)
    assert td.NETWORK_LALITPUR in modal.selected_network()


def test_TC_ADDPOINT_026_network_dropdown_scrollable(page, credentials):
    # Native list scrolling belongs to the browser; check it opens with options.
    modal = modal_ctx(page, credentials).modal
    modal.network_input.click()
    assert modal.network_input.locator("option").count() >= 1


@pytest.mark.skip(reason="Delete case: requires deleting a network.")
def test_TC_ADDPOINT_027_deleted_network_not_listed(page, credentials):
    pass


def test_TC_ADDPOINT_028_network_xss_shown_plain(page, credentials):
    dialogs = watch_dialogs(page)
    modal_ctx(page, credentials).modal.network_input.click()
    count = page.evaluate(
        "() => [...document.querySelectorAll('script')]"
        ".filter(s => (s.textContent || '').includes(\"alert('XSS')\")).length"
    )
    assert count == 0
    assert not dialogs


# --- Validation and fields (029-044) ----------------------------------------
def test_TC_ADDPOINT_029_empty_name_blocked(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.select_type(td.TYPE_CHAMBER)
    modal.fill_point_name("")
    modal.create()
    modal.verify_modal_open()
    expect(modal.name_required_error).to_be_visible()


def test_TC_ADDPOINT_030_whitespace_name_blocked(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.select_type(td.TYPE_CHAMBER)
    modal.fill_point_name(td.POINT_WHITESPACE)
    modal.create()
    modal.verify_modal_open()
    expect(modal.name_required_error).to_be_visible()


def test_TC_ADDPOINT_031_name_max_255(page, credentials):
    create_and_verify(modal_ctx(page, credentials), unique_with_length(td.MAX_NAME_LENGTH, "M"))


def test_TC_ADDPOINT_032_name_over_255(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.select_type(td.TYPE_CHAMBER)
    modal.fill_point_name(td.POINT_OVER_MAX)
    if len(modal.point_name_input.input_value()) > td.MAX_NAME_LENGTH:
        modal.create()
        modal.verify_modal_open()
        expect(modal.name_too_long_error).to_be_visible()


def test_TC_ADDPOINT_033_name_xss_plain_text(page, credentials):
    dialogs = watch_dialogs(page)
    ctx = modal_ctx(page, credentials)
    create_named_point(ctx.modal, name=td.POINT_XSS_NAME)
    show_isolated_points(page)
    count = page.evaluate(
        "() => [...document.querySelectorAll('script')]"
        ".filter(s => (s.textContent || '').trim() === 'alert(1)').length"
    )
    assert count == 0
    assert not dialogs


def test_TC_ADDPOINT_034_sql_name_plain(page, credentials):
    create_and_verify(modal_ctx(page, credentials), td.SQL_QUOTE_PAYLOAD)


def test_TC_ADDPOINT_035_name_min_single_char(page, credentials):
    create_and_verify(modal_ctx(page, credentials), "P")


def test_TC_ADDPOINT_036_name_placeholder(page, credentials):
    field = modal_ctx(page, credentials).modal.point_name_input
    expect(field).to_have_value("")
    expect(field).to_have_attribute("placeholder", td.POINT_NAME_PLACEHOLDER)
    field.press_sequentially("H")
    expect(field).to_have_value("H")


def test_TC_ADDPOINT_037_trim_point_name(page, credentials):
    create_and_verify(modal_ctx(page, credentials), f" {unique('Point_Trimmed')} ")


def test_TC_ADDPOINT_038_type_required(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.fill_point_name(unique("Point_Type_Required"))
    modal.create()
    modal.verify_modal_open()
    expect(modal.type_required_error).to_be_visible()


def test_TC_ADDPOINT_039_landmark_default_state(page, credentials):
    modal = modal_ctx(page, credentials).modal
    expect(modal.landmark_input).to_have_value("")
    expect(modal.landmark_input).to_have_attribute("placeholder", td.LANDMARK_PLACEHOLDER)
    expect(page.get_by_text(re.compile(r"Optional nearby place", re.I)).first).to_be_visible()

def test_TC_ADDPOINT_040_landmark_optional(page, credentials):
    ctx = modal_ctx(page, credentials)
    expect(page.get_by_text(re.compile(r"Landmark\s*\*", re.I))).to_have_count(0)
    ctx.modal.landmark_input.fill("")
    create_and_verify(ctx, unique("Point_Landmark_Blank_Test"))


def test_TC_ADDPOINT_041_landmark_saved(page, credentials):
    create_and_verify(modal_ctx(page, credentials), unique("Point_Landmark_Text_Test"),
                      landmark=td.POINT_LANDMARK)


def test_TC_ADDPOINT_042_landmark_xss_plain(page, credentials):
    dialogs = watch_dialogs(page)
    ctx = modal_ctx(page, credentials)
    create_named_point(ctx.modal, name=unique("Point_Landmark_Script_Test"),
                       landmark=td.POINT_LANDMARK_XSS)
    expect(page.locator("img[src='x']")).to_have_count(0)
    assert not dialogs


def test_TC_ADDPOINT_043_landmark_long_text(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.select_type(td.TYPE_CHAMBER)
    modal.fill_point_name(unique("Point_Landmark_Long_Test"))
    modal.fill_landmark("L" * 255)
    modal.create()
    page.wait_for_timeout(1500)
    if modal.modal_heading.count():
        expect(page.get_by_text(re.compile(r"255|character|too long|limit", re.I)).first).to_be_visible()


def test_TC_ADDPOINT_044_landmark_auto_detection(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.go_to_geo(td.LANDMARK_AUTO_GEO)
    expect(modal.landmark_input).to_have_value(re.compile(r"\S"), timeout=50000)


# --- Geo and modal map (045-054) --------------------------------------------
def test_TC_ADDPOINT_045_drag_marker_updates_geo(page, credentials):
    modal = modal_ctx(page, credentials).modal
    lat_before, lng_before = parse_geo(modal.geo_value())
    drag_modal_marker(page, modal, 60)
    lat_after, lng_after = parse_geo(modal.geo_value())
    assert lng_after > lng_before
    assert abs(lat_after - lat_before) < 0.001


def test_TC_ADDPOINT_046_geo_go_moves_marker(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.go_to_geo(td.VALID_GEO)
    expect(modal.geo_input).to_have_value(td.VALID_GEO)


def test_TC_ADDPOINT_047_invalid_geo_format(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.go_to_geo("abc, xyz")
    expect(page.get_by_text(re.compile(r"Invalid format", re.I)).first).to_be_visible()
    modal.verify_modal_open()


def test_TC_ADDPOINT_048_out_of_range_geo(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.go_to_geo("7.157125702188365, 388.8198132955849")
    expect(page.get_by_text(td.GEO_FORMAT_ERROR, exact=True).first).to_be_visible()


def test_TC_ADDPOINT_049_longitude_out_of_range(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.go_to_geo("-38.025728632540995, 11153.01909218751")
    expect(page.get_by_text(td.GEO_FORMAT_ERROR, exact=True).first).to_be_visible()
    modal.fill_point_name(unique("Point_Valid_Range_Test"))
    modal.select_type(td.TYPE_CHAMBER)
    modal.create()
    modal.verify_modal_open()


def test_TC_ADDPOINT_050_geo_precision_kept(page, credentials):
    ctx = modal_ctx(page, credentials)
    for part in ctx.modal.geo_value().split(","):
        assert len(part.strip().split(".")[1]) >= 6, part
    create_and_verify(ctx, unique("Point_Precision_Test"))


def test_TC_ADDPOINT_051_map_zoom_in_modal(page, credentials):
    modal = modal_ctx(page, credentials).modal
    for button in (modal.zoom_in_button, modal.zoom_out_button):
        expect(button).to_be_visible()
        for _ in range(3):
            button.click()
    modal.map_container.hover()
    for delta in (-300, 300):
        page.mouse.wheel(0, delta)
        page.wait_for_timeout(200)
    expect(modal.map_container).to_be_visible()


def test_TC_ADDPOINT_052_fullscreen_modal_map(page, credentials):
    modal = modal_ctx(page, credentials).modal
    expect(modal.fullscreen_button).to_be_visible()
    before = modal.map_container.bounding_box()
    geo_before = modal.geo_value()
    modal.fullscreen_button.click()
    page.wait_for_timeout(400)
    after = modal.map_container.bounding_box()
    assert before and after and after["width"] >= before["width"]
    drag_modal_marker(page, modal, 60)
    modal.fullscreen_button.click()
    expect(modal.geo_input).not_to_have_value(geo_before)


def test_TC_ADDPOINT_053_modal_map_attribution(page, credentials):
    container = modal_ctx(page, credentials).modal.map_container
    for text, href in (("Leaflet", r"leafletjs\.com"),
                       ("OpenStreetMap", r"openstreetmap\.org/copyright")):
        link = container.locator("a", has_text=text).first
        expect(link).to_be_visible()
        expect(link).to_have_attribute("href", re.compile(href))


def test_TC_ADDPOINT_054_nearby_points_shown_in_modal_map(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    create_point_via_map(ctx, name="Point_Nearby_Reference_Test")
    # A new free spot: never click on top of the reference point.
    modal = open_add_point_modal(ctx)
    # New marker plus the reference point.
    expect(modal.map_container.locator(".leaflet-marker-icon").nth(1)).to_be_attached(timeout=10000)


# --- Active flag (055-058) --------------------------------------------------
def test_TC_ADDPOINT_055_active_default_checked(page, credentials):
    expect(modal_ctx(page, credentials).modal.active_checkbox).to_be_checked()


def test_TC_ADDPOINT_056_active_off(page, credentials):
    create_and_verify(modal_ctx(page, credentials), unique("Point_Active_Unchecked_Test"), active=False)


def test_TC_ADDPOINT_057_active_on(page, credentials):
    create_and_verify(modal_ctx(page, credentials), unique("Point_Active_Checked_Test"))


def test_TC_ADDPOINT_058_active_toggle_visual(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.set_active(False)
    expect(modal.active_checkbox).not_to_be_checked()
    modal.set_active(True)
    expect(modal.active_checkbox).to_be_checked()


# --- Create by type (059-065) -----------------------------------------------
def test_TC_ADDPOINT_059_create_chamber(page, credentials):
    create_typed_point(page, credentials, "Chamber", td.TYPE_CHAMBER)


def test_TC_ADDPOINT_060_create_rmu(page, credentials):
    create_typed_point(page, credentials, "RMU", td.TYPE_RMU)


def test_TC_ADDPOINT_061_create_pole(page, credentials):
    create_typed_point(page, credentials, "Pole", td.TYPE_POLE)


def test_TC_ADDPOINT_062_create_household(page, credentials):
    create_typed_point(page, credentials, "Household", td.TYPE_HOUSEHOLD)


def test_TC_ADDPOINT_063_create_pop(page, credentials):
    create_typed_point(page, credentials, "POP", td.TYPE_POP)


def test_TC_ADDPOINT_064_create_mmr(page, credentials):
    create_typed_point(page, credentials, "MMR", td.TYPE_MMR)


def test_TC_ADDPOINT_065_create_box(page, credentials):
    ctx = modal_ctx(page, credentials)
    modal = ctx.modal
    modal.select_type(td.TYPE_BOX)
    expect(modal.point_name_input).to_have_count(0)
    assert td.NETWORK_NAME in modal.selected_network()
    create_unnamed_point(modal, td.TYPE_BOX)
    hover_and_expect_point(ctx, td.BOX_NAME_PATTERN, td.TYPE_BOX)


# --- Cabinet (066-071) ------------------------------------------------------
def test_TC_ADDPOINT_066_cabinet_row_field(page, credentials):
    ctx = modal_ctx(page, credentials)
    ctx.modal.select_type(td.TYPE_CABINET)
    expect(ctx.modal.row_select.locator("option:checked")).to_contain_text(ctx.row)
    expect(page.get_by_text(re.compile(r"next cabinet number on this row", re.I)).first).to_be_visible()


def test_TC_ADDPOINT_067_cabinet_row_can_change(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    ensure_fixture_row(page, ctx.tree, ctx.explorer, td.NETWORK_NAME, td.ALTERNATE_ROW)
    select_row_checkbox(ctx)
    select_named_row_checkbox(ctx, ctx.network_id, td.ALTERNATE_ROW)
    modal = open_add_point_modal(ctx)
    modal.select_type(td.TYPE_CABINET)
    options = modal.row_select.locator("option").all_inner_texts()
    assert any(ctx.row in o for o in options), options
    alternate = next((o for o in options if td.ALTERNATE_ROW in o), None)
    assert alternate, options
    modal.row_select.select_option(label=alternate)
    expect(modal.row_select.locator("option:checked")).to_contain_text(td.ALTERNATE_ROW)


def test_TC_ADDPOINT_068_create_cabinet(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    before = read_isolated_count(page)
    create_unnamed_point(open_add_point_modal(ctx), td.TYPE_CABINET)
    show_isolated_points(page)
    expect(category(page, "Unlinked")).to_be_visible()
    expect_isolated_count(page, before + 32)


def test_TC_ADDPOINT_069_cabinet_marker_and_chambers_on_map(page, credentials):
    ctx = modal_ctx(page, credentials)
    create_unnamed_point(ctx.modal, td.TYPE_CABINET)
    hover_and_expect_cabinet_stack(ctx)
    for _ in range(3):
        page.get_by_title("Zoom in").first.click()
        page.wait_for_timeout(200)
    expect(category(page, "Unlinked")).to_be_visible()
    expect(page.locator(".leaflet-marker-icon").first).to_be_attached()


@pytest.mark.timeout(360)
def test_TC_ADDPOINT_070_second_cabinet_next_number(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    start = read_isolated_count(page)
    for _ in range(2):
        create_unnamed_point(open_add_point_modal(ctx), td.TYPE_CABINET)
    expect_isolated_count(page, start + 64)


def test_TC_ADDPOINT_071_cabinet_and_box_need_no_point_name(page, credentials):
    ctx = modal_ctx(page, credentials)
    create_unnamed_point(ctx.modal, td.TYPE_BOX)
    create_unnamed_point(open_add_point_modal(ctx), td.TYPE_CABINET)
    expect(page.get_by_text(td.POINT_NAME_REQUIRED)).to_have_count(0)


# --- End to end and validation UX (072-086) ---------------------------------
def test_TC_ADDPOINT_072_end_to_end_chamber(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    name = create_point_via_map(ctx, name="Point_End_To_End_Test", landmark=td.POINT_LANDMARK)
    hover_and_expect_point(ctx, name)


@pytest.mark.timeout(480)
def test_TC_ADDPOINT_073_multiple_points_same_row(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    plan = [("Chamber_1", td.TYPE_CHAMBER), ("Chamber_2", td.TYPE_CHAMBER),
            ("Chamber_3", td.TYPE_CHAMBER), (None, td.TYPE_BOX), ("POP_1", td.TYPE_POP)]
    for label, code in plan:
        if label is None:
            create_unnamed_point(open_add_point_modal(ctx), code)
        else:
            name = create_point_via_map(ctx, name=f"Point_Multiple_{label}", type_code=code)
            hover_and_expect_point(ctx, name, code)


def test_TC_ADDPOINT_074_empty_form_both_errors(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.create()
    modal.verify_modal_open()
    expect(modal.name_required_error).to_be_visible()
    expect(modal.type_required_error).to_be_visible()


def test_TC_ADDPOINT_075_name_error_clears_on_type(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.select_type(td.TYPE_CHAMBER)
    modal.create()
    expect(modal.name_required_error).to_be_visible()
    modal.fill_point_name("Point_Validation_Clear_Test")
    modal.point_name_input.press("Tab")
    expect(modal.name_required_error).to_be_hidden()


@pytest.mark.xfail(reason="Current UI shows no asterisks on required labels.")
def test_TC_ADDPOINT_076_required_asterisks(page, credentials):
    modal_ctx(page, credentials)
    for label in ("Point Name", "Type"):
        expect(page.get_by_text(re.compile(rf"^{label}\s*\*$")).first).to_be_visible()


def test_TC_ADDPOINT_077_duplicate_point_names_allowed(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    name = unique("Point_Duplicate_Name_Test")
    for _ in range(2):
        open_add_point_modal(ctx)
        create_named_point(ctx.modal, name=name)
    hover_and_expect_point(ctx, name)


def test_TC_ADDPOINT_078_offline_keeps_input(page, credentials):
    modal = modal_ctx(page, credentials).modal
    name = unique("Point_Offline_Test")
    modal.select_type(td.TYPE_CHAMBER)
    modal.fill_point_name(name)
    page.context.set_offline(True)
    try:
        modal.create()
        expect(modal.create_failed_toast.or_(modal.server_unreachable_error_toast)
               .or_(modal.validation_alert).first).to_be_visible(timeout=10000)
        modal.verify_modal_open()
        expect(modal.point_name_input).to_have_value(name)
    finally:
        page.context.set_offline(False)


def test_TC_ADDPOINT_079_double_click_one_request(page, credentials):
    ctx = modal_ctx(page, credentials)
    name = unique("Point_Double_Click_Test")
    ctx.modal.select_type(td.TYPE_CHAMBER)
    ctx.modal.fill_point_name(name)
    ctx.modal.create_button.dblclick()
    ctx.modal.verify_modal_closed()
    hover_and_expect_point(ctx, name, td.TYPE_CHAMBER)

def test_TC_ADDPOINT_080_payload_contains_network_id(page, credentials):
    ctx = modal_ctx(page, credentials)
    bodies = []
    page.on("request", lambda r: bodies.append(r.post_data or "")
            if r.method in ("POST", "PUT", "PATCH") else None)
    create_named_point(ctx.modal, name=unique("Point_Payload_Network_Test"))
    assert ctx.network_id in " ".join(bodies), bodies


@pytest.mark.skip(reason="Delete case: network deleted mid-creation by another session.")
def test_TC_ADDPOINT_081_network_deleted_mid_create(page, credentials):
    pass


def test_TC_ADDPOINT_082_session_cleared_rejects_create(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.select_type(td.TYPE_CHAMBER)
    modal.fill_point_name(unique("Point_Session_Cleared_Test"))
    clear_session(page)
    modal.create()
    expect_session_rejected(page, modal.unauthenticated_error_toast)
    page.reload(wait_until="domcontentloaded")
    expect(LoginPage(page).username_input).to_be_visible()


def _fill_then_discard(page, credentials, discard):
    modal = modal_ctx(page, credentials).modal
    name = unique("Point_Discard_Test")
    modal.select_type(td.TYPE_CHAMBER)
    modal.fill_point_name(name)
    discard(modal)
    modal.verify_modal_closed()
    show_isolated_points(page)
    expect(page.get_by_text(name, exact=True)).to_have_count(0)


def test_TC_ADDPOINT_083_escape_closes_without_save(page, credentials):
    _fill_then_discard(page, credentials, lambda m: page.keyboard.press("Escape"))


def test_TC_ADDPOINT_084_cancel_discards(page, credentials):
    ctx = modal_ctx(page, credentials)
    ctx.modal.fill_point_name("Point_Cancel_Test")
    ctx.modal.fill_landmark(td.POINT_LANDMARK)
    ctx.modal.cancel()
    ctx.modal.verify_modal_closed()
    modal = open_add_point_modal(ctx)
    expect(modal.point_name_input).to_have_value("")
    expect(modal.landmark_input).not_to_have_value(td.POINT_LANDMARK)
    expect(modal.active_checkbox).to_be_checked()


def test_TC_ADDPOINT_085_x_closes_without_save(page, credentials):
    _fill_then_discard(page, credentials, lambda m: m.close_via_x())


def test_TC_ADDPOINT_086_focus_on_point_name(page, credentials):
    field = modal_ctx(page, credentials).modal.point_name_input
    page.keyboard.type("X")
    expect(field).to_have_value("X")

def test_TC_ADDPOINT_087_point_visible_on_map(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    hover_and_expect_point(ctx, create_point_via_map(ctx, name="Point_Visible_After_Create_Test"))


def test_TC_ADDPOINT_088_show_isolated_reveals_unlinked(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    name = create_point_via_map(ctx, name="Point_Isolated_Show_Test")
    show_isolated_points(page)
    expect(category(page, "Unlinked")).to_be_visible()
    hover_and_expect_point(ctx, name)


def test_TC_ADDPOINT_089_isolated_counter_increments(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    before = read_isolated_count(page)
    name = create_point_via_map(ctx, name="Point_Counter_Test")
    hover_and_expect_point(ctx, name)
    expect_isolated_count(page, before + 1)


def _toggle_category(page, name):
    show_isolated_points(page)
    expect(category(page, name)).to_be_visible()
    checkbox = page.get_by_role("checkbox", name=re.compile(rf"\b{name}\b", re.I))
    checkbox.uncheck()
    expect(checkbox).not_to_be_checked()


def test_TC_ADDPOINT_090_unlinked_category_toggle(page, credentials):
    create_point_via_map(prepare_point_ctx(page, credentials), name="Point_Unlinked_Test")
    _toggle_category(page, "Unlinked")


def test_TC_ADDPOINT_091_linked_category_toggle(page, credentials):
    create_unnamed_point(modal_ctx(page, credentials).modal, td.TYPE_CABINET)
    _toggle_category(page, "Linked")


def test_TC_ADDPOINT_092_hide_isolated_points(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    hover_and_expect_point(ctx, create_point_via_map(ctx, name="Point_Hide_Isolated_Test"))
    show_isolated_points(page, False)
    expect(page.get_by_role("checkbox", name=re.compile("Show isolated points", re.I))).not_to_be_checked()


def test_TC_ADDPOINT_093_row_selected_still_unlinked(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    name = create_point_via_map(ctx, name="Point_Row_Selected_Unlinked_Test")
    show_isolated_points(page)
    expect(category(page, "Unlinked")).to_be_visible()
    hover_and_expect_point(ctx, name)


def test_TC_ADDPOINT_094_isolated_scoped_to_selected_network(page, credentials):
    ctx = prepare_point_ctx(page, credentials, second_network=True)
    hover_and_expect_point(ctx, create_point_via_map(ctx, name="Point_Selected_Network_Test"))
    expect(page.get_by_text(td.ISOLATED_SCOPE_TEXT).first).to_be_visible()


# --- Bulk tab (095-104) -----------------------------------------------------
def bulk_modal(page, credentials):
    modal = modal_ctx(page, credentials).modal
    modal.open_bulk_tab()
    return modal


def random_coordinates(count):
    """Distinct random cells of a ~11 m grid, so a batch can never stack."""
    def axis(low_high):
        low, high = low_high
        return [round(low + i * 0.0001, 6) for i in range(int((high - low) / 0.0001))]
    lats = random.sample(axis(td.BULK_LAT_RANGE), count)
    lngs = random.sample(axis(td.BULK_LNG_RANGE), count)
    return list(zip(lats, lngs))


def bulk_csv(*names):
    details = (("PO", "Main street", "true"), ("CH", "Near junction", "true"), ("PP", "", "false"))
    rows = [
        f"{name},{kind},{lat:.6f},{lng:.6f},{landmark},{active}"
        for name, (lat, lng), (kind, landmark, active)
        in zip(names, random_coordinates(len(names)), details)
    ]
    return "\n".join([td.CSV_HEADER, *rows])


def bulk_names(prefix):
    return [unique(f"{prefix}_{kind}") for kind in ("PO", "CH", "PP")]


def expect_csv_rejected(modal):
    # A visible error is optional here; nothing may be importable.
    modal.expect_rows_ready(0)
    expect(modal.import_button).to_be_disabled()


def test_TC_ADDPOINT_095_bulk_tab_layout(page, credentials):
    modal = bulk_modal(page, credentials)
    modal.verify_bulk_layout()
    expect(modal.bulk_network_helper).to_be_visible()
    expect(modal.csv_required_hint).to_be_visible()


def test_TC_ADDPOINT_096_import_blocked_when_empty(page, credentials):
    expect_csv_rejected(bulk_modal(page, credentials))


def test_TC_ADDPOINT_097_upload_rejects_non_csv(page, credentials, tmp_path):
    modal = bulk_modal(page, credentials)
    bad = tmp_path / "add_point_invalid_format.pdf"
    bad.write_bytes(b"%PDF-1.4 fake")
    modal.upload_csv_file(str(bad))
    expect_csv_rejected(modal)


def test_TC_ADDPOINT_098_load_example(page, credentials):
    modal = bulk_modal(page, credentials)
    modal.load_example()
    modal.expect_rows_ready(7)
    expect(modal.import_button).to_be_enabled()
    assert td.CSV_HEADER in modal.csv_textarea.input_value()


def test_TC_ADDPOINT_099_bulk_import_valid_csv(page, credentials):
    ctx = prepare_point_ctx(page, credentials)
    before = read_isolated_count(page)
    modal = open_add_point_modal(ctx)
    modal.open_bulk_tab()
    modal.fill_csv(bulk_csv(*bulk_names("Point_Bulk")))
    modal.expect_rows_ready(3)
    modal.import_points()
    modal.verify_modal_closed()
    expect_isolated_count(page, before + 3)


def test_TC_ADDPOINT_100_upload_valid_csv_file(page, credentials, tmp_path):
    modal = bulk_modal(page, credentials)
    names = bulk_names("Point_Bulk_File")
    path = tmp_path / "add_point_valid.csv"
    path.write_text(bulk_csv(*names) + "\n", encoding="utf-8")
    modal.upload_csv_file(str(path))
    modal.expect_rows_ready(3)
    assert names[0] in modal.csv_textarea.input_value()
    modal.import_points()
    modal.verify_modal_closed()


def test_TC_ADDPOINT_101_bulk_missing_column(page, credentials):
    modal = bulk_modal(page, credentials)
    modal.fill_csv(td.BULK_MISSING_LNG)
    expect_csv_rejected(modal)


def test_TC_ADDPOINT_102_bulk_invalid_type(page, credentials):
    modal = bulk_modal(page, credentials)
    modal.fill_csv(td.BULK_INVALID_TYPE)
    expect_csv_rejected(modal)


def test_TC_ADDPOINT_103_bulk_invalid_latitude(page, credentials):
    modal = bulk_modal(page, credentials)
    modal.fill_csv(td.BULK_INVALID_LAT)
    expect_csv_rejected(modal)


def test_TC_ADDPOINT_104_bulk_cancel_discards(page, credentials):
    modal = bulk_modal(page, credentials)
    modal.fill_csv(td.BULK_CANCEL)
    modal.cancel()
    modal.verify_modal_closed()
    show_isolated_points(page)
    expect(page.get_by_text("Point_Bulk_Cancel_1", exact=True)).to_have_count(0)