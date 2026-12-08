"""
Coverage-tree setup flows (Region -> Network -> Row) shared by the Catalog suites.

All "ensure_*" helpers are idempotent: they create the entity through the UI
ONLY if it is not already in the Coverage tree, so re-runs reuse fixed-name
data and never collide.

`ctx` arguments are duck-typed: any object exposing ``page``, ``explorer``,
``tree``, ``region`` and ``region_id`` works (every suite has its own small
``Ctx`` dataclass).
"""
import re

from typing import Callable

from playwright.sync_api import Locator, Page, expect

from flows.auth_flow import open_coverage
from modals.add_network_modal import AddNetworkModal
from modals.add_region_modal import AddRegionModal
from modals.add_row_modal import AddRowModal
from modals.network_details_modal import NetworkDetailsModal
from pages.network_explorer_page import NetworkExplorerPage

TREE_TIMEOUT = 15000


class CoveragePanel:
    """
    Page object for the Coverage panel tree in Network Explorer.

    Regions, networks and rows are located by NAME. Their auto-generated IDs
    are read from the tree at runtime and remembered in:

        opened_region_id / opened_network_id / opened_row_id

    (Planned home: pages/coverage_panel.py - moving it only changes imports.)
    """

    def __init__(self, page: Page):
        self.page = page
        self._page = page

        self.opened_region_id: str | None = None
        self.opened_network_id: str | None = None
        self.opened_row_id: str | None = None

    def region_rows(self, region_name: str) -> Locator:
        """
        Locate the actual region BUTTON.

        Supports:
            G188 - Region Name
            Region: G188 - Region Name

        IMPORTANT:
        This returns a button, NOT the parent tree-row container.
        """

        pattern = re.compile(
            rf"^(?:Region:\s*)?\S+\s+-\s+{re.escape(region_name)}$"
        )

        return self._page.locator("button").filter(
            has_text=pattern
        )

    def region_expand_button(self, region_name: str) -> Locator:
        """Locate the expand control for a region in the Coverage tree."""
        return self._region_container(region_name).get_by_role(
            "button", name=re.compile(r"expand", re.I)
        ).first

    def network_rows(
        self,
        region_id: str,
        network_name: str
    ) -> Locator:
        """
        Locate a network button using its region ID and network name.

        Example:
            G188-D47 - Temporary Name
            Network: G188-D47 - Temporary Name
        """

        pattern = re.compile(
            rf"^(?:Network:\s*)?{re.escape(region_id)}-\S+\s+-\s+"
            rf"{re.escape(network_name)}$"
        )

        return self._page.locator("button").filter(
            has_text=pattern
        )

    def _region_container(self, region_name: str) -> Locator:
        """
        Locate the parent tree-row container of a region button.

        region_rows() returns the button. This method finds its
        containing .map-panel-tree-row.
        """

        region_button = self.region_rows(region_name).first

        return self._page.locator(
            ".map-panel-tree-row"
        ).filter(
            has=region_button
        ).first

    def get_region_id(self, region_name: str) -> str:
        row = self.region_rows(region_name).first

        expect(row).to_be_visible(timeout=15000)

        text = row.inner_text().strip()

        match = re.search(
            r"(?:Region:\s*)?(\S+)\s+-\s+",
            text
        )

        assert match, (
            f"Could not read a region ID from tree row. "
            f"Region: {region_name!r}, "
            f"Actual text: {text!r}"
        )

        return match.group(1)

    def get_network_id(
        self,
        region_id: str,
        network_name: str
    ) -> str:
        row = self.network_rows(
            region_id,
            network_name
        ).first

        expect(row).to_be_visible(timeout=15000)

        text = row.inner_text().strip()

        match = re.search(
            rf"({re.escape(region_id)}-\S+)\s+-\s+",
            text
        )

        assert match, (
            f"Could not read a network ID from tree row. "
            f"Network: {network_name!r}, "
            f"Actual text: {text!r}"
        )

        return match.group(1)

    def expand_region(self, region_name: str):
        """
        Expand the region if it is collapsed.

        If the region is already expanded, do nothing.
        """

        row = self._region_container(region_name)

        expect(row).to_be_visible(timeout=15000)

        expand_button = row.get_by_role(
            "button",
            name=re.compile(r"expand", re.I)
        )

        collapse_button = row.get_by_role(
            "button",
            name=re.compile(r"collapse", re.I)
        )

        # Expand first: the collapse locator may also match controls nested
        # under this row, even while the region itself is collapsed.
        if expand_button.count() > 0 and expand_button.first.is_visible():
            expand_button.first.click()

            expect(
                collapse_button.first
            ).to_be_visible(timeout=10000)

            return

        # No visible expand control means the region is already expanded.
        if collapse_button.count() > 0 and collapse_button.first.is_visible():
            return

        raise AssertionError(
            f"Could not find the expand/collapse button "
            f"for region {region_name!r}. "
            f"Region row text: {row.inner_text()!r}"
        )


    def add_network_button(self, region_name: str) -> Locator:
        """
        Locate the '+' button on the region's tree-row container.
        """

        row = self._region_container(region_name)

        named = row.get_by_role(
            "button",
            name=re.compile(r"add network", re.I)
        )

        if named.count() > 0:
            return named.first

        # Fallback: the '+' is the right-most button in the row.
        return row.locator("button").last

    def open_add_network(self, region_name: str):
        """
        Click the region's '+' control to open Add Network.
        """

        button = self.add_network_button(region_name)

        expect(button).to_be_visible(timeout=15000)
        expect(button).to_be_enabled()

        button.click()

    def _network_container(self, region_id: str, network_name: str) -> Locator:
        """Parent .map-panel-tree-row for a network button."""
        network_button = self.network_rows(region_id, network_name).first
        return self._page.locator(".map-panel-tree-row").filter(
            has=network_button
        ).first

    def row_rows(self, network_id: str, row_name: str) -> Locator:
        """
        Locate a row button under a network.

        Example:
            G277-D01-R01 - Banner Check Row
            Row: G277-D01-R01 - Banner Check Row
        """
        pattern = re.compile(
            rf"^(?:Row:\s*)?{re.escape(network_id)}-\S+\s+-\s+"
            rf"{re.escape(row_name)}$"
        )
        return self._page.locator("button").filter(has_text=pattern)

    def expand_network(self, region_id: str, network_name: str):
        """Expand the network if collapsed so its rows are listed."""
        row = self._network_container(region_id, network_name)
        expect(row).to_be_visible(timeout=15000)

        expand_button = row.get_by_role(
            "button", name=re.compile(r"expand", re.I)
        )
        collapse_button = row.get_by_role(
            "button", name=re.compile(r"collapse", re.I)
        )

        if expand_button.count() > 0 and expand_button.first.is_visible():
            expand_button.first.click()
            expect(collapse_button.first).to_be_visible(timeout=10000)
            return

        if collapse_button.count() > 0 and collapse_button.first.is_visible():
            return

        # Some trees use a chevron without an accessible name – click first button.
        chevron = row.locator("button").first
        if chevron.count() > 0:
            chevron.click()
            self._page.wait_for_timeout(300)

    def add_row_button(self, region_id: str, network_name: str) -> Locator:
        """Locate the '+' (Add row) button on the network tree-row."""
        row = self._network_container(region_id, network_name)
        named = row.get_by_role(
            "button", name=re.compile(r"add row", re.I)
        )
        if named.count() > 0:
            return named.first
        return row.locator("button").last

    def open_add_row(self, region_name: str, network_name: str) -> str:
        """
        Expand the region, click the network's '+' to open Add Row.
        Returns the network ID read from the tree.
        """
        region_id = self.get_region_id(region_name)
        self.expand_region(region_name)
        network_id = self.get_network_id(region_id, network_name)

        button = self.add_row_button(region_id, network_name)
        expect(button).to_be_visible(timeout=15000)
        expect(button).to_be_enabled()
        button.click()

        self.opened_region_id = region_id
        self.opened_network_id = network_id
        return network_id

    def get_row_id(self, network_id: str, row_name: str) -> str:
        """
        Read the row ID from the Coverage tree button text.

        Formats supported:
            G288-D01-R01 - Row_Details_Test
            Row: G288-D01-R01 - Row_Details_Test
        """
        row = self.row_rows(network_id, row_name).first
        expect(row).to_be_visible(timeout=15000)
        text = row.inner_text().strip()
        # Strip optional "Row: " prefix
        text = re.sub(r"^Row:\s*", "", text, flags=re.I)
        # ID is everything before " - {row_name}"
        suffix = f" - {row_name}"
        if text.endswith(suffix):
            return text[: -len(suffix)].strip()
        # Fallback: first token that looks like G###-...-R##
        match = re.search(r"(G\d+[-\w]*R\d+)", text, re.I)
        if match:
            return match.group(1)
        raise AssertionError(f"Could not parse row ID from tree text: {text!r}")

    def open_for_row(
        self,
        region_name: str,
        network_name: str,
        row_name: str,
        wait_for_modal: bool = True,
    ) -> str:
        """
        Expand region + network, click the row LABEL to open Row Details.
        Returns the row ID read from the tree.
        """
        region_id = self.get_region_id(region_name)
        self.expand_region(region_name)
        network_id = self.get_network_id(region_id, network_name)
        self.expand_network(region_id, network_name)

        row_id = self.get_row_id(network_id, row_name)
        row_button = self.row_rows(network_id, row_name).first
        expect(row_button).to_be_visible(timeout=15000)
        # Click the label text of the row (not a sibling checkbox)
        row_button.click()

        self.opened_region_id = region_id
        self.opened_network_id = network_id
        self.opened_row_id = row_id

        if wait_for_modal:
            expect(
                self._page.get_by_role("heading", name="Row Details")
            ).to_be_visible(timeout=15000)

        return row_id

    def open_for_network(
        self,
        region_name: str,
        network_name: str,
        wait_for_modal: bool = True,
    ) -> str:
        """
        Open Network Details for a network identified by region NAME
        and network NAME.

        Returns the network ID read from the Coverage tree.
        """

        region_id = self.get_region_id(region_name)

        self.expand_region(region_name)

        network_id = self.get_network_id(
            region_id,
            network_name
        )

        self.network_rows(
            region_id,
            network_name
        ).first.click()

        if wait_for_modal:
            expect(
                NetworkDetailsModal.heading_locator(self._page)
            ).to_be_visible(timeout=15000)

        self.opened_region_id = region_id
        self.opened_network_id = network_id

        return network_id



