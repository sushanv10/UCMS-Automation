"""
Network Explorer - Edit Point Details (TC_EDITPOINT_001 .. 101) - follows the test case sheet.

* Region / network / row are created only if missing. Tests that only check the
  form reuse points that already exist (their coordinates are remembered between
  runs; a point is added only if its marker is gone). Only tests that save a change
  get a new point, added at the first free spot of the map on every run.
* Skipped: TC_040 (a point without a network is not drawn on the map, so its
  Edit form cannot be opened from a marker) and TC_082 (delete case).
"""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from flows.edit_point_flow import (
    EditCtx,
    close_all_details,
    ensure_point,
    intercept_update,
    marker_shown_at,
    open_chamber,
    open_chamber_from_stack,
    open_details,
    open_details_at,
    open_edit_form,
    prepare_edit_ctx,
    reopen_chamber,
    reopen_details,
    relogin,
    replace_value,
    reselect_coverage,
    set_field,
)
from flows.point_details_flow import chamber_names, isolated_counts, read_stack
from flows.point_flow import (
    close_stack_popup,
    drag_modal_marker,
    hover_and_expect_point,
    open_stack_popup,
    read_isolated_count,
    watch_dialogs,
)
from test_data import edit_point_details_test_data as td
from utils.session import LOGIN_URL_PATTERN, expect_session_rejected

pytestmark = [pytest.mark.edit_point, pytest.mark.timeout(420)]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _prepare(page, credentials, *specs, other_network=False) -> EditCtx:
    ctx = prepare_edit_ctx(page, credentials, other_network=other_network)
    for spec in specs:
        ensure_point(ctx, spec)
    return ctx


def _edit(page, credentials, spec, *others, other_network=False) -> EditCtx:
    """The target is created last so that `others` are placed before it."""
    ctx = _prepare(page, credentials, *others, spec, other_network=other_network)
    open_details(ctx, spec)
    open_edit_form(ctx)
    return ctx


def _edit_cabinet(page, credentials, spec=td.CABINET) -> tuple[EditCtx, str]:
    ctx = _prepare(page, credentials, spec)
    cabinet = open_details(ctx, spec)
    open_edit_form(ctx)
    return ctx, cabinet


def _edit_chamber(page, credentials, spec=td.CABINET, index=0) -> tuple[EditCtx, str, str]:
    ctx = _prepare(page, credentials, spec)
    cabinet, chamber = open_chamber(ctx, spec, index)
    open_edit_form(ctx)
    return ctx, cabinet, chamber


def _expect_type(spec) -> str:
    return td.TYPE_LABEL[spec.type_code]


def _reload(ctx: EditCtx) -> None:
    ctx.page.reload()
    reselect_coverage(ctx)


def _verify_point_form(ctx: EditCtx, spec: td.EditPoint) -> None:
    ctx.edit.verify_form(
        name=spec.name, type_label=_expect_type(spec), network_id=ctx.network_id,
        landmark=spec.landmark,
    )


def _save_and_reopen(ctx: EditCtx, spec: td.EditPoint, name: str | None = None):
    """Save, check the confirmation and open the point's Point Details again."""
    ctx.edit.save()
    ctx.edit.verify_saved()
    reopen_details(ctx, spec, name)
    return ctx.point


def _tamper_save(ctx: EditCtx, *, url=None, body=None) -> dict:
    """Click Save with the update request changed on its way; returns what was sent."""
    seen = intercept_update(ctx.page, url=url, body=body)
    ctx.edit.save()
    for _ in range(40):
        if "status" in seen:
            break
        ctx.page.wait_for_timeout(250)
    ctx.page.unroute("**/*")
    assert "status" in seen, "No update request was sent"
    assert seen["sent"] != seen["original"] or seen["url"] != seen["original_url"], "Request was not changed"
    return seen


def _close_form(ctx: EditCtx) -> None:
    ctx.edit.cancel()
    ctx.edit.verify_modal_closed()
    close_all_details(ctx)



def _each_other_form(ctx: EditCtx, *, chamber_from_stack=False):
    """Open Edit forms for RMU, Pole, Household, POP, Box, Cabinet and Chamber."""

    for spec in td.OTHER_TYPES:
        open_details(ctx, spec)
        open_edit_form(ctx)
        yield _expect_type(spec)
        _close_form(ctx)

    if chamber_from_stack:
        open_chamber_from_stack(
            ctx,
            td.CABINET,
            index=td.CHAMBER_INDEX_FIRST,
        )
    else:
        open_chamber(
            ctx,
            td.CABINET,
            td.CHAMBER_INDEX_FIRST,
        )

    open_edit_form(ctx)
    yield td.TYPE_LABEL[td.TYPE_CHAMBER]
    _close_form(ctx)



# def _move_chamber(ctx: EditCtx, spec, index, dx, dy=0):
#     """Drag a cabinet chamber's marker and save; returns (cabinet, chamber, geo before, geo after)."""
#     cabinet, chamber = open_chamber(ctx, spec, index)
#     open_edit_form(ctx)
#     before = ctx.edit.geo_tuple()
#     drag_modal_marker(ctx.page, ctx.edit, dx, dy)
#     after = ctx.edit.geo_tuple()
#     ctx.edit.save()
#     ctx.edit.verify_saved()
#     return cabinet, chamber, before, after

def _move_chamber(ctx, spec, index, dx, dy=0, *, leave_cluster=False):
    cabinet, chamber = open_chamber_from_stack(ctx, spec, index=index)
    open_edit_form(ctx)
    if leave_cluster:
        zoom_out = ctx.edit.modal_container.locator(".leaflet-control-zoom-out")
        for _ in range(5):
            if "leaflet-disabled" in (zoom_out.get_attribute("class") or ""):
                break
            zoom_out.click()
            ctx.page.wait_for_timeout(200)
    before = ctx.edit.geo_tuple()
    drag_modal_marker(ctx.page, ctx.edit, dx, dy)
    after = ctx.edit.geo_tuple()
    ctx.edit.save()
    ctx.edit.verify_saved()
    return cabinet, chamber, before, after


def _geo_of(ctx, spec, index=None):
    if index is None:
        open_details(ctx, spec)
    else:
        open_chamber_from_stack(ctx, spec, index=index)
    open_edit_form(ctx)
    geo = ctx.edit.geo_tuple()
    _close_form(ctx)
    return geo


# def _geo_of(ctx: EditCtx, spec, index=None) -> tuple[float, float]:
#     """Geo Location in the Edit form of a cabinet (index None) or one of its chambers."""
#     if index is None:
#         open_details(ctx, spec)
#     else:
#         open_chamber(ctx, spec, index)
#     open_edit_form(ctx)
#     geo = ctx.edit.geo_tuple()
#     _close_form(ctx)
#     return geo


# ===========================================================================
# TC_001 - TC_005  Modal, title, layout, pre-filled data
# ===========================================================================
def test_TC_EDITPOINT_001_modal_opens_from_pencil(page, credentials):
    ctx = _edit(page, credentials, td.CHAMBER)
    ctx.edit.verify_title(td.CHAMBER.name)
    expect(ctx.point.modal_heading).to_be_visible()  # Point Details stays behind it


def test_TC_EDITPOINT_002_title_keeps_saved_name(page, credentials):
    e = _edit(page, credentials, td.CHAMBER).edit
    e.verify_title(td.CHAMBER.name)
    assert e.modal_heading.evaluate("el => getComputedStyle(el).fontWeight") in ("600", "700", "800", "bold")
    modal, heading, close = (x.bounding_box() for x in (e.modal_container, e.modal_heading, e.close_x))
    assert heading["x"] < modal["x"] + modal["width"] / 2 < close["x"], "Title is not top-left / X not top-right"
    e.set_name(td.NAME_UNSAVED)
    e.verify_title(td.CHAMBER.name)


def test_TC_EDITPOINT_003_default_layout(page, credentials):
    _edit(page, credentials, td.CHAMBER).edit.verify_default_layout()


