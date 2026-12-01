#!/usr/bin/env python3
"""Generate the three active protest-design figures referenced by main.tex.

With --protest2, write only the protest map on the Gemini-based protest2 grids
(5km_plot_protest2.png, Figure C.2a)."""

from __future__ import annotations

import argparse
from pathlib import Path

import geopandas as gpd
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import pandas as pd


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument(
        "--shared-root",
        type=Path,
        help="sa_fires root containing data/input (defaults to root parent)",
    )
    parser.add_argument(
        "--protest2",
        action="store_true",
        help="Map the Gemini-based protest2 grids (5km_plot_protest2.png, Figure C.2a) only",
    )
    return parser.parse_args()


def require(path: Path) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"Required input does not exist: {path}")
    return path


def main() -> None:
    options = parse_args()
    root = options.root
    shared = options.shared_root or root.parent
    intermediate = root / "data_output" / "intermediate"
    figures = options.output_root / "figures"
    figures.mkdir(parents=True, exist_ok=True)

    states = gpd.read_file(require(
        shared / "data" / "input" / "admin-data" / "india" / "IND_adm" / "IND_adm1.shp"
    ))
    states = states.loc[states.NAME_1.isin(["Bihar", "Uttar Pradesh", "Punjab", "Haryana"])]
    # Reproduce the paper's map from grid_5km_plot.ipynb: the protest grid keeps
    # the shapefile-truncated id name, holds one row per grid (its largest
    # protest_place) and joins explicitly on the grid id.
    grid_file = "8_grids_ac_pr2_5km.csv" if options.protest2 else "8_grids_ac_pr_5km.csv"
    map_name = "5km_plot_protest2.png" if options.protest2 else "5km_plot.png"
    protest_grid = pd.read_csv(require(intermediate / grid_file))
    if "unq_s__" in protest_grid:
        protest_grid = protest_grid.rename(columns={"unq_s__": "unique_small_grid_id"})
    protest_grid = protest_grid.groupby("unique_small_grid_id", as_index=False)["protest_place"].max()
    intersection = pd.read_csv(require(intermediate / "_1_AC_grid_intersection.csv"))
    joined = intersection.merge(protest_grid, on="unique_small_grid_id", how="left")
    joined["protest_place"] = joined.protest_place.fillna(0)
    grid = gpd.read_file(require(intermediate / "1-grid-generation.shp"))
    if "unq_s__" in grid:
        grid = grid.rename(columns={"unq_s__": "unique_small_grid_id"})
    grid = grid[["unique_small_grid_id", "geometry"]].drop_duplicates("unique_small_grid_id")
    joined = gpd.GeoDataFrame(
        joined.merge(grid, on="unique_small_grid_id", how="inner"),
        geometry="geometry",
        crs=grid.crs,
    )
    joined["treat"] = joined.protest_place.gt(0).astype(int)
    constituencies = gpd.read_file(require(intermediate / "_0_2_3_ACs_right_shapefile.shp"))

    fig, ax = plt.subplots(figsize=(8, 8))
    states.boundary.plot(ax=ax, color="black")
    constituencies.boundary.plot(ax=ax, color="#2C4460", linewidth=0.2)
    joined.plot(
        ax=ax, color=joined.treat.map({0: "white", 1: "#2793F2"}), edgecolor="none", linewidth=0
    )
    ax.legend(
        handles=[
            mpatches.Patch(facecolor="#2793F2", edgecolor="black", linewidth=0.5, label="Treated"),
            mpatches.Patch(facecolor="white", edgecolor="black", linewidth=0.5, label="Control"),
        ],
        loc="upper right",
        frameon=False,
    )
    ax.axis("off")
    fig.savefig(figures / map_name, dpi=300, bbox_inches="tight")
    plt.close(fig)
    if options.protest2:
        print(f"Generated {map_name}")
        return

    protests = pd.read_csv(
        require(shared / "data" / "input" / "acled" / "2000-01-01-2025-05-13-South_Asia-India.csv"),
        sep=";",
    )
    protests["event_date"] = pd.to_datetime(protests.event_date, dayfirst=True)
    protests = protests.loc[protests.event_date.between("2020-06-01", "2021-12-09")].copy()
    farmer = protests.assoc_actor_1.str.lower().str.contains(r"\bfarm\w*", na=False)
    farmer |= protests.notes.str.lower().str.contains(r"\bfarm\w*", na=False)
    protests = protests.loc[farmer].copy()
    protests["year_month"] = protests.event_date.dt.to_period("M")
    monthly = (
        protests[["year_month", "admin1"]]
        .drop_duplicates()
        .year_month.value_counts()
        .sort_index()
    )
    monthly.index = monthly.index.to_timestamp()
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar(monthly.index, monthly.values, color="steelblue", edgecolor="black", width=20)
    ax.set_xlabel("Month")
    ax.set_ylabel("Count of Number of Protests")
    ax.grid(alpha=0.3, axis="y")
    span = monthly.index.max() - monthly.index.min()
    ax.set_xlim(monthly.index.min() - span * 0.05, monthly.index.max() + span * 0.05)
    fig.tight_layout()
    fig.savefig(figures / "protests_monthly_bars.png", dpi=300)
    plt.close(fig)

    points = gpd.GeoDataFrame(
        protests,
        geometry=gpd.points_from_xy(protests.longitude, protests.latitude),
        crs="EPSG:4326",
    )
    ac_id = 285
    events = gpd.sjoin(
        points,
        constituencies[["ac_uq_id", "geometry"]],
        predicate="within",
    )
    events = events.loc[events.ac_uq_id.eq(ac_id)].drop_duplicates(["latitude", "longitude"])
    buffers = events.to_crs(7755).copy()
    buffers.geometry = buffers.geometry.buffer(5000)
    buffers = buffers.to_crs(4326)
    # Protest dots and three-entry legend as described in the fig:protest_construction note.
    fig, ax = plt.subplots(figsize=(8, 8))
    buffers.plot(ax=ax, color="blue", linewidth=0.7, alpha=0.2)
    ax.scatter(events.longitude, events.latitude, color="black", marker="o", s=40, zorder=5)
    constituencies.loc[constituencies.ac_uq_id.eq(ac_id)].boundary.plot(
        ax=ax, color="black", linewidth=1.0
    )
    ax.legend(
        handles=[
            plt.Line2D([], [], color="black", marker="o", linestyle="None",
                       markersize=8, label="Protest Location"),
            mpatches.Patch(color="blue", alpha=0.2, label="Protest Buffer Area"),
            mpatches.Patch(edgecolor="black", facecolor="none",
                           label="Assembly Constituency Border"),
        ],
        loc="lower right",
        fontsize=12,
        frameon=False,
    )
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(figures / "ac_protest_plot.png", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print("Generated 5km_plot.png, protests_monthly_bars.png, and ac_protest_plot.png")


if __name__ == "__main__":
    main()
