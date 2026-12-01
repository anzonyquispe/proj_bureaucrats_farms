#!/usr/bin/env python3
"""Generate the active design maps formerly spread across notebooks."""

from __future__ import annotations

import argparse
from pathlib import Path

import geopandas as gpd
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle
import pandas as pd
from shapely.geometry import LineString
from shapely.ops import split, unary_union


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--sample", default="")
    parser.add_argument(
        "--figures-dir",
        type=Path,
        help="Override the figure directory; defaults to OUTPUT_ROOT/figures.",
    )
    parser.add_argument(
        "--shared-root",
        type=Path,
        help="sa_fires root containing data/input and proj_downwind (defaults to root parent)",
    )
    return parser.parse_args()


def require(path: Path) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"Required input does not exist: {path}")
    return path


def read_inputs(root: Path, shared: Path, sample: str):
    intermediate = root / "data_output" / "intermediate"
    data = pd.read_csv(
        require(intermediate / f"0_master_dataset{sample}.csv"),
        usecols=["unique_small_grid_id", "ac_uq_id", "year", "month", "downup_ac_pop"],
        low_memory=False,
    )
    grid_candidates = [
        intermediate / "1-grid-generation.shp",
        shared / "proj_downwind" / "data_output" / "intermediate" / "1-grid-generation.shp",
    ]
    grid_path = next((path for path in grid_candidates if path.exists()), None)
    if grid_path is None:
        raise FileNotFoundError("1-grid-generation.shp was not found in either supported folder")
    grid = gpd.read_file(grid_path)
    if "unq_s__" in grid:
        grid = grid.rename(columns={"unq_s__": "unique_small_grid_id"})
    acs = gpd.read_file(require(intermediate / "_0_2_3_ACs_right_shapefile.shp"))
    boundary_candidates = [
        root / "data" / "input" / "ac_boundaries" / "Constituencies_Boundaries_Post_2008.shp",
        shared / "data" / "input" / "ac_boundaries" / "Constituencies_Boundaries_Post_2008.shp",
    ]
    # Only map_grids.png needs the boundaries; the other maps run without them.
    boundary_path = next((path for path in boundary_candidates if path.exists()), None)
    boundaries = gpd.read_file(boundary_path) if boundary_path else None
    return intermediate, data, grid, acs, boundaries


def merge_grid_ids(intermediate: Path, sample: str, ac_id: int, year: int, month: int) -> pd.Series:
    """Grids of one AC-month in 0_master_merge_data_gen, the file the original maps used."""
    chunks = pd.read_csv(
        require(intermediate / f"0_master_merge_data_gen{sample}.csv"),
        usecols=["unique_small_grid_id", "ac_uq_id", "year", "month"],
        chunksize=5_000_000,
    )
    ids = [c.loc[c.ac_uq_id.eq(ac_id) & c.year.eq(year) & c.month.eq(month), "unique_small_grid_id"]
           for c in chunks]
    return pd.concat(ids).drop_duplicates()