def test_TC_EDITPOINT_004_fields_prefilled(page, credentials):
    ctx = _edit(page, credentials, td.CHAMBER)
    e = ctx.edit
    point_id = ctx.point.point_id_from_header()
    _verify_point_form(ctx, td.CHAMBER)
    expect(e.id_input).to_have_value(point_id)
    e.verify_geo_matches(ctx.geos[td.CHAMBER])
    e.verify_marker_centred()


def test_TC_EDITPOINT_005_prefilled_data_of_clicked_point(page, credentials):
    ctx = _edit(page, credentials, td.RMU, td.CHAMBER)
    _verify_point_form(ctx, td.RMU)
    expect(ctx.edit.modal_container).not_to_contain_text(td.CHAMBER.name)


# ===========================================================================
# TC_006 - TC_012  Edit form of each point type
# ===========================================================================
def test_TC_EDITPOINT_006_form_rmu(page, credentials):
    _verify_point_form(_edit(page, credentials, td.RMU), td.RMU)


def test_TC_EDITPOINT_007_form_pole(page, credentials):
    _verify_point_form(_edit(page, credentials, td.POLE), td.POLE)


def test_TC_EDITPOINT_008_form_household(page, credentials):
    _verify_point_form(_edit(page, credentials, td.HOUSEHOLD), td.HOUSEHOLD)


def test_TC_EDITPOINT_009_form_pop(page, credentials):
    _verify_point_form(_edit(page, credentials, td.POP), td.POP)


def test_TC_EDITPOINT_010_form_cabinet(page, credentials):
    ctx, cabinet = _edit_cabinet(page, credentials)
    ctx.edit.verify_form(
        name=cabinet, type_label=td.TYPE_LABEL[td.TYPE_CABINET], network_id=ctx.network_id,
        name_helper=td.HELPER_CABINET_NAME,
    )


def test_TC_EDITPOINT_011_form_box(page, credentials):
    ctx = _edit(page, credentials, td.BOX)
    name = ctx.edit.name_input.input_value()
    assert re.fullmatch(td.BOX_NAME_PATTERN, name), f"Box label {name!r}"
    ctx.edit.verify_form(
        name=name, type_label=td.TYPE_LABEL[td.TYPE_BOX], network_id=ctx.network_id,
        name_label=td.BOX_LABEL, name_helper=td.HELPER_BOX_LABEL,
    )



def test_TC_EDITPOINT_012_form_cabinet_chamber(page, credentials):
    ctx = _prepare(page, credentials, td.CABINET)

    _, chamber = open_chamber_from_stack(
        ctx,
        td.CABINET,
        index=0,
    )

    open_edit_form(ctx)

    ctx.edit.verify_form(
        name=chamber,
        type_label=td.TYPE_LABEL[td.TYPE_CHAMBER],
        network_id=ctx.network_id,
        name_helper=td.HELPER_CHAMBER_NAME,
    )



# ===========================================================================
# TC_013 - TC_014  ID
# ===========================================================================
def test_TC_EDITPOINT_013_id_is_read_only(page, credentials):
    e = _edit(page, credentials, td.CHAMBER).edit
    before = e.id_input.input_value()
    expect(e.id_input).to_be_disabled()
    e.type_into_disabled(e.id_input, td.TYPED_ID)
    expect(e.id_input).to_have_value(before)


def test_TC_EDITPOINT_014_tampered_id_is_rejected(page, credentials):
    ctx = _prepare(page, credentials, td.RMU_FRESH, td.CHAMBER_FRESH)
    open_details(ctx, td.RMU_FRESH)
    open_edit_form(ctx)
    rmu_id = ctx.edit.id_input.input_value()
    _close_form(ctx)

    open_details(ctx, td.CHAMBER_FRESH)
    open_edit_form(ctx)
    chamber_id = ctx.edit.id_input.input_value()
    ctx.edit.set_landmark(td.LANDMARK_TAMPER_ID)
    _tamper_save(
        ctx, url=lambda u: u.replace(chamber_id, rmu_id),
        body=lambda b: replace_value(b, chamber_id, rmu_id),
    )
    _reload(ctx)
    open_details(ctx, td.RMU_FRESH)
    expect(ctx.point.landmark_value).to_have_text(td.EM_DASH)  # the other point is untouched


# ===========================================================================
# TC_015 - TC_026  Point Name
# ===========================================================================
def test_TC_EDITPOINT_015_name_is_editable(page, credentials):
    e = _edit(page, credentials, td.CHAMBER).edit
    e.name_input.click()
    page.keyboard.press("End")
    page.keyboard.type(td.TYPED_APPENDIX)
    expect(e.name_input).to_have_value(td.CHAMBER.name + td.TYPED_APPENDIX)
    for _ in td.TYPED_APPENDIX:
        page.keyboard.press("Backspace")
    expect(e.name_input).to_have_value(td.CHAMBER.name)
    expect(e.name_input).to_be_enabled()


def test_TC_EDITPOINT_016_rename_point(page, credentials):
    ctx = _edit(page, credentials, td.NAME_UPDATE)
    point_id = ctx.edit.id_input.input_value()
    ctx.edit.set_name(td.NAME_UPDATED)
    d = _save_and_reopen(ctx, td.NAME_UPDATE, td.NAME_UPDATED)
    d.verify_point_title(td.NAME_UPDATED, point_id)


def _blocked_empty_name(ctx: EditCtx, value: str) -> None:
    e = ctx.edit
    before = e.values()
    e.set_name(value)
    e.save()
    expect(e.name_required_error).to_be_visible()
    expect(e.modal_heading).to_be_visible()
    assert {**e.values(), "name": before["name"]} == before, "Another field changed"
    e.cancel()
    expect(ctx.point.modal_heading).to_contain_text(td.CHAMBER.name)  # the point is unchanged


def test_TC_EDITPOINT_017_empty_name_blocks_save(page, credentials):
    _blocked_empty_name(_edit(page, credentials, td.CHAMBER), "")


def test_TC_EDITPOINT_018_whitespace_name_blocks_save(page, credentials):
    _blocked_empty_name(_edit(page, credentials, td.CHAMBER), td.NAME_SPACES)


def test_TC_EDITPOINT_019_unchanged_name_saves_landmark(page, credentials):
    ctx = _edit(page, credentials, td.UNCHANGED_NAME)
    ctx.edit.set_landmark(td.LANDMARK_FUEL)
    ctx.edit.save()
    expect(ctx.edit.name_required_error).to_have_count(0)
    ctx.edit.verify_saved()
    reopen_details(ctx, td.UNCHANGED_NAME)
    expect(ctx.point.landmark_value).to_have_text(td.LANDMARK_FUEL)


def test_TC_EDITPOINT_020_name_of_255_characters(page, credentials):
    ctx = _edit(page, credentials, td.MAX_LENGTH)
    ctx.edit.set_name(td.NAME_LONG)
    d = _save_and_reopen(ctx, td.MAX_LENGTH, td.NAME_LONG)
    assert d.point_name_from_header() == td.NAME_LONG


def test_TC_EDITPOINT_021_name_over_255_characters(page, credentials):
    e = _edit(page, credentials, td.CHAMBER).edit
    e.set_name(td.NAME_TOO_LONG_VALUE)
    if len(e.name_input.input_value()) <= 255:  # the field stops accepting characters at 255
        return
    e.save()
    expect(e.name_too_long_error).to_be_visible()
    expect(e.modal_heading).to_be_visible()


def _rename_and_reopen(page, credentials, spec, typed, shown=None):
    """Type `typed` as the name, save and reopen Point Details; the title shows `shown`."""
    shown = typed if shown is None else shown
    ctx = _edit(page, credentials, spec)
    ctx.edit.set_name(typed)
    d = _save_and_reopen(ctx, spec, shown)
    assert d.point_name_from_header() == shown
    return d


def test_TC_EDITPOINT_022_script_name_is_plain_text(page, credentials):
    dialogs = watch_dialogs(page)
    _rename_and_reopen(page, credentials, td.SCRIPT_NAME, td.SCRIPT_TAG_PAYLOAD)
    expect(page.locator("script", has_text="alert(1)")).to_have_count(0)
    assert not dialogs, f"Script payload was executed: {dialogs}"


