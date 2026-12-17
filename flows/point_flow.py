"""Reusable Add Point flow helpers for Network Explorer."""
from __future__ import annotations

import re
from dataclasses import dataclass

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import Page, expect

from flows.auth_flow import login_and_open_coverage
from flows.coverage_flow import CoveragePanel, ensure_row
from modals.add_point_modal import AddPointModal
from modals.row_details_modal import RowDetailsModal
from pages.network_explorer_page import NetworkExplorerPage
from test_data import add_point_test_data as td
from utils.helpers import unique

GEO_RE = r"-?\d+\.\d+\s*,\s*-?\d+\.\d+"


@dataclass
class PointCtx:
    page: Page
    explorer: NetworkExplorerPage
    tree: CoveragePanel
    modal: AddPointModal
    details: RowDetailsModal
    region: str
    network: str
    row: str
    region_id: str = ""
    network_id: str = ""
    row_id: str = ""
    placement_position: tuple[float, float] | None = None
    placement_geo: tuple[float, float] | None = None  # lat, lng from the modal


def modal_ctx(page: Page, credentials: tuple[str, str], **options) -> PointCtx:
    """Prepare the shared fixture and open its Add Point modal."""
    return prepare_point_ctx(page, credentials, open_modal=True, **options)


def parse_geo(text: str) -> tuple[float, float]:
    lat, lng = (float(part) for part in text.split(","))
    return lat, lng


def drag_modal_marker(page: Page, modal: AddPointModal, dx: int, dy: int = 0) -> None:
    """Drag the draggable marker of a point modal's map by (dx, dy) px."""
    markers = modal.map_container.locator(".leaflet-marker-draggable")
    marker = markers.last if markers.count() else modal.map_container.locator(".leaflet-marker-icon").last
    box = marker.bounding_box()
    assert box, "Modal map marker has no bounding box"
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.wait_for_timeout(150)
    page.mouse.move(x + dx, y + dy, steps=20)
    page.wait_for_timeout(150)
    page.mouse.up()
    page.wait_for_timeout(700)


