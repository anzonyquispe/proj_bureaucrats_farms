# Stacked down/up replication package

This directory is the analysis-side consumer of the datasets built by
`code/_replication_package/data_generation`. Its cluster launcher submits each
result-generating Stata dofile as an independent scheduler job, then submits the
single table builder and the plot jobs with explicit dependencies.

## Cluster paths and one-command launch

The defaults already match the project cluster:

```text
data/output root: /groups/sgulzar/sa_fires/proj_bureaucrats_farms
code root:        /users/aquisper/proj_bureaucrats_farms/code/_stacked_downup_replication
tables output:    /users/aquisper/proj_bureaucrats_farms/tables
figures output:   /users/aquisper/proj_bureaucrats_farms/figures
```

From the login node:

```bash
cd /users/aquisper/proj_bureaucrats_farms/code/_stacked_downup_replication
bash sbatch/submit_all.sh
```

`submit_all.sh` auto-detects Slurm (`sbatch`) or SGE (`qsub`). It does not use a
Stata array: every dofile/variant receives its own job ID and log. The table,
event-plot, interaction-plot, neighbour-plot, and final-audit jobs wait for the
estimates they consume. The final audit uses `afterany`, so it still inventories
missing outputs if an upstream job fails. Jobs that re-read a canonical
`*_downup_ac_pop_esample*` sample (`_app_6`–`_app_9`, `_app_11`, and the three
descriptive tables) wait for the population DiD job that exports it.

Jobs that read `stacked_data_protest5km.csv` request 10 CPUs. This includes its
descriptive table, DiD, event-study, and interaction-estimate jobs. Every other
job requests one CPU, including all jobs based on `politicians_characteristics`,
`combined_dt`, or `combined_dt_pop`, plus table and plot generation. The Stata
processor setting and common BLAS/OpenMP thread limits follow the scheduler
allocation; R and Python post-processing remain single-threaded. On SGE, only
the protest-stack jobs request the `smp` parallel environment.

The old `sbatch/_master_replication.sbatch` name is retained only as a
compatibility dispatcher to `submit_all.sh`.

## Inputs used by active results

| Dataset | Main use |
|---|---|
| `0_master_dataset.csv` | Main descriptives and legacy variables attached to stacks |
| `combined_dt.csv` | Area-weighted down/up DiD and event study |
| `combined_dt_pop.csv` | Population-weighted down/up analyses |
| `politicians_characteristics.csv` | Politician-characteristic DiD/event study |
| `stacked_data_protest5km.csv` | Protest DiD/event study |
| `stacked_downup_13kmpl.csv` | 13 km placebo |
| `stacked_downup_neigh.csv` | Neighbour-border figure |

The last file is produced by the unique-pair neighbour stack builder and must
already be present in `data_output/intermediate`. Rural classification, rice
moderators, population totals, and map shapefiles are also read from the shared
project input/intermediate trees.

All active analysis dofiles merge the single `is_rural` variable from
`ghs_grid_classification_2000.dta` and retain observations with `is_rural == 1`.
The former `grids_with_more_1_ac.dta` exclusion is commented out. Fire-count
regressions rebuild `countk = count * 1000` and use `countk`, not raw `count`.

## Parameters and resubmitting one dofile

The launcher accepts environment overrides:

```bash
SAMPLE=_sample EVENT_FE_LIST=1 \
  bash sbatch/submit_all.sh
```

`SGE_QUEUE=long` overrides the `largemem` queue embedded in the job scripts
(for accounts without `largemem` access). `ONLY="job1 job2"` resubmits just
the named jobs (names as in `submit_all.sh`); skipped jobs keep their earlier
outputs and release their dependents. Unknown names abort before submission:

```bash
SGE_QUEUE=long ONLY="protest_did_pop descriptives_protest" \
  REPLICATION_CODE=$PWD bash sbatch/submit_all.sh
```