def test_TC_EDITPOINT_023_sql_name_is_plain_text(page, credentials):
    _rename_and_reopen(page, credentials, td.SQL_NAME, td.SQL_QUOTE_PAYLOAD)
    expect(page.get_by_role("alert")).to_have_count(0)


def test_TC_EDITPOINT_024_name_is_trimmed(page, credentials):
    _rename_and_reopen(page, credentials, td.TRIM_NAME, td.NAME_PADDED, td.NAME_TRIMMED)


def test_TC_EDITPOINT_025_single_character_name(page, credentials):
    _rename_and_reopen(page, credentials, td.SINGLE_CHAR, td.NAME_SINGLE_CHAR)


def test_TC_EDITPOINT_026_duplicate_name_is_accepted(page, credentials):
    ctx = _prepare(page, credentials, td.DUPLICATE_EXISTING, td.DUPLICATE_TEST)
    open_details(ctx, td.DUPLICATE_TEST)
    open_edit_form(ctx)
    ctx.edit.set_name(td.DUPLICATE_EXISTING.name)
    ctx.edit.save()
    ctx.edit.verify_saved()
    ids = []
    for spec in (td.DUPLICATE_TEST, td.DUPLICATE_EXISTING):
        reopen_details(ctx, spec, td.DUPLICATE_EXISTING.name)
        ids.append(ctx.point.point_id_from_header())
    assert ids[0] != ids[1], "Both points have the same ID"


# ===========================================================================
# TC_027 - TC_031  Names that cannot be edited
# ===========================================================================
def test_TC_EDITPOINT_027_cabinet_name_is_disabled(page, credentials):
    ctx, cabinet = _edit_cabinet(page, credentials)
    e = ctx.edit
    expect(e.helper(td.HELPER_CABINET_NAME)).to_be_visible()
    expect(e.name_input).to_be_disabled()
    e.type_into_disabled(e.name_input, td.TYPED_CABINET_NAME)
    expect(e.name_input).to_have_value(cabinet)


def test_TC_EDITPOINT_028_box_label_is_disabled(page, credentials):
    e = _edit(page, credentials, td.BOX).edit
    name = e.name_input.input_value()
    assert re.fullmatch(td.BOX_NAME_PATTERN, name), f"Box label {name!r}"
    expect(e.label(td.BOX_LABEL)).to_be_visible()
    expect(e.helper(td.HELPER_BOX_LABEL)).to_be_visible()
    expect(e.name_input).to_be_disabled()
    e.type_into_disabled(e.name_input, td.TYPED_BOX_LABEL)
    expect(e.name_input).to_have_value(name)


def test_TC_EDITPOINT_029_cabinet_chamber_name_is_disabled(page, credentials):
    ctx = _prepare(page, credentials, td.CABINET)

    _, chamber = open_chamber_from_stack(
        ctx,
        td.CABINET,
        index=td.CHAMBER_INDEX_FIRST,
    )

    open_edit_form(ctx)

    e = ctx.edit

    expect(e.helper(td.HELPER_CHAMBER_NAME)).to_be_visible()
    expect(e.name_input).to_be_disabled()

    e.type_into_disabled(e.name_input, td.TYPED_CHAMBER_NAME)

    expect(e.name_input).to_have_value(chamber)



def test_TC_EDITPOINT_030_tampered_cabinet_name_is_rejected(page, credentials):
    ctx, cabinet = _edit_cabinet(page, credentials, td.CABINET_FRESH)
    ctx.edit.set_landmark(td.LANDMARK_TAMPER_CABINET)
    _tamper_save(ctx, body=lambda b: set_field(b, ("label", "name", "point_name"), td.NAME_CABINET_TAMPER))
    _reload(ctx)
    assert open_details(ctx, td.CABINET_FRESH) == cabinet


def test_TC_EDITPOINT_031_tampered_box_label_is_rejected(page, credentials):
    ctx = _edit(page, credentials, td.BOX_FRESH)
    box = ctx.edit.name_input.input_value()
    ctx.edit.set_landmark(td.LANDMARK_TAMPER_BOX)
    _tamper_save(ctx, body=lambda b: set_field(b, ("label", "name", "point_name"), td.NAME_BOX_TAMPER))
    _reload(ctx)
    assert open_details(ctx, td.BOX_FRESH) == box


# ===========================================================================
# TC_032 - TC_035  Type
# ===========================================================================
def test_TC_EDITPOINT_032_type_is_preselected(page, credentials):
    e = _edit(page, credentials, td.CHAMBER).edit
    expect(e.type_select.locator("option:checked")).to_have_text(td.TYPE_LABEL[td.TYPE_CHAMBER])


def test_TC_EDITPOINT_033_type_cannot_be_changed(page, credentials):
    e = _edit(page, credentials, td.CHAMBER).edit
    expect(e.type_select).to_be_disabled()
    e.type_into_disabled(e.type_select, td.TYPE_LABEL[td.TAMPERED_TYPE])
    page.keyboard.press("Enter")
    assert e.type_text() == td.TYPE_LABEL[td.TYPE_CHAMBER]



def test_TC_EDITPOINT_034_type_cannot_be_changed_for_any_type(page, credentials):
    ctx = _prepare(page, credentials, *td.OTHER_TYPES)

    for type_label in _each_other_form(ctx, chamber_from_stack=True):
        expect(ctx.edit.type_select).to_be_disabled()

        ctx.edit.type_into_disabled(
            ctx.edit.type_select,
            td.TYPE_LABEL[td.TAMPERED_TYPE],
        )

        assert ctx.edit.type_text() == type_label



def test_TC_EDITPOINT_035_tampered_type_is_rejected(page, credentials):
    ctx = _edit(page, credentials, td.TYPE_TAMPER)
    ctx.edit.set_landmark(td.LANDMARK_TAMPER_TYPE)
    _tamper_save(ctx, body=lambda b: set_field(b, ("type", "type_code", "point_type"), td.TAMPERED_TYPE))
    _reload(ctx)
    open_details(ctx, td.TYPE_TAMPER)
    expect(ctx.point.type_value).to_have_text(td.TYPE_LABEL[td.TYPE_CHAMBER])
    close_all_details(ctx)
    hover_and_expect_point(ctx, td.TYPE_TAMPER.name, td.TYPE_CHAMBER)  # the marker keeps its icon


# ===========================================================================
# TC_036 - TC_040  Network
# ===========================================================================
def test_TC_EDITPOINT_036_network_shows_id_and_name(page, credentials):
    ctx = _edit(page, credentials, td.CHAMBER)
    expect(ctx.edit.network_select.locator("option:checked")).to_have_text(
        f"{ctx.network_id}{td.NETWORK_SEPARATOR}{td.NETWORK_NAME}"
    )


def test_TC_EDITPOINT_037_network_cannot_be_changed_chamber(page, credentials):
    ctx = _edit(page, credentials, td.CHAMBER, other_network=True)
    e = ctx.edit
    expect(e.network_select).to_be_disabled()
    e.type_into_disabled(e.network_select, td.ATTEMPT_OTHER_NETWORK)
    page.keyboard.press("Enter")
    assert e.network_text() == f"{ctx.network_id}{td.NETWORK_SEPARATOR}{td.NETWORK_NAME}"


def test_TC_EDITPOINT_038_tampered_network_is_rejected(page, credentials):
    ctx = _edit(page, credentials, td.NETWORK_TAMPER, other_network=True)
    other_id = ctx.edit.network_id_of(td.NETWORK_OTHER)
    ctx.edit.set_landmark(td.LANDMARK_TAMPER_NETWORK)
    _tamper_save(ctx, body=lambda b: set_field(b, ("network_id", "network"), other_id))
    _reload(ctx)
    open_details(ctx, td.NETWORK_TAMPER)
    expect(ctx.point.associated_network_value).to_have_text(td.NETWORK_NAME)


