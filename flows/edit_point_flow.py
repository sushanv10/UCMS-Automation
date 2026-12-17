"""
Edit Point Details flows: fixture setup, dynamic point placement, opening
Point Details / the Edit form, request interception and re-login helpers.

Points are added at the first free spot of the map (see point_flow) and found
again by their coordinates, so they never overlap and differ on every run.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from dataclasses import dataclass, field, fields
from typing import Callable

from playwright.sync_api import Page, expect

from flows.auth_flow import login_and_open_coverage
from flows.point_details_flow import (
    DetailsCtx,
    chamber_names,
    prepare_details_ctx,
    read_stack,
    show_isolated_categories,
)
from flows.point_flow import (
    _PIN_OFFSETS,
    _bring_into_view,
    _marker_rects,
    _screen_position,
    create_named_point,
    create_unnamed_point,
    open_add_point_modal,
    open_stack_popup,
    select_row_checkbox,
    wait_for_points_loaded,
)
from modals.edit_point_details_modal import EditPointModal
from test_data import edit_point_details_test_data as td

# Coordinates of the read-only points, kept between runs so that a test that only
# checks the Edit form finds its point again instead of adding a new one.
_STORE = Path(__file__).resolve().parent.parent / ".pytest_cache" / "edit_point_shared_points.json"


def _key(spec: td.EditPoint) -> str:
    return json.dumps([spec.type_code, spec.name, spec.landmark, spec.active])


def _stored_geos() -> dict:
    try:
        return json.loads(_STORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _remember(spec: td.EditPoint, geo: tuple[float, float]) -> None:
    geos = _stored_geos()
    geos[_key(spec)] = list(geo)
    _STORE.parent.mkdir(exist_ok=True)
    _STORE.write_text(json.dumps(geos), encoding="utf-8")


@dataclass
class EditCtx(DetailsCtx):
    edit: EditPointModal = None
    geos: dict = field(default_factory=dict)         # EditPoint -> (lat, lng)


# --- Fixture setup ----------------------------------------------------------
def prepare_edit_ctx(
    page: Page, credentials: tuple[str, str], *, other_network: bool = False
) -> EditCtx:
    """Log in, ensure region/network/row (and the second network), select the row."""
    base = prepare_details_ctx(
        page, credentials,
        names=(td.REGION_NAME, td.NETWORK_NAME, td.ROW_NAME),
        extra_networks=((td.NETWORK_OTHER, td.ROW_OTHER),) if other_network else (),
    )
    ctx = EditCtx(**{f.name: getattr(base, f.name) for f in fields(base)}, edit=EditPointModal(page))
    return ctx


def reselect_coverage(ctx: EditCtx, *, panel_open: bool = False) -> None:
    """After a reload or a new login: Coverage panel, row checked, isolated points shown."""
    ctx.explorer.verify_page_loaded()
    if not panel_open:  # a fresh login already opens the panel; a reload does not
        ctx.explorer.open_coverage_panel()
    ctx.explorer.verify_coverage_panel_open()
    select_row_checkbox(ctx)
    show_isolated_categories(ctx.page)


def relogin(ctx: EditCtx, credentials: tuple[str, str]) -> None:
    """End the session and sign in again (as another user if `credentials` differ)."""
    ctx.explorer.clear_session_data()
    ctx.explorer = login_and_open_coverage(ctx.page, credentials)
    reselect_coverage(ctx, panel_open=True)


def ensure_point(ctx: EditCtx, spec: td.EditPoint) -> None:
    """
    Make sure `spec` exists. Read-only points are added only when no marker is found
    at their stored coordinates (so checking tests never add points); `fresh` points
    are saved by their test and are added, at the first free spot, every time.
    """
    if not spec.fresh:
        stored = _stored_geos().get(_key(spec))
        if stored:
            geo = tuple(stored)
            ctx.placement_geo = geo
            wait_for_points_loaded(ctx.page)
            _bring_into_view(ctx)
            if marker_shown_at(ctx, geo):
                ctx.geos[spec] = geo
                return
    open_add_point_modal(ctx)
    if spec.name is None:
        create_unnamed_point(ctx.modal, spec.type_code)
    else:
        create_named_point(
            ctx.modal, name=spec.name, type_code=spec.type_code,
            landmark=spec.landmark, active=spec.active,
        )
    ctx.geos[spec] = ctx.placement_geo
    if not spec.fresh:
        _remember(spec, ctx.placement_geo)


# --- Opening Point Details and the Edit form --------------------------------
def close_all_details(ctx: EditCtx) -> None:
    """Close every Point Details modal that is open (a chamber opens over its cabinet)."""
    for _ in range(3):
        if not ctx.point.all_headings.count():
            return
        ctx.point.close_via_x()
        ctx.page.wait_for_timeout(300)
    ctx.point.verify_modal_closed()


def open_details_at(ctx: EditCtx, geo: tuple[float, float], name: str | None = None) -> str:
    """Click the single marker at `geo` and wait for its Point Details (named `name`, if given)."""
    ctx.placement_geo = geo
    wait_for_points_loaded(ctx.page)
    _bring_into_view(ctx)
    for _ in range(3):
        for offset in _PIN_OFFSETS:
            spot = _screen_position(ctx)
            ctx.page.mouse.click(spot["x"], spot["y"] - offset)
            try:
                expect(ctx.point.all_headings.first).to_be_visible(timeout=2000)
            except AssertionError:
                continue  # missed the pin; try the next height
            found = ctx.point.point_name_from_header()
            if name is None or found == name:
                return found
            close_all_details(ctx)  # a neighbouring point: try again
    raise AssertionError(f"Point Details of {name!r} did not open at {geo}")


def open_details(ctx: EditCtx, spec: td.EditPoint, name: str | None = None) -> str:
    """
    Open Point Details of `spec` from its marker (a cabinet through its stack list).
    `name` is the point's current name when a test has renamed it.
    """
    geo = ctx.geos[spec]
    if spec.type_code != td.TYPE_CABINET:
        return open_details_at(ctx, geo, name or spec.name)
    ctx.placement_geo = geo
    popup = open_stack_popup(ctx)
    cabinet = read_stack(popup)[1]
    popup.get_by_text(cabinet, exact=True).first.click()
    ctx.point.verify_modal_open()
    return cabinet


def open_chamber(ctx: EditCtx, cabinet_spec: td.EditPoint, index: int) -> tuple[str, str]:
    """Open Point Details of a chamber from the CHAMBERS grid of its cabinet."""
    cabinet = open_details(ctx, cabinet_spec)
    chamber = chamber_names(cabinet)[index]
    ctx.point.chamber_name(chamber).click()
    expect(ctx.point.point_title(chamber)).to_be_visible()
    return cabinet, chamber


def open_chamber_from_stack(
    ctx: EditCtx,
    cabinet_spec: td.EditPoint,
    index: int = 0,
) -> tuple[str, str]:
    """Open a Chamber's Point Details directly from the map cluster popup."""

    ctx.placement_geo = ctx.geos[cabinet_spec]

    # Open the map popup containing the Cabinet and its Chambers.
    popup = open_stack_popup(ctx)

    total, cabinet, entries = read_stack(popup)

    # Extract Chamber entries from the popup.
    chambers = [
        name
        for name, point_type in entries
        if str(point_type).strip().casefold() == "chamber"
    ]

    assert chambers, (
        f"No Chambers found in the map popup for {cabinet}. "
        f"Total points: {total}, entries: {entries}"
    )

    assert 0 <= index < len(chambers), (
        f"Chamber index {index} is out of range. "
        f"Available Chambers: {len(chambers)}"
    )

    chamber = chambers[index]

    # Select the Chamber directly from the popup.
    popup.get_by_text(chamber, exact=True).click()

    # Verify the Chamber's Point Details opened.
    expect(ctx.point.point_title(chamber)).to_be_visible(timeout=10000)

    return cabinet, chamber