def map_grids(figures: Path, grid: gpd.GeoDataFrame, acs: gpd.GeoDataFrame,
              boundaries: gpd.GeoDataFrame) -> None:
    selected_ac = acs.loc[acs.ac_uq_id.eq(780)]
    if selected_ac.empty:
        raise ValueError("AC 780, used by the original map, is absent")
    states = boundaries.loc[
        boundaries.STATE_UT.isin(["PUNJAB", "HARYANA", "UTTAR PRADESH", "BIHAR"])
    ]
    xmin, ymin, xmax, ymax = states.total_bounds
    fig, ax = plt.subplots(figsize=(30, 30))
    states.plot(ax=ax, color="#F08080", edgecolor=None)
    boundaries.boundary.plot(ax=ax, color="#336ece")
    ax.set(xlim=(xmin - 1, xmax + 1), ylim=(ymin - 1, ymax + 1))
    ax.axis("off")
    inset = fig.add_axes([0.6, 0.45, 0.3, 0.3])
    boundaries.plot(ax=inset, color="#F08080", edgecolor="black")
    boundaries.boundary.plot(ax=inset, color="#336ece", linewidth=0.5)
    grid.plot(ax=inset, facecolor="none", edgecolor="black", linewidth=0.1)
    ixmin, iymin, ixmax, iymax = selected_ac.total_bounds
    inset.set(xlim=(ixmin - 0.1, ixmax + 0.1), ylim=(iymin - 0.02, iymax + 0.02))
    inset.axis("off")
    inset.add_patch(Rectangle((0, 0), 1, 1, transform=inset.transAxes,
                              fill=False, color="red", lw=5))
    center = selected_ac.geometry.centroid.iloc[0]
    ax.add_patch(FancyArrowPatch(
        (center.x, center.y), (center.x + 5.4, center.y + 2.2),
        color="red", arrowstyle="->", lw=3, zorder=10,
    ))
    fig.savefig(figures / "map_grids.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def radius_map(figures: Path, ids: pd.Series, grid: gpd.GeoDataFrame,
               acs: gpd.GeoDataFrame) -> None:
    # ids: grids of AC 61 in Dec 2020 from merge_grid_ids (0_master_dataset adds grid 7351).
    ac_id = 61
    selected = gpd.GeoDataFrame(
        pd.DataFrame({"unique_small_grid_id": ids}).merge(grid),
        geometry="geometry",
        crs=grid.crs,
    )
    focus = selected.loc[selected.unique_small_grid_id.eq(7334)]
    if focus.empty:
        raise ValueError("Grid 7334, used by the original 12 km map, is absent")
    center = focus.geometry.centroid.to_crs(7755)
    buffer = center.buffer(12_000).to_crs(selected.crs)
    fig, ax = plt.subplots(figsize=(10, 8))
    selected.plot(ax=ax, edgecolor="black", facecolor="none")
    acs.loc[acs.ac_uq_id.eq(ac_id)].boundary.plot(ax=ax, edgecolor="black")
    buffer.boundary.plot(ax=ax, edgecolor="black", linewidth=1)
    center.to_crs(selected.crs).plot(ax=ax, color="black", marker="s", markersize=40)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(figures / "acs_grids_radius12km.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def time_map(data: pd.DataFrame, grid: gpd.GeoDataFrame, figures: Path,
             month: int, title: str, filename: str) -> None:
    values = data.loc[
        data.year.eq(2013) & data.month.eq(month),
        ["unique_small_grid_id", "downup_ac_pop"],
    ].drop_duplicates("unique_small_grid_id")
    mapped = gpd.GeoDataFrame(values.merge(grid), geometry="geometry", crs=grid.crs)
    mapped["plot_color"] = mapped.downup_ac_pop.map({0: "#CCCCCC", 1: "#8B0000"})
    fig, ax = plt.subplots(figsize=(8, 8))
    mapped.plot(ax=ax, color=mapped.plot_color, edgecolor="none", linewidth=0,
                antialiased=False)
    ax.set_title(title)
    ax.axis("off")
    fig.savefig(figures / filename, dpi=300, bbox_inches="tight")
    plt.close(fig)


# Figure 2 panels A-C: port of 32_Map_population.ipynb cells 33-35 (AC 912 in the
# _0_2_2 AC shapefile, fire grids 7289 and 5818), using 2010 grid population instead of
# the GPW 2015 raster. A grid split by the wind line gives each side its area share.
PANELS = [
    # file, fire grid, downwind side of y = x + c, arrow (dx, dy), arrow start offset,
    # fraction (x, y_num, line x-range, y_line, y_den)
    ("panel_A_downwind.png", 7289, "below", (1, -1), (-0.015, 0.015), (0.45, 0.15, (0.4, 0.5), 0.08, 0.055)),
    ("panel_B_downwind.png", 5818, "below", (1, -1), (-0.015, 0.015), (0.5, -0.015, (0.46, 0.54), -0.085, -0.10)),
    ("panel_C_upwind.png", 5818, "above", (-1, 1), (0.015, -0.015), (0.5, -0.015, (0.46, 0.54), -0.085, -0.10)),
]