def test_TC_EDITPOINT_039_network_cannot_be_changed_for_any_type(page, credentials):
    ctx = _prepare(page, credentials, *td.OTHER_TYPES, other_network=True)

    expected = f"{ctx.network_id}{td.NETWORK_SEPARATOR}{td.NETWORK_NAME}"

    for type_label in _each_other_form(ctx, chamber_from_stack=True):
        expect(ctx.edit.network_select).to_be_disabled()

        # Verify the original Network value remains unchanged.
        assert ctx.edit.network_text() == expected, (
            f"Network changed for {type_label}. "
            f"Expected: {expected}, "
            f"Actual: {ctx.edit.network_text()}"
        )

        # print("\nNetwork field diagnostic:")
        # print("Tag:", ctx.edit.network_select.evaluate("(el) => el.tagName"))
        # print("Disabled:", ctx.edit.network_select.is_disabled())
        # print("Disabled attribute:", ctx.edit.network_select.get_attribute("disabled"))
        # print("Selected value:", ctx.edit.network_select.input_value())
        # print("Options:", ctx.edit.network_select.locator("option").all_text_contents())

        # Verify the disabled combobox cannot be opened.
        ctx.edit.network_select.click(force=True)
        expect(ctx.edit.network_select).to_be_disabled()

        assert ctx.edit.network_text() == expected


@pytest.mark.skip(
    reason="A point without a network is not drawn on the map (isolated points follow the "
    "selected network), so its Edit form cannot be opened from a marker"
)
def test_TC_EDITPOINT_040_point_without_network():
    pass


# ===========================================================================
# TC_041 - TC_052  Landmark
# ===========================================================================
def test_TC_EDITPOINT_041_landmark_prefilled(page, credentials):
    e = _edit(page, credentials, td.LANDMARK_EXISTING).edit
    expect(e.landmark_input).to_have_value(td.LANDMARK_BANK)


def test_TC_EDITPOINT_042_landmark_empty_without_value(page, credentials):
    e = _edit(page, credentials, td.CHAMBER).edit
    expect(e.landmark_input).to_have_value("")
    e.landmark_input.click()
    page.keyboard.press("End")
    expect(e.landmark_input).to_have_value("")


def _landmark_after_save(page, credentials, spec, typed, shown=None):
    """Type a Landmark, save, reopen Point Details and check what it shows."""
    ctx = _edit(page, credentials, spec)
    ctx.edit.set_landmark(typed)
    d = _save_and_reopen(ctx, spec)
    expect(d.landmark_value).to_have_text(typed if shown is None else shown)
    return ctx


def test_TC_EDITPOINT_043_landmark_updated(page, credentials):
    _landmark_after_save(page, credentials, td.LANDMARK_UPDATE, td.LANDMARK_FUEL)


def test_TC_EDITPOINT_044_landmark_cleared(page, credentials):
    _landmark_after_save(page, credentials, td.LANDMARK_CLEAR, "", td.EM_DASH)


def test_TC_EDITPOINT_045_html_landmark_is_plain_text(page, credentials):
    dialogs = watch_dialogs(page)
    _landmark_after_save(page, credentials, td.LANDMARK_SCRIPT, td.IMG_ONERROR_PAYLOAD)
    expect(page.locator('img[src="x"]')).to_have_count(0)
    assert not dialogs, f"Landmark payload was executed: {dialogs}"


def test_TC_EDITPOINT_046_sql_landmark_is_plain_text(page, credentials):
    _landmark_after_save(page, credentials, td.LANDMARK_SQL, td.SQL_QUOTE_PAYLOAD)


def test_TC_EDITPOINT_047_long_landmark(page, credentials):
    ctx = _edit(page, credentials, td.LANDMARK_LONG_POINT)
    e = ctx.edit
    e.set_landmark(td.LANDMARK_LONG)
    e.save()
    page.wait_for_timeout(1500)
    if e.modal_heading.is_visible():  # refused: a clear message and nothing saved
        expect(
            e.modal_container.get_by_text(re.compile(r"characters|too long|greater than", re.I)).first
        ).to_be_visible()
    else:  # saved in full
        expect(e.saved_toast).to_be_visible()
        reopen_details(ctx, td.LANDMARK_LONG_POINT)
        expect(ctx.point.landmark_value).to_have_text(td.LANDMARK_LONG)


def test_TC_EDITPOINT_048_landmark_is_trimmed(page, credentials):
    _landmark_after_save(page, credentials, td.LANDMARK_TRIM, td.LANDMARK_FUEL_PADDED, td.LANDMARK_FUEL)


def test_TC_EDITPOINT_049_nepali_landmark(page, credentials):
    ctx = _landmark_after_save(page, credentials, td.LANDMARK_NEPALI_POINT, td.LANDMARK_NEPALI)
    open_edit_form(ctx)
    expect(ctx.edit.landmark_input).to_have_value(td.LANDMARK_NEPALI)


def test_TC_EDITPOINT_050_landmark_follows_marker(page, credentials):
    ctx = _edit(page, credentials, td.LANDMARK_AUTO)
    e = ctx.edit
    expect(e.landmark_input).to_have_value(td.LANDMARK_BANK)
    drag_modal_marker(page, e, td.DRAG_PX_LANDMARK)
    expect(e.landmark_input).not_to_have_value(td.LANDMARK_BANK, timeout=10000)
    detected = e.landmark_input.input_value()
    ctx.geos[td.LANDMARK_AUTO] = e.geo_tuple()
    d = _save_and_reopen(ctx, td.LANDMARK_AUTO)
    expect(d.landmark_value).to_have_text(detected)


def test_TC_EDITPOINT_051_cabinet_landmark(page, credentials):
    ctx, cabinet = _edit_cabinet(page, credentials, td.CABINET_FRESH)
    ctx.edit.set_landmark(td.LANDMARK_FUEL)
    ctx.edit.save()
    ctx.edit.verify_saved()
    assert reopen_details(ctx, td.CABINET_FRESH) == cabinet
    expect(ctx.point.landmark_value).to_have_text(td.LANDMARK_FUEL)
    expect(ctx.point.chamber_badge(cabinet)).to_contain_text(
        f"{td.CHAMBERS_PER_CABINET} / {td.CHAMBERS_PER_CABINET}"
    )

def test_TC_EDITPOINT_052_box_landmark(page, credentials):
    ctx = _edit(page, credentials, td.BOX_FRESH)
    box = ctx.edit.name_input.input_value()
    ctx.edit.set_landmark(td.LANDMARK_FUEL)
    ctx.edit.save()
    ctx.edit.verify_saved()
    assert reopen_details(ctx, td.BOX_FRESH) == box
    expect(ctx.point.landmark_value).to_have_text(td.LANDMARK_FUEL)


# ===========================================================================
# TC_053 - TC_064  Geo Location and map
# ===========================================================================
def test_TC_EDITPOINT_053_geo_shows_exact_saved_coordinates(page, credentials):
    ctx = _edit(page, credentials, td.GEO_PREFILL)
    e = ctx.edit
    e.verify_geo_matches(ctx.geos[td.GEO_PREFILL])
    for part in e.geo_value().split(","):
        assert len(part.strip().split(".")[1]) >= td.GEO_MIN_DECIMALS, f"Too few decimals in {part!r}"
    e.verify_marker_centred()


def test_TC_EDITPOINT_054_dragging_marker_updates_geo(page, credentials):
    e = _edit(page, credentials, td.GEO_DRAG).edit
    before = e.geo_tuple()
    drag_modal_marker(page, e, td.DRAG_PX_SMALL)
    after = e.geo_tuple()
    assert after[1] > before[1], "Longitude did not increase"
    assert abs(after[0] - before[0]) < 0.001, "Latitude changed too much"


def test_TC_EDITPOINT_055_map_click_moves_marker(page, credentials):
    e = _edit(page, credentials, td.GEO_CLICK).edit
    before = e.geo_tuple()
    box = e.map_container.bounding_box()
    e.map_container.click(position={"x": box["width"] * td.MAP_CLICK[0], "y": box["height"] * td.MAP_CLICK[1]})
    page.wait_for_timeout(500)
    assert e.geo_tuple() != before, "Geo Location did not change"


