#!/usr/bin/env bash
# Submit cluster estimation and data-dependent figure jobs. Ster-to-CSV export,
# LaTeX tables, and event-study R plots are intentionally run locally.

set -euo pipefail

REPLICATION_ROOT="${REPLICATION_ROOT:-/groups/sgulzar/sa_fires/proj_bureaucrats_farms}"
REPLICATION_CODE="${REPLICATION_CODE:-/users/aquisper/proj_bureaucrats_farms/code/_stacked_downup_replication}"
LOCATION="${LOCATION:-shell}"
SAMPLE="${SAMPLE:-none}"
ANALYSIS_SUBSAMPLE="${ANALYSIS_SUBSAMPLE:-all}"
OUTPUT_TAG="${OUTPUT_TAG:-}"
JOB_PREFIX="${JOB_PREFIX:-}"
RURAL_VAR="is_rural"
EVENT_FE_LIST="${EVENT_FE_LIST:-1}"
PROTEST_CPUS=3
# ONLY: space-separated job names to (re)submit; every other job is skipped and
# its dependents are released immediately (its earlier outputs are reused).
ONLY="${ONLY:-}"
# SGE_QUEUE: overrides the queue embedded in the job scripts (#$ -q largemem),
# e.g. SGE_QUEUE=long for users without largemem access.
SGE_QUEUE="${SGE_QUEUE:-}"
# PROTEST_STACK: protest definition for the protest jobs. stacked_data_protest2_5km
# runs them on the Gemini-based protest2 data and tags every output _protest2
# (see _protest_definition.do); sbatch/submit_protest2.sh sets it.
PROTEST_STACK="${PROTEST_STACK:-stacked_data_protest5km}"

case "${SAMPLE}" in
  none|""|_sample) ;;
  *) echo "ERROR: SAMPLE must be none, empty, or _sample." >&2; exit 64 ;;
esac
case "${ANALYSIS_SUBSAMPLE}" in
  all|rice_high) ;;
  *) echo "ERROR: ANALYSIS_SUBSAMPLE must be all or rice_high." >&2; exit 64 ;;
esac
if [[ "${ANALYSIS_SUBSAMPLE}" == "rice_high" && -z "${OUTPUT_TAG}" ]]; then
  OUTPUT_TAG="_rice_high"
fi
# Reject unknown ONLY names before anything is submitted, so a typo cannot
# silently skip the job it was meant to rerun.
SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/$(basename "${BASH_SOURCE[0]}")"
for wanted in ${ONLY}; do
  if ! grep -Eq "submit_(stata|job) ${wanted} " "${SELF}"; then
    echo "ERROR: ONLY lists unknown job name '${wanted}'." >&2
    exit 64
  fi
done

# Every reghdfejl call must fix the paper's tolerance(1e-6); refuse to submit
# anything otherwise (see check_tolerance.sh).
bash "${REPLICATION_CODE}/sbatch/check_tolerance.sh" "${REPLICATION_CODE}"

mkdir -p "${REPLICATION_CODE}/logs"
cd "${REPLICATION_CODE}"

if command -v sbatch >/dev/null 2>&1; then
  scheduler="slurm"
elif command -v qsub >/dev/null 2>&1; then
  scheduler="sge"
else
  echo "Neither sbatch nor qsub is available on this cluster." >&2
  exit 69
fi

join_ids() {
  local separator="$1"
  shift
  local result=""
  local item
  for item in "$@"; do
    [[ -z "${item}" ]] && continue
    if [[ -z "${result}" ]]; then result="${item}"; else result+="${separator}${item}"; fi
  done
  printf '%s' "${result}"
}