def watch_dialogs(page: Page) -> list[str]:
    dialogs: list[str] = []
    page.on("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
    return dialogs


def expect_no_modal(page: Page) -> None:
    expect(page.get_by_role("heading", name=td.MODAL_TITLE)).to_have_count(0)


def create_and_verify(ctx: PointCtx, name: str, **fields) -> None:
    create_named_point(ctx.modal, name=name, **fields)
    hover_and_expect_point(ctx, name.strip(), fields.get("type_code", td.TYPE_CHAMBER))


def create_typed_point(page: Page, credentials: tuple[str, str], label: str, type_code: str) -> None:
    ctx = modal_ctx(page, credentials)
    assert re.search(GEO_RE, ctx.modal.geo_value())
    create_and_verify(
        ctx, unique(f"Point_{label}_Create_Test"),
        type_code=type_code, landmark=td.POINT_LANDMARK,
    )


def free_horizontal_pair(page: Page) -> list[tuple[float, float]]:
    """Find separated empty spots at the same height for coordinate checks."""
    wait_for_points_loaded(page)
    candidates = [
        (x / 100, y / 100)
        for y in range(26, 71, 3)
        for x in range(34, 75, 2)
    ]
    for attempt in range(td.MAX_ZOOM_STEPS + 1):
        free = free_positions(page, candidates)
        by_row: dict[float, list[float]] = {}
        for x, y in free:
            by_row.setdefault(y, []).append(x)
        for y, xs in by_row.items():
            xs.sort()
            for left in xs:
                right = next((x for x in xs if x - left >= 0.12), None)
                if right is not None:
                    return [(left, y), (right, y)]
        if attempt < td.MAX_ZOOM_STEPS:
            page.get_by_title("Zoom in").first.click()
            wait_for_markers_settled(page, quiet_ms=450, timeout_ms=15000)
    raise AssertionError("No two free spots at the same height")


def fill_then_discard(page: Page, credentials: tuple[str, str], discard) -> None:
    modal = modal_ctx(page, credentials).modal
    name = unique("Point_Discard_Test")
    modal.select_type(td.TYPE_CHAMBER)
    modal.fill_point_name(name)
    discard(modal)
    modal.verify_modal_closed()
    show_isolated_points(page)
    expect(page.get_by_text(name, exact=True)).to_have_count(0)


def toggle_category(page: Page, name: str) -> None:
    show_isolated_points(page)
    expect(category(page, name)).to_be_visible()
    checkbox = page.get_by_role("checkbox", name=re.compile(rf"\b{name}\b", re.I))
    checkbox.uncheck()
    expect(checkbox).not_to_be_checked()


def bulk_modal(page: Page, credentials: tuple[str, str]) -> AddPointModal:
    modal = modal_ctx(page, credentials).modal
    modal.open_bulk_tab()
    return modal


def bulk_coordinates(count: int) -> list[tuple[float, float]]:
    """Spread CSV points across the map area with a per-run coordinate offset."""
    if count < 1:
        return []
    lat_low, lat_high = td.BULK_LAT_RANGE
    lng_low, lng_high = td.BULK_LNG_RANGE
    run_offset = (int(unique("")[1:], 16) % 5000 + 1) / 1_000_000
    return [
        (round(lat_low + (lat_high - lat_low) * (i + 1) / (count + 1) + run_offset, 6),
         round(lng_low + (lng_high - lng_low) * (i + 1) / (count + 1) + run_offset, 6))
        for i in range(count)
    ]


def bulk_csv(*names: str) -> str:
    details = (
        ("PO", "Main street", "true"),
        ("CH", "Near junction", "true"),
        ("PP", "", "false"),
    )
    coordinates = bulk_coordinates(len(names))
    rows = []
    for index, (name, (lat, lng)) in enumerate(zip(names, coordinates)):
        kind, landmark, active = details[index % len(details)]
        rows.append(f"{name},{kind},{lat:.6f},{lng:.6f},{landmark},{active}")
    return "\n".join([td.CSV_HEADER, *rows])


def bulk_names(prefix: str) -> list[str]:
    return [unique(f"{prefix}_{kind}") for kind in ("PO", "CH", "PP")]


def expect_csv_rejected(modal: AddPointModal) -> None:
    modal.expect_rows_ready(0)
    expect(modal.import_button).to_be_disabled()


# --- Fixtures ---------------------------------------------------------------
def ensure_fixture_row(page, tree, explorer, network: str, row: str):
    ensure_row(
        page, tree, explorer, td.REGION_NAME, network, row,
        network_polygon_points=td.NETWORK_POLYGON_POINTS,
        polygon_points=td.ROW_POLYGON_POINTS,
        active=True,
    )


def prepare_point_ctx(
    page: Page,
    credentials: tuple[str, str],
    *,
    select_row: bool = True,
    second_network: bool = False,
    lalitpur: bool = False,
    open_modal: bool = False,
) -> PointCtx:
    """Log in, ensure fixtures, optionally select the row and open the modal."""
    explorer = login_and_open_coverage(page, credentials)
    tree = CoveragePanel(page)

    ensure_fixture_row(page, tree, explorer, td.NETWORK_NAME, td.ROW_NAME)
    if second_network:
        ensure_fixture_row(page, tree, explorer, td.NETWORK_SECOND, td.ROW_SECOND)
    if lalitpur:
        ensure_fixture_row(page, tree, explorer, td.NETWORK_LALITPUR, td.ROW_LALITPUR)

    region_id = tree.get_region_id(td.REGION_NAME)
    tree.expand_region(td.REGION_NAME)
    network_id = tree.get_network_id(region_id, td.NETWORK_NAME)
    tree.expand_network(region_id, td.NETWORK_NAME)

    ctx = PointCtx(
        page=page, explorer=explorer, tree=tree,
        modal=AddPointModal(page), details=RowDetailsModal(page),
        region=td.REGION_NAME, network=td.NETWORK_NAME, row=td.ROW_NAME,
        region_id=region_id, network_id=network_id,
        row_id=tree.get_row_id(network_id, td.ROW_NAME),
    )
    if select_row:
        select_row_checkbox(ctx)
    if open_modal:
        open_add_point_modal(ctx)
    return ctx


# --- Coverage selection -----------------------------------------------------
def select_row_checkbox(ctx: PointCtx, *, checked: bool = True):
    ctx.tree.expand_region(ctx.region)
    ctx.tree.expand_network(ctx.region_id, ctx.network)
    ctx.details.row_checkbox(ctx.row_id, ctx.row).set_checked(checked)


def select_named_row_checkbox(ctx: PointCtx, network_id: str, row_name: str):
    ctx.tree.expand_region(ctx.region)
    row_id = ctx.tree.get_row_id(network_id, row_name)
    ctx.details.row_checkbox(row_id, row_name).check()


# --- Placement mode ---------------------------------------------------------
def add_marker_button(page: Page):
    # The title changes while placement mode is active.
    return page.locator('[title="Add marker"], [title*="Click on map to add a point"]')


def toggle_placement_mode(page: Page):
    """Toggle and wait only until the control's title actually changes."""
    button = add_marker_button(page)
    expect(button).to_be_visible(timeout=8000)
    before = button.get_attribute("title")
    button.click()
    expect(button).not_to_have_attribute("title", before, timeout=5000)


# Anchor (bottom centre) and box of every rendered main-map marker, in one call.
_MARKERS_JS = """els => els.map(e => {
  const r = e.getBoundingClientRect();
  return {left: r.left, top: r.top, right: r.right, bottom: r.bottom};
})"""


def _main_map(page: Page):
    return page.locator(".leaflet-container").first


def main_map_marker_count(page: Page) -> int:
    return _main_map(page).locator(".leaflet-marker-icon").count()


def expect_main_map_marker_count_to_decrease(page: Page, previous_count: int) -> None:
    page.wait_for_function(
        """before => {
          const map = document.querySelector('.leaflet-container');
          return map && map.querySelectorAll('.leaflet-marker-icon').length < before;
        }""",
        arg=previous_count,
        timeout=15000,
    )


def _marker_rects(page: Page) -> list[dict]:
    return _main_map(page).locator(".leaflet-marker-icon").evaluate_all(_MARKERS_JS)


def wait_for_markers_settled(page: Page, quiet_ms: int = 600, timeout_ms: int = 8000):
    """Return once marker positions stop changing (they load asynchronously)."""
    last, stable = None, 0
    for _ in range(timeout_ms // 150):
        current = _marker_rects(page)
        stable = stable + 150 if current == last else 0
        if stable >= quiet_ms:
            return
        last = current
        page.wait_for_timeout(150)
    raise AssertionError("Map markers did not settle")


# One browser call: read every clickable item once, then test positions in memory.
_FREE_SPOTS_JS = """([positions, gap]) => {
  const map = document.querySelector('.leaflet-container');
  const box = map.getBoundingClientRect();
  const busy = [];
  for (const el of map.querySelectorAll('.leaflet-marker-icon, '
                                        + 'path.leaflet-interactive, circle.leaflet-interactive')) {
    const r = el.getBoundingClientRect();
    if (r.width && r.width < 80 && r.height < 80) busy.push(r);
  }
  const blocked = (x, y) => {
    const el = document.elementFromPoint(x, y);
    return !el || !map.contains(el)
      || !!el.closest('.leaflet-marker-pane, .leaflet-control, .leaflet-tooltip, '
                      + '.leaflet-popup, button');
  };
  return positions.filter(([fx, fy]) => {
    const x = box.left + box.width * fx, y = box.top + box.height * fy;
    const near = busy.some(r => Math.hypot(Math.max(r.left - x, 0, x - r.right),
                                           Math.max(r.top - y, 0, y - r.bottom)) < gap);
    return !near && ![[0, 0], [-20, 0], [20, 0], [0, -20], [0, 20]]
      .some(([dx, dy]) => blocked(x + dx, y + dy));
  });
}"""


def free_positions(
    page: Page,
    positions: list,
    *,
    gap: float | None = None,
) -> list[tuple[float, float]]:
    page.mouse.move(0, 0)
    found = page.evaluate(
        _FREE_SPOTS_JS,
        [
            positions,
            td.MIN_MARKER_GAP_PX if gap is None else gap,
        ],
    )
    return [tuple(p) for p in found]


def is_spot_free(page: Page, pos: tuple[float, float]) -> bool:
    return bool(free_positions(page, [pos]))


def wait_for_points_loaded(page: Page):
    """Saved points load asynchronously after the checkbox is switched on."""
    show_isolated_points(page, True)
    expect(page.get_by_text(re.compile(r"\d+\s+points? on map", re.I)).first).to_be_visible(
        timeout=20000)
    wait_for_markers_settled(page, quiet_ms=300, timeout_ms=15000)


def _current_map_zoom(page: Page) -> int:
    """Read the current Leaflet zoom level from a rendered tile URL."""
    zoom = page.evaluate("""
        () => {
            const map = document.querySelector('.leaflet-container');
            if (!map) return null;

            for (const tile of map.querySelectorAll('img.leaflet-tile')) {
                const match = tile.src.match(/\\/(\\d+)\\/\\d+\\/\\d+/);
                if (match) return Number(match[1]);
            }

            return null;
        }
    """)

    if zoom is None:
        raise AssertionError("Could not determine the current map zoom level")

    return zoom


def _pan_map(page: Page, direction: str) -> None:
    """
    Pan geographically in the requested direction.

    Dragging the map moves its contents in the opposite direction.
    """
    map_box = _main_map(page).bounding_box()
    assert map_box, "Main map bounding box not available"

    cx = map_box["x"] + map_box["width"] / 2
    cy = map_box["y"] + map_box["height"] / 2

    dx = map_box["width"] * 0.65
    dy = map_box["height"] * 0.65

    movement = {
        "right": (-dx, 0),
        "left": (dx, 0),
        "down": (0, -dy),
        "up": (0, dy),
    }

    if direction not in movement:
        raise ValueError(f"Unsupported pan direction: {direction}")

    move_x, move_y = movement[direction]

    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + move_x, cy + move_y, steps=12)
    page.mouse.up()

    page.wait_for_timeout(350)
    wait_for_markers_settled(
        page,
        quiet_ms=350,
        timeout_ms=15000,
    )


def _spiral_directions(limit: int):
    """
    Generate an expanding search pattern:
    right, down, left, left, up, up, right, right, right...
    """
    directions = ("right", "down", "left", "up")

    for leg in range(1, limit + 1):
        direction = directions[(leg - 1) % 4]
        repeat = (leg + 1) // 2

        for _ in range(repeat):
            yield direction


def _change_map_zoom(page: Page, target_zoom: int) -> bool:
    """Move toward a target zoom level using the visible Leaflet controls."""
    current = _current_map_zoom(page)

    while current != target_zoom:
        title = "Zoom in" if target_zoom > current else "Zoom out"
        control = page.get_by_title(title).first

        if not control.count() or not control.is_visible():
            return False

        classes = control.get_attribute("class") or ""
        if "leaflet-disabled" in classes:
            return False

        control.click()

        wait_for_markers_settled(
            page,
            quiet_ms=450,
            timeout_ms=15000,
        )

        updated = _current_map_zoom(page)

        if updated == current:
            return False

        current = updated

    return True


def _scan_current_viewport(
    page: Page,
    candidates: list[tuple[float, float]],
    base_zoom: int,
) -> tuple[float, float] | None:
    """Find the first clear grid position in the current viewport."""
    current_zoom = _current_map_zoom(page)

    # Keep approximately the same geographic clearance at every zoom.
    gap = td.MIN_MARKER_GAP_PX * (2 ** (current_zoom - base_zoom))

    free = free_positions(
        page,
        candidates,
        gap=gap,
    )

    return free[0] if free else None


def find_clear_position(page: Page) -> tuple[float, float]:
    """
    Dynamically search for a clear point location.

    Search order:
      1. Scan the current viewport.
      2. Pan in an expanding spiral and scan each viewport.
      3. Zoom in once and scan again.
      4. Zoom out progressively and repeat the search.

    Returns normalized coordinates for the current viewport.
    """
    wait_for_points_loaded(page)

    base_zoom = _current_map_zoom(page)

    # Consistent grid across almost the entire visible map.
    # The outer margin avoids map controls and viewport edges.
    candidates = [
        (x / 100, y / 100)
        for y in range(12, 89, 8)
        for x in range(12, 89, 8)
    ]

    max_pan_steps = 16

    # Start at the current zoom, inspect a closer view, then progressively
    # expand the geographical search area.
    zoom_targets = (
        [base_zoom, base_zoom + 1]
        + [
            base_zoom - step
            for step in range(1, td.MAX_ZOOM_STEPS + 1)
        ]
    )

    for target_zoom in zoom_targets:

        if not _change_map_zoom(page, target_zoom):
            continue

        # Check the current viewport before moving.
        position = _scan_current_viewport(
            page,
            candidates,
            base_zoom,
        )

        if position is not None:
            return position

        # Search neighboring viewports in an expanding spiral.
        for direction in _spiral_directions(max_pan_steps):

            _pan_map(page, direction)

            position = _scan_current_viewport(
                page,
                candidates,
                base_zoom,
            )

            if position is not None:
                return position

    raise AssertionError(
        "No free map position found after scanning the available "
        "viewports and zoom levels. Check map boundaries or test data."
    )


def click_map_at(page: Page, pos: tuple[float, float]):
    map_box = _main_map(page)
    expect(map_box).to_be_visible(timeout=8000)
    box = map_box.bounding_box()
    assert box, "Main map bounding box not available"
    map_box.click(position={"x": box["width"] * pos[0], "y": box["height"] * pos[1]})


def open_add_point_modal(ctx: PointCtx, pos=None) -> AddPointModal:
    # Choose the spot BEFORE placement mode so the click follows immediately.
    pos = pos or find_clear_position(ctx.page)
    toggle_placement_mode(ctx.page)
    click_map_at(ctx.page, pos)
    ctx.placement_position = pos
    details = ctx.page.get_by_role("heading", name=td.POINT_DETAILS_TITLE)
    expect(ctx.modal.modal_heading.or_(details).first).to_be_visible(timeout=15000)
    assert not details.count(), (
        f"Placement click hit an existing point: {details.first.inner_text()}")
    ctx.modal.verify_modal_open()
    expect(ctx.modal.geo_input).to_have_value(re.compile(r"\d+\.\d+\s*,\s*\d+\.\d+"))
    lat, lng = (float(v) for v in ctx.modal.geo_value().split(","))
    ctx.placement_geo = (lat, lng)
    return ctx.modal


# --- Create helpers ---------------------------------------------------------
def create_named_point(
    modal: AddPointModal,
    *,
    name: str,
    type_code: str = td.TYPE_CHAMBER,
    landmark: str = "",
    active: bool = True,
):
    if type_code not in td.TYPES_WITH_NAME:
        raise ValueError(f"{type_code} is not a named type")
    modal.select_type(type_code)
    modal.fill_point_name(name)
    if landmark:
        modal.fill_landmark(landmark)
    modal.set_active(active)
    modal.create()
    modal.verify_modal_closed()


def create_unnamed_point(modal: AddPointModal, type_code: str):
    """Cabinet and Box have no Point Name."""
    modal.select_type(type_code)
    modal.create()
    modal.verify_modal_closed()


def create_point_via_map(
    ctx: PointCtx, *, name: str, type_code: str = td.TYPE_CHAMBER,
    pos=None, landmark: str = "",
) -> str:
    saved = unique(name)
    open_add_point_modal(ctx, pos)
    create_named_point(ctx.modal, name=saved, type_code=type_code, landmark=landmark)
    return saved


# --- Isolated points panel --------------------------------------------------
def show_isolated_points(page: Page, checked: bool = True):
    toast = page.get_by_role("status").filter(has_text=td.SUCCESS_PATTERN)
    if toast.count() and toast.get_by_role("button").count():
        try:
            toast.get_by_role("button").first.click(timeout=3000)
            expect(toast).to_be_hidden(timeout=5000)
        except (PlaywrightTimeoutError, AssertionError):
            pass  # the toast closed by itself while it was being dismissed
    page.get_by_role(
        "checkbox", name=re.compile(r"Show isolated points", re.I)
    ).set_checked(checked)


def read_isolated_count(page: Page) -> int:
    """Show the panel, wait for its counter and return the number."""
    show_isolated_points(page, True)
    counter = page.get_by_text(re.compile(r"\d+\s+points? on map", re.I)).first
    expect(counter).to_be_visible(timeout=10000)
    return int(re.search(r"(\d+)\s+points?", counter.inner_text(), re.I).group(1))


def expect_isolated_count(page: Page, expected: int):
    """Auto-waits for the counter to reach the expected value."""
    show_isolated_points(page, True)
    expect(page.get_by_text(re.compile(r"\d+\s+points? on map", re.I)).first).to_contain_text(
        re.compile(rf"(?<!\d){expected}\s+points? on map", re.I), timeout=15000)


def category(page: Page, name: str):
    code = {"Linked": "C1", "Unlinked": "C2"}[name]
    return page.get_by_text(re.compile(rf"\b{name}\s*\({code}\)", re.I)).first


# --- Hover card and point details -------------------------------------------
# Finds hover cards by content, independent of CSS classes: a visible element
# whose text is exactly three lines (type, point code, name).
_HOVER_CARDS_JS = """([types, codePattern]) => {
  const code = new RegExp(codePattern);
  const lines = e => (e.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean);
  const isCard = e => {
    if (!/P\\d{4}/.test(e.textContent)) return false;  // cheap check before innerText
    const l = lines(e);
    return l.length === 3 && types.includes(l[0]) && code.test(l[1])
      && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  };
  const found = [...document.querySelectorAll('body *')].filter(isCard);
  return found.filter(e => !found.some(o => o !== e && e.contains(o))).map(lines);
}"""


def _hover_cards(page: Page) -> list[list[str]]:
    return page.evaluate(_HOVER_CARDS_JS, [list(td.TYPE_LABELS.values()), td.POINT_CODE_PATTERN])


# Screen pixel of a lat/lng, worked out from a loaded map tile (.../z/x/y.png),
# so it stays correct after the map pans, zooms or re-fits.
_GEO_TO_SCREEN_JS = r"""([lat, lng]) => {
  const map = document.querySelector('.leaflet-container');
  let best = null;
  for (const img of map.querySelectorAll('img.leaflet-tile')) {
    const m = img.src.match(/\/(\d+)\/(\d+)\/(\d+)(?:@2x)?\.(?:png|jpe?g|webp)/);
    const r = img.getBoundingClientRect();
    if (!m || !r.width) continue;
    const score = Math.abs(r.width - 256);          // prefer the current zoom level
    if (!best || score < best.score) best = {score, r, z: +m[1], x: +m[2], y: +m[3]};
  }
  if (!best) return null;
  const n = 2 ** best.z, rad = lat * Math.PI / 180;
  const wx = (lng + 180) / 360 * n;
  const wy = (1 - Math.asinh(Math.tan(rad)) / Math.PI) / 2 * n;
  const box = map.getBoundingClientRect();
  return {x: best.r.left + (wx - best.x) * best.r.width,
          y: best.r.top + (wy - best.y) * best.r.height,
          left: box.left, top: box.top, width: box.width, height: box.height};
}"""


def _screen_position(ctx: PointCtx) -> dict:
    assert ctx.placement_geo, "No saved point coordinates"
    spot = ctx.page.evaluate(_GEO_TO_SCREEN_JS, list(ctx.placement_geo))
    assert spot, "No map tile with a z/x/y address was found"
    return spot


def _bring_into_view(ctx: PointCtx):
    """Drag the map until the point is clear of the toolbars and panels."""
    for _ in range(6):
        spot = _screen_position(ctx)
        fx = (spot["x"] - spot["left"]) / spot["width"]
        fy = (spot["y"] - spot["top"]) / spot["height"]
        if 0.25 <= fx <= 0.70 and 0.20 <= fy <= 0.70:
            return
        cx = spot["left"] + spot["width"] * 0.5
        cy = spot["top"] + spot["height"] * 0.45
        dx = max(-spot["width"] * 0.3, min(spot["width"] * 0.3, cx - spot["x"]))
        dy = max(-spot["height"] * 0.3, min(spot["height"] * 0.3, cy - spot["y"]))
        ctx.page.mouse.move(cx, cy)
        ctx.page.mouse.down()
        ctx.page.mouse.move(cx + dx, cy + dy, steps=8)
        ctx.page.mouse.up()
        wait_for_markers_settled(ctx.page, quiet_ms=450, timeout_ms=15000)
    raise AssertionError(f"Could not bring point {ctx.placement_geo} into view")


# Hover heights above the coordinate: pin body first, then the dot itself.
_PIN_OFFSETS = (24, 16, 32, 0)


def _hover_until(ctx: PointCtx, found) -> bool:
    """Hover the point's coordinate until found() is true (about 10 s at most)."""
    wait_for_points_loaded(ctx.page)
    _bring_into_view(ctx)
    for _ in range(8):
        for offset in _PIN_OFFSETS:
            spot = _screen_position(ctx)
            ctx.page.mouse.move(0, 0)
            ctx.page.mouse.move(spot["x"], spot["y"] - offset)
            ctx.page.wait_for_timeout(250)
            if found():
                return True
        ctx.page.wait_for_timeout(300)
    return False


def hover_and_expect_point(ctx: PointCtx, name: str, type_code: str = td.TYPE_CHAMBER) -> str:
    """
    Hover the new point's own marker. Exactly one card must appear, with this
    point's type and name. For Box, pass a name pattern (the app generates it).
    Returns the point code.
    """
    def matches(shown: str) -> bool:
        if type_code == td.TYPE_BOX:
            return re.fullmatch(name, shown) is not None
        return shown == name

    seen = []

    def found() -> bool:
        cards = _hover_cards(ctx.page)
        seen.extend(c for c in cards if c not in seen)
        return len(cards) == 1 and matches(cards[0][2])

    assert _hover_until(ctx, found), (
        f"No hover card for {name!r} at {ctx.placement_geo}; cards seen: {seen}")
    shown_type, code, _ = _hover_cards(ctx.page)[0]
    assert shown_type == td.TYPE_LABELS[type_code], f"Wrong type on hover: {shown_type!r}"
    return code


def hover_and_expect_cabinet_stack(ctx: PointCtx):
    """A cabinet and its chambers share one pin. Hover only, never click."""
    message = ctx.page.get_by_text(
        f"{td.CABINET_STACK_SIZE} points at this spot. Click to choose one.", exact=True)
    assert _hover_until(ctx, message.is_visible), (
        f"No {td.CABINET_STACK_SIZE}-point message at {ctx.placement_geo}")


# Click cabinet stack pins until the stack popup opens, then check its contents.
CABINET_NAME_RE = re.compile(r"CAB(\d+)")
_STACK_HEADER_RE = re.compile(r"(\d+)\s+points at this spot", re.I)


def _stack_popup(page: Page):
    # The hover tooltip has similar text, but it is a .leaflet-tooltip, not a popup.
    return page.locator(".leaflet-popup").filter(has_text=_STACK_HEADER_RE)


def open_stack_popup(ctx: PointCtx):
    """Click the pin at ctx.placement_geo until its 'N points at this spot' list opens."""
    popup = _stack_popup(ctx.page)
    show_isolated_points(ctx.page, True)  # keep markers on; no counter needed
    wait_for_markers_settled(ctx.page, quiet_ms=450, timeout_ms=15000)
    _bring_into_view(ctx)
    for _ in range(3):
        for offset in _PIN_OFFSETS:
            spot = _screen_position(ctx)
            ctx.page.mouse.click(spot["x"], spot["y"] - offset)
            try:
                expect(popup).to_be_visible(timeout=2000)
                return popup
            except AssertionError:
                continue  # missed the pin; try the next height
    raise AssertionError(f"No stack popup opened for the pin at {ctx.placement_geo}")


def _stack_entries(popup) -> tuple[int, list[tuple[str, str]]]:
    """Return the header count and the (name, type) pairs listed under it."""
    lines = [line.strip() for line in popup.inner_text().splitlines() if line.strip()]
    start = next(i for i, line in enumerate(lines) if _STACK_HEADER_RE.search(line))
    total = int(_STACK_HEADER_RE.search(lines[start]).group(1))
    body = lines[start + 1:]
    return total, list(zip(body[0::2], body[1::2]))


def close_stack_popup(popup) -> None:
    popup.get_by_text("×", exact=True).click()
    expect(popup).to_be_hidden(timeout=5000)


def read_cabinet_stack(ctx: PointCtx) -> str:
    """
    Open the new cabinet's stack and return its generated name (e.g. 'CAB18').
    Also checks the stack has one cabinet and that every chamber is named after it.
    """
    cabinet_label = td.TYPE_LABELS.get(td.TYPE_CABINET, "Cabinet")
    chamber_label = td.TYPE_LABELS.get(td.TYPE_CHAMBER, "Chamber")

    popup = open_stack_popup(ctx)
    expect(popup).to_contain_text(cabinet_label, timeout=10000)
    total, entries = _stack_entries(popup)

    cabinets = [name for name, kind in entries if kind == cabinet_label]
    assert len(cabinets) == 1, f"Expected one cabinet in the stack, got {cabinets}"
    cabinet = cabinets[0]
    assert CABINET_NAME_RE.fullmatch(cabinet), f"Unexpected cabinet name {cabinet!r}"

    assert total == td.CABINET_STACK_SIZE, f"Stack header says {total} points"
    assert len(entries) == total, f"Header says {total}, list shows {len(entries)}"
    strays = [(name, kind) for name, kind in entries
              if name != cabinet
              and not (kind == chamber_label and name.startswith(f"{cabinet}_CH_"))]
    assert not strays, f"Entries not belonging to {cabinet}: {strays}"

    close_stack_popup(popup)
    return cabinet