def test_TC_EDITPOINT_056_go_moves_marker_to_typed_coordinates(page, credentials):
    e = _edit(page, credentials, td.GEO_GO).edit
    e.go_to_geo(td.GEO_GO_TARGET)
    e.verify_geo_matches((27.700769, 85.300140))
    e.verify_marker_centred()


def _rejected_geo(page, credentials, typed: str, message, *, save=False):
    ctx = _edit(page, credentials, td.CHAMBER)
    e = ctx.edit
    before, geo_before = e.marker_on_map(), e.geo_value()
    e.go_to_geo(typed)
    expect(page.get_by_text(message).first).to_be_visible()
    after = e.marker_on_map()
    assert abs(after[0] - before[0]) < 2 and abs(after[1] - before[1]) < 2, "Marker moved"
    if save:
        e.save()
        expect(e.modal_heading).to_be_visible()  # the invalid location is not saved
    return geo_before


def test_TC_EDITPOINT_057_invalid_coordinate_format(page, credentials):
    _rejected_geo(page, credentials, td.GEO_INVALID_FORMAT, td.GEO_FORMAT_ERROR)


def test_TC_EDITPOINT_058_coordinates_out_of_range(page, credentials):
    _rejected_geo(page, credentials, td.GEO_OUT_OF_RANGE, td.LATITUDE_RANGE)


def test_TC_EDITPOINT_059_longitude_out_of_range(page, credentials):
    _rejected_geo(page, credentials, td.GEO_BAD_LONGITUDE, td.LONGITUDE_RANGE, save=True)
    

def test_TC_EDITPOINT_060_unchanged_location_does_not_drift(page, credentials):
    ctx = _edit(page, credentials, td.GEO_UNCHANGED)
    created = ctx.edit.geo_value()
    ctx.edit.set_landmark(td.LANDMARK_FUEL)
    _save_and_reopen(ctx, td.GEO_UNCHANGED)
    open_edit_form(ctx)
    assert ctx.edit.geo_value() == created, "Coordinates drifted"
    ctx.edit.verify_geo_matches(ctx.geos[td.GEO_UNCHANGED])


def test_TC_EDITPOINT_061_dragged_location_is_saved(page, credentials):
    ctx = _edit(page, credentials, td.LOCATION_SAVE)
    e = ctx.edit
    old = ctx.geos[td.LOCATION_SAVE]
    drag_modal_marker(page, e, td.DRAG_PX_LOCATION)
    new = e.geo_tuple()
    assert new != old
    e.save()
    e.verify_saved()
    close_all_details(ctx)
    assert marker_shown_at(ctx, new), "No marker at the new position"
    for _ in range(20):  # the old pin leaves once the points are reloaded
        if not marker_shown_at(ctx, old):
            break
        page.wait_for_timeout(500)
    else:
        pytest.fail("A marker is still at the old position")
    ctx.geos[td.LOCATION_SAVE] = new
    open_details(ctx, td.LOCATION_SAVE)
    open_edit_form(ctx)
    e.verify_geo_matches(new)


def test_TC_EDITPOINT_062_zoom_controls(page, credentials):
    e = _edit(page, credentials, td.CHAMBER).edit

    def zoom_after(action) -> int:
        action()
        page.wait_for_timeout(900)
        return e.zoom_level()

    start = e.zoom_level()
    zoomed_in = start
    for _ in range(td.ZOOM_CLICKS):
        zoomed_in = zoom_after(e.zoom_in_button.click)
    assert zoomed_in > start, "Zoom in buttons did nothing"
    zoomed_out = zoomed_in
    for _ in range(td.ZOOM_CLICKS):
        zoomed_out = zoom_after(e.zoom_out_button.click)
    assert zoomed_out < zoomed_in, "Zoom out buttons did nothing"
    e.map_container.hover()
    wheel_in = zoomed_out
    for _ in range(td.WHEEL_NOTCHES):
        wheel_in = zoom_after(lambda: page.mouse.wheel(0, -120))
    assert wheel_in > zoomed_out, "Mouse wheel did not zoom in"
    wheel_out = wheel_in
    for _ in range(td.WHEEL_NOTCHES):
        wheel_out = zoom_after(lambda: page.mouse.wheel(0, 120))
    assert wheel_out < wheel_in, "Mouse wheel did not zoom out"
    e.verify_marker_centred(0.35)


def test_TC_EDITPOINT_063_fullscreen_keeps_marker_changes(page, credentials):
    ctx = _edit(page, credentials, td.FULLSCREEN)
    e = ctx.edit
    small = e.map_container.bounding_box()
    e.fullscreen_button.click()
    page.wait_for_timeout(700)
    assert e.map_container.bounding_box()["width"] > small["width"], "Map did not expand"
    before = e.geo_tuple()
    drag_modal_marker(page, e, td.DRAG_PX_SMALL)
    e.fullscreen_button.click()
    page.wait_for_timeout(700)
    after = e.geo_tuple()
    assert after[1] > before[1], "Marker move in fullscreen was lost"
    ctx.geos[td.FULLSCREEN] = after
    e.save()
    e.verify_saved()
    reopen_details(ctx, td.FULLSCREEN)
    open_edit_form(ctx)
    e.verify_geo_matches(after)


def test_TC_EDITPOINT_064_nearby_points_shown_for_context(page, credentials):
    e = _edit(page, credentials, td.CHAMBER, td.RMU).edit
    for _ in range(2):
        e.zoom_in_button.click()
        page.wait_for_timeout(700)
    expect(e.reference_markers.first).to_be_visible()


# ===========================================================================
# TC_065 - TC_069  Active
# ===========================================================================
def test_TC_EDITPOINT_065_active_checked(page, credentials):
    expect(_edit(page, credentials, td.CHAMBER).edit.active_checkbox).to_be_checked()


def test_TC_EDITPOINT_066_active_unchecked(page, credentials):
    expect(_edit(page, credentials, td.INACTIVE).edit.active_checkbox).not_to_be_checked()


def test_TC_EDITPOINT_067_active_toggles_on_click(page, credentials):
    box = _edit(page, credentials, td.CHAMBER).edit.active_checkbox
    box.click()
    expect(box).not_to_be_checked()
    box.click()
    expect(box).to_be_checked()


def test_TC_EDITPOINT_068_point_made_inactive(page, credentials):
    ctx = _edit(page, credentials, td.ACTIVE_OFF)
    ctx.edit.active_checkbox.uncheck()
    d = _save_and_reopen(ctx, td.ACTIVE_OFF)
    expect(d.status_value).to_have_text(td.STATUS_INACTIVE)


def test_TC_EDITPOINT_069_point_made_active(page, credentials):
    ctx = _edit(page, credentials, td.ACTIVE_ON)
    expect(ctx.edit.active_checkbox).not_to_be_checked()
    ctx.edit.active_checkbox.check()
    d = _save_and_reopen(ctx, td.ACTIVE_ON)
    expect(d.status_value).to_have_text(td.STATUS_ACTIVE)


# ===========================================================================
# TC_070 - TC_076  Closing and validation
# ===========================================================================
def test_TC_EDITPOINT_070_x_closes_without_saving(page, credentials):
    ctx = _edit(page, credentials, td.CHAMBER)
    ctx.edit.set_name(td.NAME_CLOSE_ICON)
    ctx.edit.close_via_x()
    ctx.edit.verify_modal_closed()
    expect(ctx.point.modal_heading).to_contain_text(td.CHAMBER.name)
    reopen_details(ctx, td.CHAMBER)
    expect(ctx.point.modal_heading).to_contain_text(td.CHAMBER.name)