The exact root overrides are `REPLICATION_ROOT`, `REPLICATION_CODE`, and
`REPOSITORY_ROOT`. The first is the shared data root; the last is the Git
checkout that receives all generated tables and figures.
`STATA_BIN`, `RSCRIPT_BIN`, and `PYTHON_BIN` can select non-default executables.
SGE submissions use `-V`, so these executable overrides reach the jobs.

To submit one Stata dofile manually on Slurm:

```bash
sbatch sbatch/run_dofile.sbatch \
  _main_1_did.do \
  /groups/sgulzar/sa_fires/proj_bureaucrats_farms \
  /users/aquisper/proj_bureaucrats_farms/code/_stacked_downup_replication \
  shell none is_rural 1/4 _stacked downup_ac combined_dt main_did_downup_area_ac
```

Use the same arguments after `qsub -V sbatch/run_dofile.sbatch` on SGE. The
argument bridge sets the five standard globals (`location`, `sample`,
`is_rural_var`, `fe_list`, and `ster_suffix`) before running exactly one dofile.

Stata parameters are passed through environment variables, not appended to the
Stata command. This prevents automatic log filenames containing the code path
and every parameter. Each Stata job now saves its full log as
`logs/<job_name>_<job_id>.stata.log` and mirrors that log to the scheduler's
`.out`, `.o<jobid>`, or SGE parallel-environment `.po<jobid>` stream after
Stata exits. The temporary `logs/stata_work` copy is removed after the
permanent log has been preserved.

To copy all previously generated outputs into the repository and submit the
failed `.ster` producers plus the revised main event studies as independent,
parallel SGE jobs, run the launcher from the code directory:

```bash
bash sbatch/submit_recovery_jobs.sh
```

Do not submit this launcher itself with `qsub`. It calls `qsub` on nine
separate, fixed-stage files named `recover_01_...sbatch` through
`recover_09_...sbatch`. These cluster jobs only generate `.ster` estimates.

After copying or synchronizing all `.ster` files into the repository-level
`tables` folder, run the CSV and LaTeX post-processing locally in Stata:

```stata
do "C:/Users/eunic/OneDrive/Documents/GitHub/proj_bureaucrats_farms/code/_stacked_downup_replication/_run_local_ster_postprocessing.do"
```

Then generate the event-study figures locally from PowerShell:

```powershell
& "C:\Users\eunic\OneDrive\Documents\GitHub\proj_bureaucrats_farms\code\_stacked_downup_replication\run_local_event_plots.ps1"
```

The plotting runner generates every figure supported by the CSV files present
locally. The production protest event study expects one pooled-control CSV;
alternative control definitions remain confined to `exploratory_analysis/`.

## Table and event-plot structure

`_generate_all_tables.do` is the only `.ster`-to-LaTeX table entry point. Its
active table reads are not wrapped in `capture`, so a missing/corrupt `.ster`
or model name fails the job instead of silently retaining an old table.

`plotting_event_studies.R` is the only event-study/HonestDiD plotting entry
point. The production protest section renders the RA-selected FE3 from the
single pooled sample. Politician control-sample robustness naming is unchanged.

## Software expected on compute nodes

Stata needs the project commands already used by the original package,
including `reghdfejl`, `estout`/`esttab`, and their dependencies. R needs
`data.table`, `ggplot2`, and `HonestDiD`, plus `haven` and `panelView` for the
politician panel view (`generate_panelview_self_profession.R`).

Every `reghdfejl` call passes `tolerance(1e-6)` explicitly. That was the
command's default before version 1.1.6, which produced the paper's estimates;
newer versions default to `1e-8`, which slightly moves the point estimates of the
specifications with province x cohort trends (e.g. 104.440 vs 105.087).
`sbatch/check_tolerance.sh` enforces the rule: `submit_all.sh` refuses to submit,
and `run_dofile.sbatch` refuses to start Stata, while any call lacks it. To check
by hand, run `bash sbatch/check_tolerance.sh . ../_replication_rural`.