submit_job() {
  local name="$1"
  local script="$2"
  local dependency="$3"
  local cpus="$4"
  shift 4
  local id
  if [[ -n "${ONLY}" && " ${ONLY} " != *" ${name} "* ]]; then
    echo "Skipped ${name} (not in ONLY)" >&2
    return 0
  fi
  if [[ "${scheduler}" == "slurm" ]]; then
    local -a options=(--parsable --job-name="${JOB_PREFIX}${name}" \
      --cpus-per-task="${cpus}" --output=/dev/null --error=/dev/null)
    [[ -n "${dependency}" ]] && options+=(--dependency="afterok:${dependency}")
    id=$(sbatch "${options[@]}" "${script}" "$@")
    id="${id%%;*}"
  else
    local -a options=(-terse -V -N "${JOB_PREFIX}${name}" -j y -o /dev/null)
    if [[ -n "${SGE_QUEUE}" ]]; then options+=(-q "${SGE_QUEUE}"); fi
    if (( cpus > 1 )); then options+=(-pe smp "${cpus}"); fi
    [[ -n "${dependency}" ]] && options+=(-hold_jid "${dependency}")
    id=$(qsub "${options[@]}" "${script}" "$@")
  fi
  echo "Submitted ${name} (${cpus} CPU(s)): ${id}" >&2
  printf '%s' "${id}"
}

submit_stata() {
  local name="$1" dofile="$2" fe_list="$3" suffix="$4"
  local downup="${5:-none}" stacked="${6:-none}" output="${7:-none}"
  local dependency="${8:-}"
  local cpus=1
  if [[ -n "${OUTPUT_TAG}" ]]; then
    [[ "${suffix}" == "none" ]] && suffix=""
    suffix="${suffix}${OUTPUT_TAG}"
  fi
  [[ -z "${suffix}" ]] && suffix="none"
  if [[ "${stacked}" == stacked_data_protest* ]]; then
    cpus="${PROTEST_CPUS}"
  fi
  submit_job "${name}" "sbatch/run_dofile.sbatch" "${dependency}" "${cpus}" \
    "${dofile}" "${REPLICATION_ROOT}" "${REPLICATION_CODE}" "${LOCATION}" \
    "${SAMPLE}" "${RURAL_VAR}" "${fe_list}" "${suffix}" \
    "${downup}" "${stacked}" "${output}" all "${ANALYSIS_SUBSAMPLE}"
}

declare -a table_ids event_ids interaction_ids neighbour_ids

echo "Submission mode: sample=${SAMPLE}; subsample=${ANALYSIS_SUBSAMPLE}; output_tag=${OUTPUT_TAG:-<none>}"
echo "Queue override: ${SGE_QUEUE:-<none>}; only: ${ONLY:-<all jobs>}"
echo "Permanent logs: ${REPLICATION_CODE}/logs/<job-name>_<job-id>.stata.log"

# These three jobs export the canonical *_downup_ac_pop_esample* files to
# data_output/intermediate. Every job that re-reads one of those samples waits
# for its producer; otherwise it reads a missing, stale, or half-written file.
main_pop_id=$(submit_stata main_did_pop _main_1_did.do 1/4 _stacked downup_ac_pop combined_dt_pop main_did_downup_pop_ac)
protest_pop_id=$(submit_stata protest_did_pop _main_4_protest_5km_fe12_did_downup.do 0/3 _acpop downup_ac_pop "${PROTEST_STACK}")
politician_pop_id=$(submit_stata politician_did_pop _main_5_polischar_fe12_did_downup_inter.do 0/3 _acpop downup_ac_pop)
table_ids+=("${main_pop_id}" "${protest_pop_id}" "${politician_pop_id}")

# Main and appendix table estimates. Each call is a distinct scheduler job.
table_ids+=("$(submit_stata main_did_area _main_1_did.do 1/4 _stacked downup_ac combined_dt main_did_downup_area_ac)")
table_ids+=("$(submit_stata bureau_polisc _main_3_bureau_polisc_did.do 1/4 none)")
table_ids+=("$(submit_stata treatment_defs _app_6_main_did_treat_definition.do 1/7 none none none none "${main_pop_id}")")
table_ids+=("$(submit_stata alternative_dv _app_7_main_did_downup_area_ac_dv.do 1/3 none none none none "${main_pop_id}")")
table_ids+=("$(submit_stata did_by_year _app_8_main_did_by_year.do 1/10 none none none none "${main_pop_id}")")
table_ids+=("$(submit_stata did_by_state _app_9_main_did_by_state.do 1/4 none none none none "${main_pop_id}")")
table_ids+=("$(submit_stata placebo_13km _app_11_placebo_pop_13km.do 1 none none none none "${main_pop_id}")")
# FE0-FE3 x {plain, interacted} = the eight evreg models each table reads.
table_ids+=("$(submit_stata protest_did_area _main_4_protest_5km_fe12_did_downup.do 0/3 none downup_ac "${PROTEST_STACK}")")
table_ids+=("$(submit_stata politician_did_area _main_5_polischar_fe12_did_downup_inter.do 0/3 none downup_ac)")