# ---------------------------------------------------------------------------
# Reload
# ---------------------------------------------------------------------------
def reload_and_open_coverage(page: Page, explorer: NetworkExplorerPage) -> None:
    """Reload the page and re-open the Coverage panel (the tree collapses on reload)."""
    explorer.refresh_page()
    open_coverage(explorer)


def reload_coverage(ctx, *, network: str | None = None, debug: bool = False) -> None:
    """
    Reload, reopen Coverage and expand the context's region (and, optionally,
    `network`). The Coverage tree only shows server-side changes after a
    reload. Fails if the region ID changed across the reload.
    """
    reload_and_open_coverage(ctx.page, ctx.explorer)

    region_row = ctx.tree.region_rows(ctx.region).first
    expect(region_row).to_be_visible(timeout=TREE_TIMEOUT)

    refreshed_region_id = ctx.tree.get_region_id(ctx.region)
    assert refreshed_region_id == ctx.region_id, (
        f"Region ID changed after reload. "
        f"Expected: {ctx.region_id}, Actual: {refreshed_region_id}"
    )
    # expand_region is idempotent in CoveragePanel.
    ctx.tree.expand_region(ctx.region)
    if network is not None:
        ctx.tree.expand_network(ctx.region_id, network)

    if debug:
        print("\n===== COVERAGE RELOAD DEBUG =====")
        print("Region Name:", ctx.region)
        print("Region ID:", refreshed_region_id)
        print("Region Row:", region_row.inner_text())