def test_TC_EDITPOINT_071_cancel_discards_changes(page, credentials):
    ctx = _edit(page, credentials, td.CHAMBER)
    e = ctx.edit
    original = e.values()
    e.set_name(td.NAME_CANCEL)
    e.set_landmark(td.LANDMARK_UNSAVED)
    e.go_to_geo(td.GEO_GO_TARGET)
    e.active_checkbox.uncheck()
    e.cancel()
    e.verify_modal_closed()
    reopen_details(ctx, td.CHAMBER)
    open_edit_form(ctx)
    assert e.values() == original, "Cancelled changes were kept"


def test_TC_EDITPOINT_072_escape_closes_without_saving(page, credentials):
    ctx = _edit(page, credentials, td.CHAMBER)
    ctx.edit.set_landmark(td.LANDMARK_ESCAPE)
    page.keyboard.press("Escape")
    ctx.edit.verify_modal_closed()
    reopen_details(ctx, td.CHAMBER)
    open_edit_form(ctx)
    expect(ctx.edit.landmark_input).to_have_value("")


def test_TC_EDITPOINT_073_cleared_name_keeps_other_edits(page, credentials):
    e = _edit(page, credentials, td.VALIDATION).edit
    e.set_name("")
    e.set_landmark(td.LANDMARK_VALIDATION)
    e.active_checkbox.uncheck()
    e.save()
    expect(e.name_required_error).to_be_visible()
    expect(e.required_errors).to_have_count(1)  # Type and Network are read-only
    expect(e.modal_heading).to_be_visible()
    expect(e.landmark_input).to_have_value(td.LANDMARK_VALIDATION)
    expect(e.active_checkbox).not_to_be_checked()


def test_TC_EDITPOINT_074_error_disappears_when_name_is_typed(page, credentials):
    e = _edit(page, credentials, td.CHAMBER).edit
    e.set_name("")
    e.save()
    expect(e.name_required_error).to_be_visible()
    e.name_input.click()
    page.keyboard.type(td.NAME_VALID_AFTER_ERROR)
    expect(e.name_input).to_have_value(td.NAME_VALID_AFTER_ERROR)
    expect(e.name_required_error).to_have_count(0)


def test_TC_EDITPOINT_075_required_indicator_only_on_name(page, credentials):
    e = _edit(page, credentials, td.CHAMBER).edit
    for label in td.FORM_LABELS:
        has_asterisk = "*" in e.label_text(label)
        assert has_asterisk == (label == td.NAME_LABEL), f"Asterisk on '{label}': {has_asterisk}"


def test_TC_EDITPOINT_076_save_without_changes(page, credentials):
    ctx = _edit(page, credentials, td.NO_CHANGE)
    original = ctx.edit.values()
    ctx.edit.save()
    ctx.edit.verify_saved()
    reopen_details(ctx, td.NO_CHANGE)
    open_edit_form(ctx)
    assert ctx.edit.values() == original, "A no-op save changed the point"


# ===========================================================================
# TC_077 - TC_084  Saving: loading, double click, notification, failures
# ===========================================================================
def test_TC_EDITPOINT_077_save_shows_loading_state(page, credentials):
    ctx = _edit(page, credentials, td.LOADING)
    e = ctx.edit
    seen = intercept_update(page, delay_ms=3000)
    e.set_landmark(td.LANDMARK_LOADING)
    e.save()
    expect(e.save_button).to_have_text(td.LOADING_BUTTON)
    expect(e.save_button).to_be_disabled()
    e.save_button.click(force=True)
    e.verify_saved()
    assert len(seen["requests"]) == 1, "A second request was sent while the first was pending"


def test_TC_EDITPOINT_078_double_click_sends_one_request(page, credentials):
    ctx = _edit(page, credentials, td.DOUBLE_CLICK)
    before = read_isolated_count(page)
    seen = intercept_update(page)
    ctx.edit.set_name(td.NAME_DUPLICATE_UPDATED)
    ctx.edit.save_button.dblclick()
    ctx.edit.verify_saved()
    close_all_details(ctx)
    assert len(seen["requests"]) == 1, f"{len(seen['requests'])} update requests were sent"
    assert read_isolated_count(page) == before, "A point was added"


def test_TC_EDITPOINT_079_success_notification(page, credentials):
    ctx = _edit(page, credentials, td.NOTIFICATION)
    ctx.edit.set_name(td.NAME_NOTIFICATION_UPDATED)
    ctx.edit.save()
    expect(ctx.edit.saved_toast).to_be_visible(timeout=15000)


def test_TC_EDITPOINT_080_offline_save_keeps_input(page, credentials):
    e = _edit(page, credentials, td.OFFLINE).edit
    e.set_landmark(td.LANDMARK_OFFLINE)
    e.set_name(td.NAME_OFFLINE_UPDATED)
    page.context.set_offline(True)
    try:
        e.save()
        expect(e.no_network_error.or_(e.alert).first).to_be_visible(timeout=15000)
    finally:
        page.context.set_offline(False)
    expect(e.modal_heading).to_be_visible()
    expect(e.name_input).to_have_value(td.NAME_OFFLINE_UPDATED)
    expect(e.landmark_input).to_have_value(td.LANDMARK_OFFLINE)


def test_TC_EDITPOINT_081_update_targets_the_same_point(page, credentials):
    ctx = _edit(page, credentials, td.PAYLOAD)
    e = ctx.edit
    point_id = e.id_input.input_value()
    before = read_isolated_count(page)
    seen = intercept_update(page)
    e.set_landmark(td.LANDMARK_PAYLOAD)
    e.save()
    e.verify_saved()
    close_all_details(ctx)
    page.unroute("**/*")
    assert any(point_id in url for _, url in seen["requests"]) or point_id in str(seen["original"]), (
        f"Update request does not carry {point_id}"
    )
    assert read_isolated_count(page) == before, "A new point was created"


@pytest.mark.skip(reason="Delete case needing a second session, not automated (TC_082)")
def test_TC_EDITPOINT_082_point_deleted_by_other_session():
    pass


def test_TC_EDITPOINT_083_session_cleared_while_open(page, credentials):
    ctx = _edit(page, credentials, td.CHAMBER)
    ctx.edit.set_landmark(td.LANDMARK_SESSION)
    ctx.explorer.clear_session_data()
    ctx.edit.save()
    try:
        expect_session_rejected(page, ctx.edit.unauthenticated_message, toast_timeout=8000, redirect_timeout=5000)
    except AssertionError:
        page.reload(wait_until="domcontentloaded")
        expect(page).to_have_url(LOGIN_URL_PATTERN, timeout=15000)


def test_TC_EDITPOINT_084_reopened_form_shows_saved_values(page, credentials):
    ctx = _edit(page, credentials, td.REOPEN)
    ctx.edit.set_name(td.NAME_REOPEN_UPDATED)
    ctx.edit.set_landmark(td.LANDMARK_REOPEN)
    ctx.edit.save()
    ctx.edit.verify_saved()
    reopen_details(ctx, td.REOPEN, td.NAME_REOPEN_UPDATED)
    open_edit_form(ctx)
    expect(ctx.edit.name_input).to_have_value(td.NAME_REOPEN_UPDATED)
    expect(ctx.edit.landmark_input).to_have_value(td.LANDMARK_REOPEN)


# ===========================================================================
# TC_085 - TC_088  Fresh data, focus, tab order, permission
# ===========================================================================
def test_TC_EDITPOINT_085_other_point_opens_with_fresh_data(page, credentials):
    ctx = _prepare(page, credentials, td.CHAMBER, td.POP_WITH_LANDMARK)
    open_details(ctx, td.CHAMBER)
    open_edit_form(ctx)
    chamber_id = ctx.edit.id_input.input_value()
    _close_form(ctx)

    open_details(ctx, td.POP_WITH_LANDMARK)
    open_edit_form(ctx)
    e = ctx.edit
    _verify_point_form(ctx, td.POP_WITH_LANDMARK)
    expect(e.id_input).not_to_have_value(chamber_id)
    expect(e.modal_container).not_to_contain_text(td.CHAMBER.name)