# Descriptive tables are also separate Stata jobs, each on its sample's producer.
table_ids+=("$(submit_stata descriptives_main app_main_descriptive.do 1 none none none none "${main_pop_id}")")
table_ids+=("$(submit_stata descriptives_protest app_5km_descriptive.do 1 none none "${PROTEST_STACK}" none "${protest_pop_id}")")
table_ids+=("$(submit_stata descriptives_politician app_polischar_descriptive.do 1 none none none none "${politician_pop_id}")")

# Event-study estimates. Politician uses the unchanged by-province composition.
# Protest uses the RA's pooled control sample and selected FE3 only.
event_ids+=("$(submit_stata event_5pre_area _main_2_stacked_event_study_5pre_area.do "${EVENT_FE_LIST}" none)")
event_ids+=("$(submit_stata event_5pre_pop _main_2_stacked_event_study_5pre.do "${EVENT_FE_LIST}" none)")
# Figure 3 under AC x month-year and district x month-year clustering.
event_ids+=("$(submit_stata event_5pre_pop_cluster _app_22_event_study_cluster.do "${EVENT_FE_LIST}" none)")
# Figure 3 by ruling coalition of the AC's MLA; needs coalition_ac.dta in intermediate.
event_ids+=("$(submit_stata event_5pre_pop_coalition _app_25_event_study_coalition.do "${EVENT_FE_LIST}" none)")
event_ids+=("$(submit_stata politician_event_pop _app_16_polischar_fe12_evst_all.do "${EVENT_FE_LIST}" _acpop downup_ac_pop)")
# T-2 differenced politician event study (fig:agri_modi), full FE sweep.
event_ids+=("$(submit_stata politician_event_t2norm _app_16_polischar_t2norm_evst.do 1/4 _acpop downup_ac_pop)")
event_ids+=("$(submit_stata protest_event _app_17_5km_fe12_evst_all.do 3 none none "${PROTEST_STACK}")")

# Interaction estimates used by the two active interaction figures.
interaction_ids+=("$(submit_stata protest_inter_area _app_18_protest_5km_fe12_did_downup_plot.do 3 none downup_ac "${PROTEST_STACK}")")
interaction_ids+=("$(submit_stata protest_inter_pop _app_18_protest_5km_fe12_did_downup_plot.do 3 _acpop downup_ac_pop "${PROTEST_STACK}")")
interaction_ids+=("$(submit_stata politician_inter_area _app_19_polischar_fe12_did_downup_inter_plot.do 1 none downup_ac)")
interaction_ids+=("$(submit_stata politician_inter_pop _app_19_polischar_fe12_did_downup_inter_plot.do 1 _acpop downup_ac_pop)")

# Neighbour estimate is one job; its graph is a dependent second dofile job.
neighbour_ids+=("$(submit_stata neighbour_estimate _main_6_neighbour.do 1 none)")

interaction_dep=$(join_ids : "${interaction_ids[@]}")
neighbour_dep=$(join_ids : "${neighbour_ids[@]}")
if [[ "${scheduler}" == "sge" ]]; then
  interaction_dep=$(join_ids , "${interaction_ids[@]}")
  neighbour_dep=$(join_ids , "${neighbour_ids[@]}")
fi

post_suffix="${OUTPUT_TAG:-none}"

# LaTeX tables, event-study CSV export, and event-study R figures are local
# post-processing steps. They consume the synchronized repository-level .ster
# files through _run_local_ster_postprocessing.do and plotting_event_studies.R.
interaction_plot_job=$(submit_job interaction_plots sbatch/run_dofile.sbatch "${interaction_dep}" 1 \
  _generate_interaction_plots.do "${REPLICATION_ROOT}" "${REPLICATION_CODE}" "${LOCATION}" \
  "${SAMPLE}" "${RURAL_VAR}" 1 "${post_suffix}" none none none all "${ANALYSIS_SUBSAMPLE}")
