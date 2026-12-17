"""
Point Details flows: fixture setup (region -> network -> row -> points) and
helpers that find and open a point's map marker.

Region, network, row and every point are created ONLY if they are missing.
A point is located by the position (fractions of the browser window) it was
created at, see `test_data.point_details_test_data`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from playwright.sync_api import Locator, Page, expect

from flows.auth_flow import login_and_open_coverage
from flows.coverage_flow import CoveragePanel, ensure_row
from flows.point_flow import (
    PointCtx,
    _stack_entries,
    add_marker_button,
    create_named_point,
    create_unnamed_point,
    read_isolated_count,
    select_row_checkbox,
    show_isolated_points,
    toggle_placement_mode,
    wait_for_markers_settled,
    wait_for_points_loaded,
)
from modals.add_point_modal import AddPointModal
from modals.point_details_modal import PointDetailsModal
from modals.row_details_modal import RowDetailsModal
from test_data import point_details_test_data as td

MARKER_MARGIN_PX = 10
MARKER_TIMEOUT_MS = 15000
PIN_CLICK_OFFSETS = (24, 16, 32, 0)   # px above the pin tip, same heights as point_flow

# Pin of the main map whose box (plus margin) contains the window position.
_MARKER_AT_JS = """([x, y, margin]) => {
  const map = document.querySelector('.leaflet-container');
  if (!map) return null;
  let best = null;
  for (const el of map.querySelectorAll('.leaflet-marker-icon')) {
    const r = el.getBoundingClientRect();
    if (!r.width || x < r.left - margin || x > r.right + margin
        || y < r.top - margin || y > r.bottom + margin) continue;
    const d = Math.hypot(x - (r.left + r.right) / 2, y - r.bottom);   // to the pin tip
    if (!best || d < best.d) best = {d, x: (r.left + r.right) / 2, y: (r.top + r.bottom) / 2, tip: r.bottom};
  }
  return best;
}"""


@dataclass
class DetailsCtx(PointCtx):
    point: PointDetailsModal = None


# --- Fixture setup ----------------------------------------------------------
def prepare_details_ctx(
    page: Page, credentials: tuple[str, str], *specs: td.PointSpec,
    names: tuple[str, str, str] = (td.REGION_NAME, td.NETWORK_NAME, td.ROW_NAME),
    extra_networks: tuple[tuple[str, str], ...] = (),
) -> DetailsCtx:
    """
    Log in, ensure region/network/row (`names`, plus any `extra_networks` of
    (network, row)), select the row and ensure `specs`.
    """
    region, network, row = names
    explorer = login_and_open_coverage(page, credentials)
    tree = CoveragePanel(page)
    for net, row_name in ((network, row), *extra_networks):
        ensure_row(page, tree, explorer, region, net, row_name, wait_for_idle=True, active=True)
    region_id = tree.get_region_id(region)
    tree.expand_region(region)
    network_id = tree.get_network_id(region_id, network)
    tree.expand_network(region_id, network)

    ctx = DetailsCtx(
        page=page, explorer=explorer, tree=tree,
        modal=AddPointModal(page), details=RowDetailsModal(page),
        region=region, network=network, row=row,
        region_id=region_id, network_id=network_id,
        row_id=tree.get_row_id(network_id, row),
        point=PointDetailsModal(page),
    )
    select_row_checkbox(ctx)
    show_isolated_categories(page)
    for spec in specs:
        ensure_point(ctx, spec)
    return ctx


def set_category(page: Page, name: str, checked: bool) -> None:
    """Check / uncheck 'Linked' (C1) or 'Unlinked' (C2) in the Isolated points panel."""
    show_isolated_points(page, True)
    page.get_by_role("checkbox", name=re.compile(rf"\b{name}\b", re.I)).set_checked(checked)


def isolated_counts(page: Page) -> tuple[int, int, int]:
    """Counter of the Isolated points panel with both categories, only Linked, only Unlinked."""
    def count(linked: bool, unlinked: bool) -> int:
        set_category(page, "Linked", linked)
        set_category(page, "Unlinked", unlinked)
        wait_for_markers_settled(page, quiet_ms=450, timeout_ms=15000)
        page.wait_for_timeout(1000)
        last = None
        for _ in range(10):  # the counter is debounced: read until it is stable
            current = read_isolated_count(page)
            if current == last:
                return current
            last = current
            page.wait_for_timeout(500)
        return last

    result = count(True, True), count(True, False), count(False, True)
    count(True, True)
    return result


def show_isolated_categories(page: Page) -> None:
    """'Show isolated points' checked with both Linked (C1) and Unlinked (C2) checked."""
    for name in ("Linked", "Unlinked"):
        set_category(page, name, True)


# --- Marker lookup ----------------------------------------------------------
def window_xy(page: Page, pos: tuple[float, float]) -> tuple[float, float]:
    size = page.viewport_size
    return size["width"] * pos[0], size["height"] * pos[1]


def marker_at(page: Page, pos: tuple[float, float]) -> dict | None:
    return page.evaluate(_MARKER_AT_JS, [*window_xy(page, pos), MARKER_MARGIN_PX])


def wait_for_marker(page: Page, pos: tuple[float, float]) -> dict:
    for _ in range(MARKER_TIMEOUT_MS // 250):
        found = marker_at(page, pos)
        if found:
            return found
        page.wait_for_timeout(250)
    raise AssertionError(f"No marker at window position {pos}")


def wait_for_marker_gone(page: Page, pos: tuple[float, float]) -> None:
    for _ in range(MARKER_TIMEOUT_MS // 250):
        if not marker_at(page, pos):
            return
        page.wait_for_timeout(250)
    raise AssertionError(f"A marker is still shown at window position {pos}")


def click_marker_at(page: Page, pos: tuple[float, float]) -> None:
    marker = wait_for_marker(page, pos)
    page.mouse.click(marker["x"], marker["y"])


# --- Create only if missing -------------------------------------------------
def ensure_point(ctx: DetailsCtx, spec: td.PointSpec) -> None:
    """Add the point through the map when no marker is at its position yet."""
    ctx.page.locator(".leaflet-container").first.wait_for(state="attached")
    wait_for_points_loaded(ctx.page)
    if marker_at(ctx.page, spec.pos):
        return
    if not _open_add_point_modal(ctx, spec.pos):
        return  # the click hit a marker that had not been drawn yet: it exists
    if spec.name is None:
        create_unnamed_point(ctx.modal, spec.type_code)
    else:
        create_named_point(
            ctx.modal, name=spec.name, type_code=spec.type_code,
            landmark=spec.landmark, active=spec.active,
        )
    wait_for_marker(ctx.page, spec.pos)
    wait_for_markers_settled(ctx.page, quiet_ms=450, timeout_ms=15000)


def _open_add_point_modal(ctx: DetailsCtx, pos: tuple[float, float]) -> bool:
    """Placement click at `pos`. False if an existing point's details opened instead."""
    toggle_placement_mode(ctx.page)
    ctx.page.mouse.click(*window_xy(ctx.page, pos))
    expect(ctx.modal.modal_heading.or_(ctx.point.all_headings.first).first).to_be_visible(
        timeout=15000
    )
    if ctx.point.all_headings.count():
        ctx.point.close_via_x()
        ctx.point.verify_modal_closed()
        if "Click on map" in (add_marker_button(ctx.page).get_attribute("title") or ""):
            toggle_placement_mode(ctx.page)  # leave placement mode
        return False
    ctx.modal.verify_modal_open()
    return True