def test_TC_EDITPOINT_086_name_field_is_focused(page, credentials):
    e = _edit(page, credentials, td.CHAMBER).edit
    expect(e.name_input).to_be_focused()
    page.keyboard.type(td.TYPED_FIRST_CHARACTER)
    expect(e.name_input).to_have_value(re.compile(re.escape(td.TYPED_FIRST_CHARACTER)))


def test_TC_EDITPOINT_087_tab_order(page, credentials):
    e = _edit(page, credentials, td.CHAMBER).edit
    e.name_input.click()
    order = list(dict.fromkeys(e._tab_focus_order(e.tab_stops, td.TAB_PRESSES)))
    assert order[0] == "name" and order[1:] == list(td.TAB_ORDER), f"Focus order was {order}"
    assert e.modal_container.evaluate("el => el.contains(document.activeElement)"), "Focus left the modal"


def test_TC_EDITPOINT_088_restricted_user_cannot_edit(page, credentials, restricted_credentials):
    ctx = _prepare(page, credentials, td.RESTRICTED)
    relogin(ctx, restricted_credentials)
    open_details(ctx, td.RESTRICTED)
    open_edit_form(ctx)
    ctx.edit.set_landmark(td.LANDMARK_RESTRICTED)
    ctx.edit.save()
    expect(ctx.edit.permission_error).to_be_visible(timeout=15000)

    relogin(ctx, credentials)
    open_details(ctx, td.RESTRICTED)
    expect(ctx.point.landmark_value).to_have_text(td.EM_DASH)


# ===========================================================================
# TC_089 - TC_096, TC_100  Cabinet and its chambers
# ===========================================================================
def test_TC_EDITPOINT_089_chamber_location_can_be_dragged(page, credentials):
    ctx = _prepare(page, credentials, td.CABINET_FRESH)
    _, chamber, before, after = _move_chamber(
        ctx, td.CABINET_FRESH, td.CHAMBER_INDEX_FIRST, td.DRAG_PX_LOCATION,
    )
    assert after[1] > before[1], "Longitude did not increase"
    close_all_details(ctx)
    assert open_details_at(ctx, after, chamber) == chamber
    open_edit_form(ctx)
    ctx.edit.verify_geo_matches(after)
    expect(ctx.edit.name_input).to_have_value(chamber)


def test_TC_EDITPOINT_090_chamber_location_from_coordinates(page, credentials):
    ctx = _prepare(page, credentials, td.CABINET_FRESH)
    _, chamber = open_chamber_from_stack(
        ctx, td.CABINET_FRESH, index=td.CHAMBER_INDEX_SECOND,
    )
    open_edit_form(ctx)
    ctx.edit.go_to_geo(td.GEO_GO_TARGET)
    ctx.edit.save()
    ctx.edit.verify_saved()
    close_all_details(ctx)
    target = (27.700769, 85.300140)
    assert open_details_at(ctx, target, chamber) == chamber
    open_edit_form(ctx)
    ctx.edit.verify_geo_matches(target)
    ctx.edit.verify_marker_centred()


def test_TC_EDITPOINT_091_moved_chamber_leaves_the_stack(page, credentials):
    ctx = _prepare(page, credentials, td.CABINET_FRESH)

    # Move the first chamber away from the cabinet stack.
    cabinet, chamber, _, after = _move_chamber(
        ctx,
        td.CABINET_FRESH,
        td.CHAMBER_INDEX_FIRST,
        td.DRAG_PX_STACK,
    )

    close_all_details(ctx)

    # Close any existing popup before refreshing.
    ctx.placement_geo = ctx.geos[td.CABINET_FRESH]
    popup = open_stack_popup(ctx)

    expect(popup).to_be_visible(timeout=12000)

    close_stack_popup(popup)

    # Refresh the page to fetch the latest point locations.
    # page.reload(wait_until="domcontentloaded")

    # Wait for the map to become available again.
    # expect(page.locator(".leaflet-container")).to_be_visible(
    #     timeout=20000
    # )

    # Allow the map data and markers to finish rendering.
    page.wait_for_timeout(10000)

    # Reopen the original cabinet stack using refreshed map data.
    ctx.placement_geo = ctx.geos[td.CABINET_FRESH]
    popup = open_stack_popup(ctx)

    expect(popup).to_be_visible(timeout=15000)

    # Read the refreshed stack contents.
    total, _, entries = read_stack(popup)

    remaining_names = [name for name, _ in entries]
    chamber_still_in_stack = chamber in remaining_names

    # Verify the original stack contains 32 points.
    assert total == td.CHAMBERS_PER_CABINET, (
        f"Expected {td.CHAMBERS_PER_CABINET} points in the original stack "
        f"after moving {chamber}, but found {total}."
    )
    # Verify the moved chamber is no longer in the original stack.
    assert not chamber_still_in_stack, (
        f"Moved chamber {chamber} is still listed in the original stack."
    )

    close_stack_popup(popup)

    # Verify the chamber marker exists at its new position.
    assert marker_shown_at(ctx, after), (
        f"No marker found at the chamber's new position: {after}"
    )

    # Verify the moved chamber details can be opened.
    assert open_details_at(ctx, after, chamber) == chamber



def test_TC_EDITPOINT_092_moving_a_chamber_keeps_the_others(page, credentials):
    ctx = _prepare(page, credentials, td.CABINET_FRESH)
    cabinet_geo = _geo_of(ctx, td.CABINET_FRESH)
    other_geo = _geo_of(ctx, td.CABINET_FRESH, td.CHAMBER_INDEX_THIRD)
    _move_chamber(ctx, td.CABINET_FRESH, td.CHAMBER_INDEX_FIRST, td.DRAG_PX_LOCATION)
    close_all_details(ctx)
    assert _geo_of(ctx, td.CABINET_FRESH) == cabinet_geo, "The cabinet moved"
    assert _geo_of(ctx, td.CABINET_FRESH, td.CHAMBER_INDEX_THIRD) == other_geo, "Another chamber moved"



def test_TC_EDITPOINT_093_two_chambers_move_independently(page, credentials):
    ctx = _prepare(page, credentials, td.CABINET_FRESH)

    cabinet_geo = _geo_of(ctx, td.CABINET_FRESH)

    # Move the first chamber.
    cabinet, first_chamber, _, first = _move_chamber(
        ctx,
        td.CABINET_FRESH,
        td.CHAMBER_INDEX_FIRST,
        td.DRAG_PX_LOCATION,
    )

    close_all_details(ctx)

    # Refresh map data before moving the second chamber.
    page.reload(wait_until="domcontentloaded")

    expect(page.locator(".leaflet-container")).to_be_visible(
        timeout=60000
    )

    # Move the second chamber independently.
    cabinet, second_chamber, _, second = _move_chamber(
        ctx,
        td.CABINET_FRESH,
        td.CHAMBER_INDEX_SECOND,
        0,
        td.DRAG_PX_LOCATION,
    )

    close_all_details(ctx)

    # Verify all three locations are different.
    assert len({first, second, cabinet_geo}) == 3, (
        "The chambers did not get different locations."
    )

    # Refresh again to fetch the latest stack membership.
    page.reload(wait_until="domcontentloaded")

    expect(page.locator(".leaflet-container")).to_be_visible(
        timeout=60000
    )
    # page.wait_for_timeout(13000)

    # Open the original cabinet stack.
    ctx.placement_geo = cabinet_geo
    popup = open_stack_popup(ctx)

    expect(popup).to_be_visible(timeout=15000)

    total, _, entries = read_stack(popup)

    remaining_names = [name for name, _ in entries]

    first_still_present = first_chamber in remaining_names
    second_still_present = second_chamber in remaining_names

    # Verify the original stack contains 31 points.
    assert total == td.CHAMBERS_PER_CABINET + 1 - 2, (
        f"Expected {td.CHAMBERS_PER_CABINET + 1 - 2} points "
        f"after moving two chambers, but found {total}."
    )

    # Verify both moved chambers are absent from the original stack.
    assert not first_still_present, (
        f"First moved chamber {first_chamber} is still in the original stack."
    )

    assert not second_still_present, (
        f"Second moved chamber {second_chamber} is still in the original stack."
    )

    close_stack_popup(popup)

    # Verify both chambers remain accessible at their new locations.
    assert marker_shown_at(ctx, first), (
        f"No marker found at the first chamber's new location: {first}"
    )

    assert marker_shown_at(ctx, second), (
        f"No marker found at the second chamber's new location: {second}"
    )

    assert open_details_at(ctx, first, first_chamber) == first_chamber

    close_all_details(ctx)

    assert open_details_at(ctx, second, second_chamber) == second_chamber


