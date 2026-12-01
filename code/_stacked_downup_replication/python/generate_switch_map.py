#!/usr/bin/env python3
"""Figure B.3 (treatment_switches_map.png): number of switches into treatment per grid.

Reads data_output/intermediate/switch_map_grid{sample}.csv from _app_switch_map_table.do.
Never treated = gray, always treated = orange, switchers in four blue classes cut at the
p80/p90/p95 of the master table (10, 14, 19 switches); fewer switches are darker.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Patch

NEVER = "#6b6a66"
ALWAYS = "#eb6834"
SWITCH_CLASSES = [
    (0, 10, "0-10 switches", "#0d366b"),
    (11, 14, "11-14 switches", "#256abf"),
    (15, 19, "15-19 switches", "#6da7ec"),
    (20, float("inf"), "20+ switches", "#b7d3f6"),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--sample", default="")
    parser.add_argument("--figures-dir", type=Path,
                        help="Override the figure directory; defaults to OUTPUT_ROOT/figures.")
    parser.add_argument("--shared-root", type=Path,
                        help="sa_fires root containing proj_downwind (defaults to root parent)")
    return parser.parse_args()


def require(path: Path) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"Required input does not exist: {path}")
    return path


def main() -> None:
    options = parse_args()
    intermediate = options.root / "data_output" / "intermediate"
    shared = options.shared_root or options.root.parent
    figures = options.figures_dir or options.output_root / "figures"
    figures.mkdir(parents=True, exist_ok=True)

    table = pd.read_csv(require(intermediate / f"switch_map_grid{options.sample}.csv"))
    grid_candidates = [
        intermediate / "1-grid-generation.shp",
        shared / "proj_downwind" / "data_output" / "intermediate" / "1-grid-generation.shp",
    ]
    grid_path = next((path for path in grid_candidates if path.exists()), None)
    if grid_path is None:
        raise FileNotFoundError("1-grid-generation.shp was not found in either supported folder")
    grid = gpd.read_file(grid_path).rename(columns={"unq_s__": "unique_small_grid_id"})
    gdf = grid.merge(table, on="unique_small_grid_id", how="inner")
    unmatched = len(table) - gdf["unique_small_grid_id"].nunique()
    if unmatched:
        print(f"Warning: {unmatched:,} grids in the table are not in the shapefile")

    counts = table["group"].value_counts()
    fig, ax = plt.subplots(figsize=(10, 9))
    handles = [
        Patch(color=NEVER, label=f"Never treated ({counts.get('never', 0):,} grids)"),
        Patch(color=ALWAYS, label=f"Always treated ({counts.get('always', 0):,} grids)"),
    ]
    for group, color in [("never", NEVER), ("always", ALWAYS)]:
        subset = gdf[gdf["group"] == group]
        if not subset.empty:
            subset.plot(ax=ax, color=color, linewidth=0)

    switchers = gdf[gdf["group"] == "switcher"]
    switch_counts = table.loc[table["group"] == "switcher", "sum_switch_to_treat"]
    for low, high, label, color in SWITCH_CLASSES:
        subset = switchers[switchers["sum_switch_to_treat"].between(low, high)]
        if not subset.empty:
            subset.plot(ax=ax, color=color, linewidth=0)
        handles.append(Patch(color=color, label=f"{label} ({switch_counts.between(low, high).sum():,} grids)"))

    # Shown at a third of the page width in the paper: legend below, large text.
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0), ncol=2,
              frameon=False, fontsize=18, title="Grid status", title_fontsize=18)
    ax.set_title("September 2012 - August 2022", fontsize=16)
    ax.set_axis_off()
    out = figures / "treatment_switches_map.png"
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Generated {out}")


if __name__ == "__main__":
    main()
