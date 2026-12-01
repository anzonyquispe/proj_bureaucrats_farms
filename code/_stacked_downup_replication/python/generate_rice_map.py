#!/usr/bin/env python3
"""Figure B.2 (rices_grids_150dpi_q75.pdf): 2010 MapSPAM rice production in quintiles.

Port of _app_maps_acs.ipynb cells 13-17, as rewritten in cell 4 of
33_generate_rice_radius_protest_figures.ipynb. Rice points inside the sample ACs are
drawn over the grids of the master panel in December 2020. The paper's file is the map
rasterized at 150 dpi and stored as a JPEG (quality 75) inside a PDF, to keep it small.
"""

from __future__ import annotations

import argparse
import io
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--figures-dir", type=Path,
                        help="Override the figure directory; defaults to OUTPUT_ROOT/figures.")
    parser.add_argument("--shared-root", type=Path,
                        help="sa_fires root containing data/input (defaults to root parent)")
    parser.add_argument("--rice-csv", type=Path,
                        help="Override the MapSPAM 2010 production table (P_TA .csv or .DBF)")
    return parser.parse_args()


def read_rice(path: Path) -> pd.DataFrame:
    """MapSPAM all-technology production: x, y and rice_a, from the CSV or the DBF release."""
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path, encoding="windows-1252", usecols=["x", "y", "rice_a"])
    table = gpd.read_file(path)
    table.columns = [c.lower() for c in table.columns]
    return pd.DataFrame(table[["x", "y", "rice_a"]])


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
    # The notebook read the CSV release; the cluster holds the DBF release of the same table.
    spam = shared / "data" / "input" / "crop-production-2010-mapspam"
    candidates = [options.rice_csv] if options.rice_csv else [
        spam / "spam2010v2r0_global_prod.csv" / "spam2010V2r0_global_P_TA.csv",
        spam / "spam2010v2r0_global_prod.dbf" / "spam2010V2r0_global_P_TA.DBF",
    ]
    rice_path = next((path for path in candidates if path.exists()), candidates[0])

    acs = gpd.read_file(require(intermediate / "_0_2_3_ACs_right_shapefile.shp"))
    acs["geometry"] = acs.geometry.make_valid()
    grid = gpd.read_file(require(intermediate / "1-grid-generation.shp"))
    grid = grid.rename(columns={"unq_s__": "unique_small_grid_id"})
    grid = grid[["unique_small_grid_id", "geometry"]].drop_duplicates("unique_small_grid_id")
    if grid.crs != acs.crs:
        grid = grid.to_crs(acs.crs)

    rice = read_rice(require(rice_path)).dropna(subset=["x", "y", "rice_a"])
    rice_points = gpd.GeoDataFrame(rice, geometry=gpd.points_from_xy(rice["x"], rice["y"]), crs="EPSG:4326")
    rice_points = gpd.sjoin(rice_points, acs[["ac_uq_id", "geometry"]], how="inner", predicate="within")

    sample_ids = pd.read_parquet(
        require(intermediate / "0_master_dataset.parquet"), columns=["unique_small_grid_id"],
        filters=[("year", "==", 2020), ("month", "==", 12)],
    ).drop_duplicates()
    sample_grid = gpd.GeoDataFrame(sample_ids.merge(grid, on="unique_small_grid_id", how="inner"),
                                   geometry="geometry", crs=grid.crs)

    fig, ax = plt.subplots(figsize=(30, 30))
    sample_grid.boundary.plot(ax=ax, color="#b5bac3", edgecolor=None, zorder=1)
    base = plt.get_cmap("YlOrRd")
    cmap = LinearSegmentedColormap.from_list("YlOrRd_trim", base(np.linspace(0.25, 1.0, 256)))
    rice_points.plot(
        ax=ax, column="rice_a", scheme="quantiles", k=5, cmap=cmap, legend=True,
        legend_kwds={"title": "Quintiles", "loc": "upper right", "fontsize": 50,
                     "title_fontsize": 60, "frameon": False, "markerscale": 3,
                     "labelspacing": 1.2, "handletextpad": 1.0},
        edgecolor=None, zorder=10,
    )
    # Legend labels "1.23, 4.56" -> "1, 5"
    for text in ax.get_legend().get_texts():
        text.set_text(", ".join(str(int(round(float(x)))) for x in text.get_text().split(",")))
    ax.axis("off")

    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    out = figures / "rices_grids_150dpi_q75.pdf"
    Image.open(buffer).convert("RGB").save(out, "PDF", resolution=150, quality=75)
    print(f"Generated {out}")


if __name__ == "__main__":
    main()