def test_TC_EDITPOINT_094_moved_chamber_stays_in_cabinet_and_unlinked(page, credentials):
    ctx = _prepare(page, credentials, td.CABINET_FRESH)
    counts = isolated_counts(page)
    _move_chamber(ctx, td.CABINET_FRESH, td.CHAMBER_INDEX_FIRST, td.DRAG_PX_LOCATION)
    close_all_details(ctx)
    cabinet = open_details(ctx, td.CABINET_FRESH)
    d = ctx.point
    full = td.CHAMBERS_PER_CABINET
    expect(d.chamber_badge(cabinet)).to_contain_text(f"{full} / {full}")
    expect(d.chamber_usage_text(full, 0, full)).to_be_visible()
    names = chamber_names(cabinet)
    expect(d.chamber_range(names[0], names[-1])).to_be_visible()
    expect(d.chamber_names(cabinet)).to_have_count(full)
    close_all_details(ctx)
    assert isolated_counts(page) == counts, "Isolated points counters changed"


def test_TC_EDITPOINT_095_chamber_landmark_and_status(page, credentials):
    ctx = _prepare(page, credentials, td.CABINET_FRESH)
    open_chamber_from_stack(ctx, td.CABINET_FRESH, index=td.CHAMBER_INDEX_FOURTH)
    open_edit_form(ctx)
    ctx.edit.set_landmark(td.LANDMARK_FUEL)
    ctx.edit.active_checkbox.uncheck()
    ctx.edit.save()
    ctx.edit.verify_saved()
    _, chamber = reopen_chamber(ctx, td.CABINET_FRESH, td.CHAMBER_INDEX_FOURTH)
    expect(ctx.point.landmark_value).to_have_text(td.LANDMARK_FUEL)
    expect(ctx.point.status_value).to_have_text(td.STATUS_INACTIVE)
    assert ctx.point.point_name_from_header() == chamber


def test_TC_EDITPOINT_096_cabinet_location_can_be_changed(page, credentials):
    ctx, cabinet = _edit_cabinet(page, credentials, td.CABINET_FRESH)
    e = ctx.edit
    before = e.geo_tuple()
    drag_modal_marker(page, e, td.DRAG_PX_LOCATION)
    after = e.geo_tuple()
    assert after[1] > before[1], "Longitude did not increase"
    e.save()
    e.verify_saved()
    close_all_details(ctx)
    assert marker_shown_at(ctx, after), "No marker at the cabinet's new position"
    assert open_details_at(ctx, after, cabinet) == cabinet
    open_edit_form(ctx)
    e.verify_geo_matches(after)


# ===========================================================================
# TC_097 - TC_101  Point Details after editing
# ===========================================================================
def test_TC_EDITPOINT_097_point_details_after_editing(page, credentials):
    ctx = _edit(page, credentials, td.DETAILS_AFTER)
    e = ctx.edit
    point_id = e.id_input.input_value()
    e.set_name(td.NAME_DETAILS_AFTER_UPDATED)
    e.set_landmark(td.LANDMARK_FUEL)
    e.active_checkbox.uncheck()
    drag_modal_marker(page, e, td.DRAG_PX_LOCATION)
    new_geo = e.geo_tuple()
    e.save()
    e.verify_saved()
    close_all_details(ctx)
    open_details_at(ctx, new_geo, td.NAME_DETAILS_AFTER_UPDATED)
    d = ctx.point
    d.verify_point_title(td.NAME_DETAILS_AFTER_UPDATED, point_id)
    expect(d.type_value).to_have_text(td.TYPE_LABEL[td.TYPE_CHAMBER])
    expect(d.landmark_value).to_have_text(td.LANDMARK_FUEL)
    expect(d.linked_rows_value).to_contain_text(td.EM_DASH)
    expect(d.associated_network_value).to_have_text(td.NETWORK_NAME)
    expect(d.status_value).to_have_text(td.STATUS_INACTIVE)
    d.verify_location_map_visible()
    d.verify_empty_connections()


def test_TC_EDITPOINT_098_edit_persists_after_reload(page, credentials):
    ctx = _edit(page, credentials, td.RELOAD)
    ctx.edit.set_name(td.NAME_RELOAD_UPDATED)
    ctx.edit.set_landmark(td.LANDMARK_RELOAD)
    ctx.edit.save()
    ctx.edit.verify_saved()
    close_all_details(ctx)
    _reload(ctx)
    open_details(ctx, td.RELOAD, td.NAME_RELOAD_UPDATED)
    expect(ctx.point.landmark_value).to_have_text(td.LANDMARK_RELOAD)


def test_TC_EDITPOINT_099_edit_visible_to_other_session(page, credentials):
    ctx = _edit(page, credentials, td.SESSION)
    ctx.edit.set_name(td.NAME_SESSION_UPDATED)
    ctx.edit.save()
    ctx.edit.verify_saved()

    other = page.context.browser.new_context(viewport=page.viewport_size)
    try:
        page2 = other.new_page()
        ctx2 = prepare_edit_ctx(page2, credentials)
        ctx2.geos[td.SESSION] = ctx.geos[td.SESSION]
        open_details(ctx2, td.SESSION, td.NAME_SESSION_UPDATED)
        expect(ctx2.point.modal_heading).to_contain_text(td.NAME_SESSION_UPDATED)
    finally:
        other.close()


def test_TC_EDITPOINT_100_cabinet_details_after_editing(page, credentials):
    ctx, cabinet = _edit_cabinet(page, credentials, td.CABINET_FRESH)
    ctx.edit.set_landmark(td.LANDMARK_FUEL)
    ctx.edit.active_checkbox.uncheck()
    ctx.edit.save()
    ctx.edit.verify_saved()
    assert reopen_details(ctx, td.CABINET_FRESH) == cabinet
    d = ctx.point
    d.verify_point_title(cabinet, d.verify_point_id_format())
    expect(d.type_value).to_have_text(td.TYPE_LABEL[td.TYPE_CABINET])
    expect(d.landmark_value).to_have_text(td.LANDMARK_FUEL)
    expect(d.linked_row(td.ROW_NAME)).to_be_visible()
    expect(d.associated_network_value).to_have_text(td.NETWORK_NAME)
    expect(d.status_value).to_have_text(td.STATUS_INACTIVE)
    full = td.CHAMBERS_PER_CABINET
    expect(d.chamber_badge(cabinet)).to_contain_text(f"{full} / {full}")
    expect(d.chamber_usage_text(full, 0, full)).to_be_visible()
    expect(d.chamber_names(cabinet)).to_have_count(full)


def test_TC_EDITPOINT_101_box_details_after_editing(page, credentials):
    ctx = _edit(page, credentials, td.BOX_FRESH)
    box = ctx.edit.name_input.input_value()
    ctx.edit.set_landmark(td.LANDMARK_FUEL)
    ctx.edit.active_checkbox.uncheck()
    ctx.edit.save()
    ctx.edit.verify_saved()
    assert reopen_details(ctx, td.BOX_FRESH) == box
    d = ctx.point
    d.verify_point_title(box, d.verify_point_id_format())
    expect(d.type_value).to_have_text(td.TYPE_LABEL[td.TYPE_BOX])
    expect(d.landmark_value).to_have_text(td.LANDMARK_FUEL)
    expect(d.associated_network_value).to_have_text(td.NETWORK_NAME)
    expect(d.status_value).to_have_text(td.STATUS_INACTIVE)
    expect(d.chambers_section).to_have_count(0)