neighbour_plot_job=$(submit_job neighbour_plot sbatch/run_dofile.sbatch "${neighbour_dep}" 1 \
  _main_6_neighbour_plot.do "${REPLICATION_ROOT}" "${REPLICATION_CODE}" "${LOCATION}" \
  "${SAMPLE}" "${RURAL_VAR}" 1 "${post_suffix}" none none none all "${ANALYSIS_SUBSAMPLE}")

# Mode-invariant source figures are generated once for the complete, unfiltered
# run. Sample or rice-high tests must never overwrite those production figures.
if [[ "${SAMPLE}" != "_sample" && "${ANALYSIS_SUBSAMPLE}" == "all" ]]; then
  design_job=$(submit_job design_maps sbatch/run_python.sbatch "" 1 \
    generate_design_maps.py "${REPLICATION_ROOT}" "${REPLICATION_CODE}" "${SAMPLE}" "${RURAL_VAR}")
  desc_fig_job=$(submit_job descriptive_figures sbatch/run_python.sbatch "" 1 \
    generate_descriptive_figures.py "${REPLICATION_ROOT}" "${REPLICATION_CODE}" "${SAMPLE}" "${RURAL_VAR}")
  protest_fig_job=$(submit_job protest_figures sbatch/run_python.sbatch "" 1 \
    generate_protest_figures.py "${REPLICATION_ROOT}" "${REPLICATION_CODE}" "${SAMPLE}" "${RURAL_VAR}")
  # Figure C.2a: the same map on the Gemini-based protest2 grids.
  protest2_map_job=$(submit_job protest2_map sbatch/run_python.sbatch "" 1 \
    generate_protest_figures_protest2 "${REPLICATION_ROOT}" "${REPLICATION_CODE}" "${SAMPLE}" "${RURAL_VAR}")
  # Figure B.2: MapSPAM rice production; needs mapclassify in the environment.
  rice_map_job=$(submit_job rice_map sbatch/run_python.sbatch "" 1 \
    generate_rice_map.py "${REPLICATION_ROOT}" "${REPLICATION_CODE}" "${SAMPLE}" "${RURAL_VAR}")
  # Figure 2 note: animated treatment map linked from the paper.
  treatment_gif_job=$(submit_job treatment_gif sbatch/run_python.sbatch "" 1 \
    generate_treatment_variation_gif.py "${REPLICATION_ROOT}" "${REPLICATION_CODE}" "${SAMPLE}" "${RURAL_VAR}")
  # Figure B.4: event-time density over combined_dt_pop (also writes treated/zoom variants).
  event_hist_job=$(submit_job event_hist sbatch/run_python.sbatch "" 1 \
    generate_event_time_histogram.py "${REPLICATION_ROOT}" "${REPLICATION_CODE}" "${SAMPLE}" "${RURAL_VAR}")
  # Figure B.3: grid-level switch counts (Stata), then the map.
  switch_table_job=$(submit_stata switch_map_table _app_switch_map_table.do 1 none)
  switch_map_job=$(submit_job switch_map sbatch/run_python.sbatch "${switch_table_job}" 1 \
    generate_switch_map.py "${REPLICATION_ROOT}" "${REPLICATION_CODE}" "${SAMPLE}" "${RURAL_VAR}")
  # AC-level politician panel view (10% state-stratified sample); needs the R
  # packages haven and panelView.
  panelview_job=$(submit_job panelview sbatch/generate_panelview_self_profession.sbatch "" 1 \
    "${REPLICATION_ROOT}" "${REPLICATION_CODE}")
else
  echo "Skipping mode-invariant source figures outside the full/all run."
fi

echo "Scheduler: ${scheduler}"
echo "Cluster estimation jobs submitted."
echo "Run local .ster post-processing after synchronizing the tables folder."
echo "Logs: ${REPLICATION_CODE}/logs"
