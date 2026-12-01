* _app_switch_map_table.do
* Grid-level treatment switches for Figure B.3 (treatment_switches_map.png).
* Rural grids of the master panel, Sep 2012 - Aug 2022, every month. Writes
* data_output/intermediate/switch_map_grid${sample}.csv, one row per grid:
* n_months, min/max of downup_ac_pop, sum_switch_to_treat and group
* (never / always / switcher). python/generate_switch_map.py draws the map.

if "$root" == "" {
    clear all
    set more off
    * Standalone default: data root (shell = cluster, dbox = Dropbox).
    global location "shell"
    global sample ""
    global shell "/groups/sgulzar/sa_fires/proj_bureaucrats_farms"
    global dbox  "/Users/anzony.quisperojas/Library/CloudStorage/Dropbox/sa_fires/proj_bureaucrats_farms"
    if "$location" == "dbox" global root "$dbox"
    else global root "$shell"
}
local int "${root}/data_output/intermediate"

* 1. Full grid-month panel
import delimited using "`int'/0_master_dataset${sample}.csv", clear varnames(1)
keep unique_small_grid_id year month monthyear downup_ac_pop

* 2. Rural grids, Sep 2012 - Aug 2022
merge m:1 unique_small_grid_id using "`int'/ghs_grid_classification_2000.dta", ///
    keep(master match) keepusing(is_rural) nogenerate
keep if is_rural == 1
drop is_rural
keep if year < 2022 | (year == 2022 & month <= 8)

isid unique_small_grid_id monthyear
assert !missing(downup_ac_pop)

* 3. A switch is a month treated after an untreated month
tsset unique_small_grid_id monthyear
gen switch_to_treat = (downup_ac_pop == 1 & L.downup_ac_pop == 0)

* 4. One row per grid
collapse (count) n_months = downup_ac_pop ///
         (min) min_downup = downup_ac_pop ///
         (max) max_downup = downup_ac_pop ///
         (sum) sum_switch_to_treat = switch_to_treat, by(unique_small_grid_id)
gen group = "switcher"
replace group = "never"  if min_downup == 0 & max_downup == 0
replace group = "always" if min_downup == 1 & max_downup == 1
tab group

export delimited using "`int'/switch_map_grid${sample}.csv", replace