def open_edit_form(ctx: EditCtx) -> None:
    """Click the pencil of the newest Point Details and wait for the Edit form."""
    ctx.point.click_edit()
    ctx.edit.verify_open_for()


def reopen_details(ctx: EditCtx, spec: td.EditPoint, name: str | None = None) -> str:
    """Close what is open and open Point Details of `spec` again from the map."""
    close_all_details(ctx)
    return open_details(ctx, spec, name)


def reopen_chamber(ctx: EditCtx, cabinet_spec: td.EditPoint, index: int) -> tuple[str, str]:
    close_all_details(ctx)
    return open_chamber(ctx, cabinet_spec, index)


def marker_shown_at(ctx: EditCtx, geo: tuple[float, float]) -> bool:
    """Is a main-map marker drawn at `geo`?"""
    ctx.placement_geo = geo
    spot = _screen_position(ctx)
    return any(
        abs((r["left"] + r["right"]) / 2 - spot["x"]) <= 20 and r["top"] - 6 <= spot["y"] <= r["bottom"] + 6
        for r in _marker_rects(ctx.page)
    )


# --- Request interception ---------------------------------------------------
def _is_point_write(request) -> bool:
    """The update of one point: PUT/PATCH/POST to .../points/<ID>."""
    return request.method != "GET" and re.search(r"/points/[^/?]+/?(\?|$)", request.url) is not None


def intercept_update(
    page: Page, *, url: Callable[[str], str] | None = None,
    body: Callable[[dict], dict] | None = None, delay_ms: int = 0,
) -> dict:
    """
    Watch every point write request. The first one is delayed by `delay_ms` and
    changed with `url(old_url)` / `body(old_json)`; the answer of the server is kept.
    Returns {"requests": [...], "status", "original", "sent"}, filled as requests go by.
    """
    seen: dict = {"requests": []}

    def handler(route, request):
        if not _is_point_write(request):
            return route.continue_()
        seen["requests"].append((request.method, request.url))
        if len(seen["requests"]) > 1:
            return route.continue_()
        if delay_ms:
            page.wait_for_timeout(delay_ms)
        original = request.post_data_json if request.post_data else None
        sent = body(dict(original)) if body and isinstance(original, dict) else original
        response = route.fetch(
            url=url(request.url) if url else request.url,
            **({"post_data": json.dumps(sent)} if sent is not None and sent != original else {}),
        )
        seen.update(
            original=original, sent=sent, status=response.status,
            original_url=request.url, url=url(request.url) if url else request.url,
        )
        route.fulfill(response=response)

    page.route("**/*", handler)
    return seen


def set_field(body: dict, keys: tuple[str, ...], value) -> dict:
    """Set the first of `keys` that the request body has (fails if none is present)."""
    key = next((k for k in keys if k in body), None)
    assert key, f"Update request has none of {keys}: {sorted(body)}"
    body[key] = value
    return body


def replace_value(body: dict, old, new) -> dict:
    return {k: (new if v == old else v) for k, v in body.items()}