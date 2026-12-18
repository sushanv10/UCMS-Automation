"""
Point Details flows: context setup, idempotent point discovery/creation,
map marker opening, stack reading, and Isolated points panel helpers.

Also provides the shared `DetailsCtx`, `prepare_details_ctx`, `chamber_names`,
`read_stack`, `show_isolated_categories`, and `isolated_counts` helpers
reused by `flows/edit_point_flow.py` and `tests/test_edit_points_details.py`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from playwright.sync_api import Page, expect

from flows.auth_flow import login_and_open_coverage
from flows.coverage_flow import CoveragePanel, ensure_row
from flows.point_flow import (
    _PIN_OFFSETS,
    _bring_into_view,
    _screen_position,
    _stack_entries,
    _stack_popup,
    create_named_point,
    create_unnamed_point,
    open_add_point_modal,
    open_stack_popup,
    read_isolated_count,
    select_row_checkbox,
    show_isolated_points,
    wait_for_markers_settled,
    wait_for_points_loaded,
)
from modals.add_point_modal import AddPointModal
from modals.point_details_modal import PointDetailsModal
from modals.row_details_modal import RowDetailsModal
from pages.network_explorer_page import NetworkExplorerPage
from test_data import point_details_test_data as td


@dataclass
class DetailsCtx:
    page: Page
    explorer: NetworkExplorerPage
    tree: CoveragePanel
    modal: AddPointModal
    details: RowDetailsModal
    point: PointDetailsModal
    region: str
    network: str
    row: str
    region_id: str = ""
    network_id: str = ""
    row_id: str = ""
    placement_position: tuple[float, float] | None = None
    placement_geo: tuple[float, float] | None = None
    row_points: list[dict] = field(default_factory=list)
    isolated_linked: list[dict] = field(default_factory=list)
    isolated_unlinked: list[dict] = field(default_factory=list)

    def all_points(self) -> list[dict]:
        return [*self.row_points, *self.isolated_linked, *self.isolated_unlinked]


def _attach_map_capture(ctx: DetailsCtx) -> None:
    """Passively observe map point payloads so existing points can be reused."""

    def on_response(response):
        url = response.url
        if response.status != 200:
            return
        try:
            if "/api/map/rows/map-data" in url:
                data = response.json().get("data") or {}
                ctx.row_points = data.get("points") or []
            elif "/api/map/isolated-points" in url:
                data = response.json().get("data") or {}
                ctx.isolated_linked = data.get("linked_points") or []
                ctx.isolated_unlinked = data.get("unlinked_points") or []
        except Exception:
            pass

    ctx.page.on("response", on_response)


# ---------------------------------------------------------------------------
# Isolated points helpers
# ---------------------------------------------------------------------------
def _isolated_panel(page: Page):
    return page.locator(".map-glass-panel").filter(
        has_text=re.compile(r"Isolated points", re.I)
    ).first


def show_isolated_categories(page: Page) -> None:
    """Enable 'Show isolated points' and ensure both C1 and C2 are checked."""
    show_isolated_points(page, True)
    panel = _isolated_panel(page)
    for label in (r"Linked\s*\(C1\)", r"Unlinked\s*\(C2\)"):
        cb = panel.get_by_role("checkbox", name=re.compile(label, re.I))
        if cb.count() and not cb.first.is_checked():
            cb.first.check()


def isolated_counts(page: Page) -> tuple[int, int, int]:
    """
    Read the Isolated points counter under all three category states:
    (both_checked, linked_c1_only, unlinked_c2_only).
    Leaves both categories checked afterwards.
    """
    show_isolated_categories(page)
    panel = _isolated_panel(page)
    c1 = panel.get_by_role("checkbox", name=re.compile(r"Linked\s*\(C1\)", re.I))
    c2 = panel.get_by_role("checkbox", name=re.compile(r"Unlinked\s*\(C2\)", re.I))

    both = read_isolated_count(page)

    c2.uncheck()
    expect(c2).not_to_be_checked()
    page.wait_for_timeout(400)
    c1_only = read_isolated_count(page)

    c2.check()
    expect(c2).to_be_checked()
    c1.uncheck()
    expect(c1).not_to_be_checked()
    page.wait_for_timeout(400)
    c2_only = read_isolated_count(page)

    c1.check()
    expect(c1).to_be_checked()
    return both, c1_only, c2_only


# ---------------------------------------------------------------------------
# Cabinet / stack helpers
# ---------------------------------------------------------------------------
def chamber_names(cabinet: str) -> list[str]:
    """
    Return the 32 auto-generated chamber names for `cabinet` (e.g. 'CAB01'):
    CAB01_CH_100 .. CAB01_CH_131, CAB10_CH_1000 .. CAB10_CH_1031.
    """
    match = re.fullmatch(r"CAB(\d+)", cabinet.strip(), re.I)
    assert match, f"Unexpected cabinet name: {cabinet!r}"
    num = int(match.group(1))
    base = num * 100
    return [f"{cabinet}_CH_{base + i}" for i in range(td.CHAMBERS_PER_CABINET)]


def read_stack(popup) -> tuple[int, str, list[tuple[str, str]]]:
    """Return (total_count, cabinet_name, [(name, type_label), ...]) from stack popup."""
    total, entries = _stack_entries(popup)
    cabinet = next(
        (name for name, kind in entries if kind.strip().casefold() == "cabinet"),
        entries[0][0] if entries else "",
    )
    return total, cabinet, entries


# ---------------------------------------------------------------------------
# Context setup
# ---------------------------------------------------------------------------
def prepare_details_ctx(
    page: Page,
    credentials: tuple[str, str],
    *,
    names: tuple[str, str, str] = (td.REGION_NAME, td.NETWORK_NAME, td.ROW_NAME),
    extra_networks: tuple[tuple[str, str], ...] = (),
) -> DetailsCtx:
    """
    Log in, open Coverage, ensure region/network/row (only if missing),
    select the primary row checkbox, and turn on Isolated points (C1 + C2).
    """
    region_name, network_name, row_name = names
    explorer = login_and_open_coverage(page, credentials)
    tree = CoveragePanel(page)

    ensure_row(
        page,
        tree,
        explorer,
        region_name,
        network_name,
        row_name,
        network_polygon_points=td.NETWORK_POLYGON_POINTS,
        polygon_points=td.ROW_POLYGON_POINTS,
        active=True,
        wait_for_idle=True,
    )
    for extra_net, extra_row in extra_networks:
        ensure_row(
            page,
            tree,
            explorer,
            region_name,
            extra_net,
            extra_row,
            network_polygon_points=td.NETWORK_POLYGON_POINTS,
            polygon_points=td.ROW_POLYGON_POINTS,
            active=True,
        )

    region_id = tree.get_region_id(region_name)
    tree.expand_region(region_name)
    network_id = tree.get_network_id(region_id, network_name)
    tree.expand_network(region_id, network_name)
    row_id = tree.get_row_id(network_id, row_name)

    ctx = DetailsCtx(
        page=page,
        explorer=explorer,
        tree=tree,
        modal=AddPointModal(page),
        details=RowDetailsModal(page),
        point=PointDetailsModal(page),
        region=region_name,
        network=network_name,
        row=row_name,
        region_id=region_id,
        network_id=network_id,
        row_id=row_id,
    )
    _attach_map_capture(ctx)
    select_row_checkbox(ctx)
    show_isolated_categories(page)
    wait_for_points_loaded(page)
    return ctx


# ---------------------------------------------------------------------------
# Idempotent point discovery / creation
# ---------------------------------------------------------------------------
def _geo_tuple(pt: dict) -> tuple[float, float] | None:
    loc = pt.get("geo_location") or {}
    lat, lng = loc.get("lat"), loc.get("lng")
    if lat is None or lng is None:
        return None
    return float(lat), float(lng)


def _find_matching_point(ctx: DetailsCtx, spec: td.PointSpec) -> dict | None:
    for pt in ctx.all_points():
        if pt.get("type") != spec.type_code:
            continue
        if spec.type_code == td.TYPE_CABINET:
            if re.fullmatch(td.CABINET_NAME_PATTERN, pt.get("label", "")):
                return pt
            continue
        if spec.type_code == td.TYPE_BOX:
            if re.fullmatch(td.BOX_NAME_PATTERN, pt.get("label", "")):
                return pt
            continue
        if pt.get("label") != spec.name:
            continue
        if (pt.get("landmark") or "") != spec.landmark:
            continue
        if "active" in pt and bool(pt.get("active")) != spec.active:
            continue
        return pt
    return None


def ensure_spec_point(
    ctx: DetailsCtx,
    spec: td.PointSpec,
) -> tuple[str, tuple[float, float]]:
    """
    Ensure `spec` exists on the active network/row without duplicating existing
    points or overlapping markers. Returns `(actual_point_name, (lat, lng))`.
    """
    existing = _find_matching_point(ctx, spec)
    if existing:
        geo = _geo_tuple(existing)
        if geo:
            return existing["label"], geo

    open_add_point_modal(ctx)
    if spec.name is None:
        create_unnamed_point(ctx.modal, spec.type_code)
    else:
        create_named_point(
            ctx.modal,
            name=spec.name,
            type_code=spec.type_code,
            landmark=spec.landmark,
            active=spec.active,
        )
    wait_for_points_loaded(ctx.page)
    geo = ctx.placement_geo
    assert geo, f"Missing placement_geo after creating {spec}"

    if spec.type_code == td.TYPE_CABINET:
        popup = open_stack_popup(ctx)
        _, cabinet, _ = read_stack(popup)
        popup.get_by_text("×", exact=True).click()
        expect(popup).to_be_hidden(timeout=5000)
        return cabinet, geo

    if spec.type_code == td.TYPE_BOX:
        box = _find_matching_point(ctx, spec)
        if box:
            return box["label"], _geo_tuple(box) or geo
        open_details_at_geo(ctx, geo)
        name = ctx.point.point_name_from_header()
        ctx.point.close_via_x()
        ctx.point.verify_modal_closed()
        return name, geo

    return spec.name, geo


def ensure_second_cabinet(
    ctx: DetailsCtx,
) -> tuple[str, tuple[float, float], str, tuple[float, float]]:
    """
    Ensure at least two cabinets exist on `Row-Point_Details_Test` and return
    `(cab1_name, cab1_geo, cab2_name, cab2_geo)` for two consecutive cabinets.
    """
    def _cabinets() -> list[tuple[int, str, tuple[float, float]]]:
        found = []
        for pt in ctx.row_points:
            if pt.get("type") == td.TYPE_CABINET:
                m = re.fullmatch(r"CAB(\d+)", pt.get("label", ""))
                geo = _geo_tuple(pt)
                if m and geo:
                    found.append((int(m.group(1)), pt["label"], geo))
        found.sort(key=lambda item: item[0])
        return found

    cabs = _cabinets()
    if not cabs:
        ensure_spec_point(ctx, td.CABINET)
        cabs = _cabinets()

    # Check if two consecutive cabinets already exist; if not, add a new one.
    for a, b in zip(cabs, cabs[1:]):
        if b[0] == a[0] + 1:
            return a[1], a[2], b[1], b[2]

    prev = cabs[-1]
    open_add_point_modal(ctx)
    create_unnamed_point(ctx.modal, td.TYPE_CABINET)
    wait_for_points_loaded(ctx.page)
    new_geo = ctx.placement_geo
    popup = open_stack_popup(ctx)
    _, new_cab, _ = read_stack(popup)
    popup.get_by_text("×", exact=True).click()
    expect(popup).to_be_hidden(timeout=5000)
    return prev[1], prev[2], new_cab, new_geo


# ---------------------------------------------------------------------------
# Opening Point Details from map markers
# ---------------------------------------------------------------------------
def _wait_modal_loaded(ctx: DetailsCtx) -> None:
    ctx.point.verify_modal_open()
    expect(ctx.point.type_value).to_be_visible(timeout=15000)


def open_details_at_geo(
    ctx: DetailsCtx,
    geo: tuple[float, float],
    *,
    name: str | None = None,
    prefer_stack: bool = False,
) -> str:
    """
    Click the map marker at `geo` and wait for Point Details to finish loading.
    If clicking opens a stack popup (`N points at this spot`), picks `name`
    (or the Cabinet entry if `name` is None).
    """
    ctx.placement_geo = geo
    wait_for_points_loaded(ctx.page)
    _bring_into_view(ctx)
    popup = _stack_popup(ctx.page)

    for _ in range(3):
        for offset in _PIN_OFFSETS:
            spot = _screen_position(ctx)
            ctx.page.mouse.click(spot["x"], spot["y"] - offset)
            ctx.page.wait_for_timeout(400)

            if popup.count() and popup.first.is_visible():
                target = name or read_stack(popup.first)[1]
                popup.first.get_by_text(target, exact=True).first.click()
                _wait_modal_loaded(ctx)
                return ctx.point.point_name_from_header()

            if not prefer_stack and ctx.point.all_headings.count():
                _wait_modal_loaded(ctx)
                found = ctx.point.point_name_from_header()
                if name is None or found == name:
                    return found
                ctx.point.close_via_x()
                ctx.point.verify_modal_closed()

    raise AssertionError(f"Point Details of {name!r} did not open at {geo}")


def open_point(ctx: DetailsCtx, spec: td.PointSpec) -> tuple[str, tuple[float, float]]:
    """Ensure `spec` exists, open its Point Details from the map, and return `(name, geo)`."""
    name, geo = ensure_spec_point(ctx, spec)
    opened = open_details_at_geo(
        ctx,
        geo,
        name=name,
        prefer_stack=(spec.type_code == td.TYPE_CABINET),
    )
    return opened, geo