The Python map/description jobs use the existing geospatial conda environment
at `/groups/sgulzar/india_forest_land/downup_geo`. The launcher calls its Python
executable directly and adds its `bin`, PROJ, and GDAL locations to the job
environment. Override `PYTHON_ENV` or `PYTHON_BIN` only if that environment is
moved. Its packages should cover `python/requirements.txt`; they can be checked
with:

```bash
/groups/sgulzar/india_forest_land/downup_geo/bin/python -c \
  "import geopandas, mapclassify, matplotlib, numpy, pandas, PIL, pyarrow, scipy; print('OK')"
```

## Maps and design figures

These jobs run only in the full run (no `SAMPLE=_sample`, no subsample). Each
script reads `REPLICATION_ROOT/data_output/intermediate`, and reads
`data/input` from the parent of `REPLICATION_ROOT` (`--shared-root` overrides
it). On the cluster, use the group root
`REPLICATION_ROOT=/groups/sgulzar/sa_fires/proj_bureaucrats_farms`: it holds
every intermediate below, and `/groups/sgulzar/sa_fires/data/input` holds the
ACLED, admin, AC-boundary, and MapSPAM inputs.

| Paper output | Job (`ONLY=`) | Script | Inputs beyond the master panel |
|---|---|---|---|
| Fig. 2 panels A (grid map), B (treatment examples), C (March/October 2013); Fig. B.5 | `design_maps` | `python/generate_design_maps.py` | `1-grid-generation.shp`, `_0_2_3_ACs_right_shapefile.shp`, `0_master_merge_data_gen.csv`, `ac_boundaries/Constituencies_Boundaries_Post_2008.shp`; panel B also `_0_2_2_final_ac_rural_clean_from_finalver15_only_polygon.shp`, `small_grid_population_2010.parquet`, `fire.png` |
| Fig. 2 note (linked GIF) | `treatment_gif` | `python/generate_treatment_variation_gif.py` | `1-grid-generation.shp`, `0_master_merge_data_gen.csv` |
| Fig. B.2 | `rice_map` | `python/generate_rice_map.py` | MapSPAM 2010 `spam2010V2r0_global_P_TA` (CSV or DBF release) |
| Fig. B.3 | `switch_map_table`, then `switch_map` | `_app_switch_map_table.do`, `python/generate_switch_map.py` | `ghs_grid_classification_2000.dta`; the do-file writes `switch_map_grid.csv` |
| Fig. B.1 | `descriptive_figures` | `python/generate_descriptive_figures.py` | -- |
| Fig. B.4 | `event_hist` | `python/generate_event_time_histogram.py` | `combined_dt_pop.csv` (the regressions' panel); writes its counts to `rtime_abs_nobs_rebuilt*.csv` in the intermediate folder; `--from-counts` redraws from them without reading the panel |
| Fig. 4a, C.1 | `protest_figures` | `python/generate_protest_figures.py` | ACLED India CSV, `IND_adm1.shp`, `8_grids_ac_pr_5km.csv` |
| Fig. C.2a | `protest2_map` | `python/generate_protest_figures.py --protest2` | `8_grids_ac_pr2_5km.csv` |

The three panel-B examples split AC 912 along a line through a fire grid and
sum the 2010 population of each grid by the share of its area on each side.
Figure B.3 and the GIF cover September 2012 to August 2022.

To rerun only the figures:

```bash
SGE_QUEUE=long ONLY="design_maps treatment_gif rice_map event_hist switch_map_table switch_map protest_figures protest2_map" \
  REPLICATION_ROOT=/groups/sgulzar/sa_fires/proj_bureaucrats_farms \
  REPLICATION_CODE=$PWD bash sbatch/submit_all.sh
```

`design_maps` draws every map it can and exits nonzero at the end, listing the
maps that failed and why.

## Paper outputs without a generator

`docs/external_outputs.md` lists the photos, screenshots, and other files that
the paper and talks use but no script here produces. The Gemini-classified
protest table (Table C.1) comes from an LLM batch run and is not reproduced.