# --- Open Point Details -----------------------------------------------------
def open_point_details(ctx: DetailsCtx, spec: td.PointSpec) -> None:
    """Click the marker of a single (non-cabinet) point and wait for its modal."""
    wait_for_points_loaded(ctx.page)
    click_marker_at(ctx.page, spec.pos)
    ctx.point.verify_modal_open()


def open_stack_popup(ctx: DetailsCtx, spec: td.PointSpec) -> Locator:
    """Click the cabinet pin (at several heights above its tip) until the list opens."""
    wait_for_points_loaded(ctx.page)
    popup = ctx.point.cabinet_stack_popup
    for _ in range(3):
        marker = wait_for_marker(ctx.page, spec.pos)
        for offset in PIN_CLICK_OFFSETS:
            ctx.page.mouse.click(marker["x"], marker["tip"] - offset)
            try:
                expect(popup).to_be_visible(timeout=2000)
                return popup
            except AssertionError:
                continue  # missed the pin; try the next height
    raise AssertionError(f"No stack popup opened for the cabinet at {spec.pos}")


def read_stack(popup: Locator) -> tuple[int, str, list[tuple[str, str]]]:
    """Header count, the cabinet's system name and every (name, type) entry."""
    total, entries = _stack_entries(popup)
    cabinet = next(name for name, kind in entries if kind == td.CABINET_TYPE_LABEL)
    return total, cabinet, entries


def open_cabinet_details(ctx: DetailsCtx, spec: td.PointSpec) -> str:
    """Open the stack list, click the cabinet entry and return the cabinet's name."""
    popup = open_stack_popup(ctx, spec)
    _, cabinet, _ = read_stack(popup)
    popup.get_by_text(cabinet, exact=True).first.click()
    ctx.point.verify_modal_open()
    return cabinet


def chamber_names(cabinet: str) -> list[str]:
    """CAB01 -> CAB01_CH_100 .. CAB01_CH_131 (cabinet number n, then n00..n31)."""
    number = int(re.search(r"\d+", cabinet).group())
    return [f"{cabinet}_CH_{number}{i:02d}" for i in range(td.CHAMBERS_PER_CABINET)]