def expect_visible_or_reload(
    locate: Callable[[], Locator],
    reload: Callable[[], None],
    *,
    timeout: int = TREE_TIMEOUT,
    quick_timeout: int = 3000,
) -> None:
    """
    Assert the located tree row is visible. The live tree may not have
    updated yet, so wait briefly first; if the row is still missing call
    `reload()` once and wait up to `timeout` for it.
    `locate` is called again after the reload (the tree is re-rendered).
    """
    try:
        expect(locate()).to_be_visible(timeout=min(timeout, quick_timeout))
        return
    except AssertionError:
        pass

    reload()
    expect(locate()).to_be_visible(timeout=timeout)


def expect_absent_after_reload(
    locate: Callable[[], Locator],
    reload: Callable[[], None],
    *,
    timeout: int = TREE_TIMEOUT,
) -> None:
    """Reload first so the absence check uses server-backed tree data."""
    reload()
    expect(locate()).to_have_count(0, timeout=timeout)


# ---------------------------------------------------------------------------
# Region
# ---------------------------------------------------------------------------
def wait_for_region_tree(page: Page) -> None:
    """At least one 'Region: <ID> - <Name>' row is rendered in the Coverage tree."""
    expect(
        page.locator("button").filter(has_text=re.compile(r"^Region:\s")).first
    ).to_be_visible(timeout=TREE_TIMEOUT)


def ensure_region(
    page: Page,
    tree: CoveragePanel,
    name: str,
    *,
    wait_for_idle: bool = False,
) -> None:
    """
    Create the region through Add Region (no polygon) ONLY if it is not in the
    Coverage tree yet. `wait_for_idle` additionally waits for network idle so
    the tree has finished loading before it is inspected.
    """
    wait_for_region_tree(page)
    if wait_for_idle:
        page.wait_for_load_state("networkidle")  # let the tree finish loading

    if tree.region_rows(name).count() == 0:
        AddRegionModal(page).create_region(name)
        expect(tree.region_rows(name).first).to_be_visible(timeout=TREE_TIMEOUT)