def treatment_panels(intermediate: Path, shared: Path, figures: Path, grid: gpd.GeoDataFrame) -> None:
    acs = gpd.read_file(require(intermediate / "_0_2_2_final_ac_rural_clean_from_finalver15_only_polygon.shp"))
    acs["geometry"] = acs.geometry.buffer(0)
    polygon = acs.loc[acs.ac_uq_id.eq(912)]
    if polygon.empty:
        raise ValueError("AC 912, used by the original panels, is absent")
    # Grids whose largest area share lies in AC 912 (notebook cell 8).
    near = grid.loc[grid.intersects(polygon.union_all())].copy()
    near["area_grid"] = near.to_crs(7755).area
    pieces = gpd.overlay(near, acs[["ac_uq_id", "geometry"]])
    pieces["share"] = pieces.to_crs(7755).area / pieces["area_grid"]
    best = pieces.loc[pieces.groupby("unique_small_grid_id")["share"].idxmax()]
    ids = best.loc[best.ac_uq_id.eq(912), "unique_small_grid_id"]
    cells = near.loc[near.unique_small_grid_id.isin(ids)].copy()

    population = pd.read_parquet(require(intermediate / "small_grid_population_2010.parquet"),
                                 columns=["unique_small_grid_id", "population_2010"])
    pop = near.merge(population, on="unique_small_grid_id", how="left")
    pop["population_2010"] = pop["population_2010"].fillna(0)
    cells = cells.merge(population, on="unique_small_grid_id", how="left")
    cells["label"] = (cells["population_2010"].fillna(0) / 1000).round(0)

    fire_candidates = [
        intermediate / "fire.png",
        shared / "proj_downwind" / "tex" / "paper" / "figures" / "fire.png",
    ]
    fire_path = next((path for path in fire_candidates if path.exists()), None)
    if fire_path is None:
        raise FileNotFoundError("fire.png was not found")
    fire_img = mpimg.imread(fire_path)

    poly = polygon.union_all()
    minx, miny, maxx, maxy = poly.bounds
    extend = (maxx - minx) + (maxy - miny)
    for filename, fire_id, side, (dx, dy), (ox, oy), (fx, y_num, line_x, y_line, y_den) in PANELS:
        center = cells.loc[cells.unique_small_grid_id.eq(fire_id)].geometry.centroid.iloc[0]
        cp = center.y - center.x
        line = LineString([(minx - extend, minx - extend + cp), (maxx + extend, maxx + extend + cp)])
        down, up = [], []
        for part in split(poly, line).geoms:
            rp = part.representative_point()
            is_down = rp.y < rp.x + cp if side == "below" else rp.y > rp.x + cp
            (down if is_down else up).append(part)
        sides = gpd.GeoDataFrame({"side": ["down", "up"]},
                                 geometry=[unary_union(down), unary_union(up)], crs=polygon.crs)
        # Population of each side: 2010 grid population times the grid's area share on that side.
        inter = gpd.overlay(pop[["unique_small_grid_id", "population_2010", "geometry"]], sides)
        inter["share"] = inter.to_crs(7755).area / inter["unique_small_grid_id"].map(
            near.set_index("unique_small_grid_id")["area_grid"])
        totals = (inter["population_2010"] * inter["share"]).groupby(inter["side"]).sum()
        num = round(totals.get("down", 0) / 1000, 0)
        den = round(totals.get("up", 0) / 1000, 0)

        fig, ax = plt.subplots(figsize=(8, 6))
        sides[sides.side == "down"].plot(ax=ax, color="lightcoral", alpha=0.6)
        sides[sides.side == "up"].plot(ax=ax, color="lightblue", alpha=0.6)
        cells.boundary.plot(ax=ax, color="black", linewidth=0.5)
        polygon.plot(ax=ax, color="none", edgecolor="black", linewidth=1.5)
        size = 0.005
        ax.imshow(fire_img, extent=[center.x - size, center.x + size, center.y - size, center.y + size],
                  aspect="auto", zorder=9)
        ax.arrow(center.x + ox, center.y + oy, dx * 0.01, dy * 0.01,
                 head_width=0.005, head_length=0.005, fc="black", ec="black", zorder=11)
        ax.axis("off")
        for _, row in cells.iterrows():
            c = row.geometry.centroid
            ax.text(c.x, c.y, f"{row['label']:.0f}", fontsize=8, ha="center", va="center",
                    color="black", fontweight="bold")
        ax.text(fx, y_num, f"{num:,.0f}", transform=ax.transAxes, ha="center", va="top",
                fontsize=24, color="lightcoral", clip_on=False)
        ax.plot(line_x, [y_line, y_line],
                transform=ax.transAxes, color="black", lw=1.5, clip_on=False)
        ax.text(fx, y_den, f"{den:,.0f}", transform=ax.transAxes, ha="center", va="top",
                fontsize=24, color="lightblue", clip_on=False)
        fig.savefig(figures / filename, bbox_inches="tight", dpi=300)
        plt.close(fig)


def main() -> None:
    options = parse_args()
    shared = options.shared_root or options.root.parent
    figures = options.figures_dir or (options.output_root / "figures")
    figures.mkdir(parents=True, exist_ok=True)
    intermediate, data, grid, acs, boundaries = read_inputs(
        options.root, shared, options.sample
    )
    radius_ids = merge_grid_ids(intermediate, options.sample, 61, 2020, 12)

    def grid_overview() -> None:
        if boundaries is None:
            raise FileNotFoundError("Constituencies_Boundaries_Post_2008.shp was not found")
        map_grids(figures, grid, acs, boundaries)

    jobs = [
        ("acs_grids_radius12km.png", lambda: radius_map(figures, radius_ids, grid, acs)),
        ("march2013_plot.png", lambda: time_map(data, grid, figures, 3, "March 2013", "march2013_plot.png")),
        ("october2013_plot.png", lambda: time_map(data, grid, figures, 10, "October 2013", "october2013_plot.png")),
        ("map_grids.png", grid_overview),
        ("panel_A/B/C", lambda: treatment_panels(intermediate, shared, figures, grid)),
    ]
    # Run every map; report the ones that failed at the end so the job still fails.
    failed = []
    for name, job in jobs:
        try:
            job()
            print(f"Generated {name}")
        except Exception as error:  # noqa: BLE001
            failed.append(f"{name}: {error}")
    if failed:
        raise SystemExit("Not generated:\n  " + "\n  ".join(failed))


if __name__ == "__main__":
    main()