# ---------------------------------------------------------------------------
# Network
# ---------------------------------------------------------------------------
def create_network(
    page: Page,
    tree: CoveragePanel,
    explorer: NetworkExplorerPage,
    region_name: str,
    network_name: str,
    *,
    details: str = "",
    active: bool = True,
    polygon_points: list[tuple[float, float]] | None = None,
    reload: bool = True,
    expand_region: bool = False,
    wait_for_network: bool = False,
    region_id: str | None = None,
) -> None:
    """
    Create a network via the region's '+' control.

    polygon_points   coverage polygon to draw (None = leave the map empty)
    reload           reload Coverage afterwards (the tree only lists new
                     networks after a reload) and wait for the region row
    expand_region    after the reload, expand the region again
    wait_for_network finally wait until the new network row is in the tree
    """
    tree.open_add_network(region_name)
    AddNetworkModal(page).create_network(
        network_name,
        details=details,
        active=active,
        polygon_points=polygon_points,
    )

    if reload:
        reload_and_open_coverage(page, explorer)
        expect(tree.region_rows(region_name).first).to_be_visible(timeout=TREE_TIMEOUT)
        if expand_region:
            tree.expand_region(region_name)  # reload collapses the tree

    if wait_for_network:
        region_id = region_id or tree.get_region_id(region_name)
        expect(tree.network_rows(region_id, network_name).first).to_be_visible(
            timeout=TREE_TIMEOUT
        )


def ensure_network(
    page: Page,
    tree: CoveragePanel,
    explorer: NetworkExplorerPage,
    region_name: str,
    network_name: str,
    **create_kwargs,
) -> None:
    """
    Create the network under `region_name` ONLY if it is not already present.
    The region must already exist (call `ensure_region` first). `create_kwargs`
    are passed to `create_network`.
    """
    region_id = tree.get_region_id(region_name)
    tree.expand_region(region_name)  # expand BEFORE looking for the network
    if tree.network_rows(region_id, network_name).count() == 0:
        create_network(
            page,
            tree,
            explorer,
            region_name,
            network_name,
            region_id=region_id,
            **create_kwargs,
        )


# ---------------------------------------------------------------------------
# Row
# ---------------------------------------------------------------------------
def create_row(
    page: Page,
    tree: CoveragePanel,
    explorer: NetworkExplorerPage,
    region_name: str,
    network_name: str,
    row_name: str,
    *,
    active: bool = True,
    polygon_points: list[tuple[float, float]] | None = None,
    typed_name: str | None = None,
    details: str | None = None,
    remarks: str | None = None,
) -> None:
    """
    Create a row via the network's '+' control, then reload and wait for it.

    typed_name: text typed in Row Name when it differs from the saved name
                (e.g. leading/trailing spaces that the system trims).
    details / remarks: optional text for the Details and Remarks fields.
    """
    add_row = AddRowModal(page)
    network_id = tree.open_add_row(region_name, network_name)
    add_row.verify_modal_open()
    add_row.fill_row_name(typed_name if typed_name is not None else row_name)
    if details is not None:
        page.get_by_label(re.compile(r"^Details")).fill(details)
    if remarks is not None:
        page.get_by_label(re.compile(r"^Remarks")).fill(remarks)
    add_row.set_active(active)
    if polygon_points:
        add_row.draw_coverage_polygon(polygon_points)
    add_row.submit()
    add_row.verify_modal_closed()

    reload_and_open_coverage(page, explorer)
    expect(tree.region_rows(region_name).first).to_be_visible(timeout=TREE_TIMEOUT)
    region_id = tree.get_region_id(region_name)
    tree.expand_region(region_name)
    tree.expand_network(region_id, network_name)
    expect(tree.row_rows(network_id, row_name).first).to_be_visible(timeout=TREE_TIMEOUT)


def ensure_row(
    page: Page,
    tree: CoveragePanel,
    explorer: NetworkExplorerPage,
    region_name: str,
    network_name: str,
    row_name: str,
    *,
    network_polygon_points: list[tuple[float, float]] | None = None,
    wait_for_idle: bool = False,
    **row_kwargs,
) -> None:
    """
    Make sure region + network + row exist, creating only what is missing.
    `row_kwargs` are passed to `create_row`.
    """
    ensure_region(page, tree, region_name, wait_for_idle=wait_for_idle)
    ensure_network(
        page,
        tree,
        explorer,
        region_name,
        network_name,
        polygon_points=network_polygon_points,
        expand_region=True,
        wait_for_network=True,
    )
    region_id = tree.get_region_id(region_name)
    tree.expand_region(region_name)  # expand BEFORE reading the network ID
    network_id = tree.get_network_id(region_id, network_name)
    tree.expand_network(region_id, network_name)
    if tree.row_rows(network_id, row_name).count() == 0:
        create_row(page, tree, explorer, region_name, network_name, row_name, **row_kwargs)
