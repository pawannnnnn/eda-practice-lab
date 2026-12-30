# Fusion Compiler physical design command reference

This reference is for the simulator's **supported Fusion Compiler interface**. It covers the frequently used block implementation command families and the switches currently modeled here. It is not an exhaustive replacement for the command reference shipped with a particular Fusion Compiler release. Syntax and switch availability can vary by release and licensed feature. Commercial-tool behavior is never claimed.

Use `switch fusion_compiler`, then `help fusion_compiler` to list commands. Use `help <command>` or `<command> -help` for an individual entry.

## Setup and design import

| Command | Supported syntax / switches | Simulator behavior |
|---|---|---|
| `read_verilog` | `read_verilog <rtl_file>` | Reads module names into the design database. |
| `read_sdc` | `read_sdc <sdc_file>` | Reads supported `create_clock` and `set_clock_uncertainty` declarations. |
| `compile_fusion` | `compile_fusion [-check_only] [-from stage] [-to stage]` | `-check_only` runs a precheck summary; a normal compile requires an initialized floorplan and models placement optimization. |
| `set_host_options` | `set_host_options -max_cores N` | Persists the simulated host setting. |
| `set_app_options` | `set_app_options -name option_name -value value` | Persists an option. Only options documented as modeled by this lab affect behavior. |
| `get_app_options`, `report_app_options` | `[pattern]` | Lists persisted simulated app options. |
| `set_qor_strategy` | `set_qor_strategy -stage pnr -metric {area congestion leakage_power timing total_power} [-output file] [-report_only] [-diff_only]` | Persists the requested simulated QoR strategy. |

## Floorplan and placement

| Command | Supported syntax / switches | Simulator behavior |
|---|---|---|
| `initialize_floorplan` | `-core_utilization 0..1`, `-shape R\|L\|T\|U`, `-orientation N\|S\|E\|W\|FN\|FS\|FE\|FW`, `-side_ratio {...}`, `-side_length {...}`, `-core_offset value\|{...}`, `-flip_first_row true\|false`, `-coincident_boundary true\|false`, `-control_type core\|die`, `-boundary {...}` | Updates floorplan shape, core estimate, utilization, and congestion estimate. Reinitializing resets placement and route status. |
| `create_placement` | `-floorplan`, `-incremental`, `-congestion`, `-timing_driven`, `-buffering_aware_timing_driven`, `-congestion_effort low\|medium\|high`, `-effort low\|medium\|high`, `-from macro_legalization\|combined_placement\|channel_sizing`, `-host_options distributed` | Creates deterministic modeled instance coordinates and updates congestion. |
| `place_opt` | `[-from initial_place\|initial_drc\|initial_opto\|final_place\|final_opto] [-to stage]` | Marks placement legal and updates estimated wirelength, net delay, and congestion. |
| `check_legality` | No switches modeled | Reports whether the database has legal placement status. |
| `get_cells`, `get_nets`, `get_pins`, `get_ports`, `get_clocks` | `[-hierarchical] [-filter expression] [pattern]` where available | Read-only simplified object queries. |
| `get_object_name` | `get_object_name [get_cells -hierarchical *]` (same form for supported `get_nets`, `get_pins`, `get_ports`, and `get_clocks` collections) | Runs a supported nested collection query and prints the resulting object names. |

## CTS and routing

| Command | Supported syntax / switches | Simulator behavior |
|---|---|---|
| `clock_opt` | `[-from build_clock\|route_clock\|final_opto\|global_route_opt] [-to stage]` | Builds the modeled clock tree and updates latency, skew, area, power, and timing. |
| `route_auto` | No switches modeled | Marks the modeled design routed and updates wirelength and congestion estimates. |
| `route_global` | No switches modeled | Updates route state and estimates. |
| `route_track` | No switches modeled | Marks track assignment in the route state. |
| `route_detail` | No switches modeled | Marks detailed routing in the route state. |
| `route_eco` | No switches modeled | Marks an incremental route operation. |
| `route_opt` | No switches modeled | Applies a deterministic post-route optimization estimate with area/power/timing side effects. |
| `check_routes` | No switches modeled | Reports route state and modeled DRC count. |
| `create_track` | `-layer layer -space distance [-coord {x y}] [-dir X\|Y] [-relative_to core\|boundary] [-end_grid_relative_to core\|boundary]` | Persists a simulated track definition. |
| `report_tracks` | No switches modeled | Reports stored simulated track definitions. |

## Power planning and physical verification

| Command | Supported syntax / switches | Simulator behavior |
|---|---|---|
| `create_net` | `create_net -power name` or `create_net -ground name` | Creates a modeled PG net. |
| `connect_pg_net` | `connect_pg_net -automatic` or `connect_pg_net -net name` | Updates PG connection state. |
| `check_pg_drc` | `[-nets list] [-ignore_clock_nets true\|false] [-coordinates bbox] [-bottom_layer layer] [-top_layer layer]` | Reports the simplified PG DRC state. |
| `signoff_check_drc` | No switches modeled | Reports modeled signoff DRC count. |
| `signoff_fix_drc` | No switches modeled | Explicitly requested simulated repair reduces the modeled DRC count by one; recheck afterward. |
| `signoff_create_metal_fill` | No switches modeled | Records simulated metal fill completion. |
| `signoff_fix_isolated_via` | No switches modeled | Records simulated isolated-via repair. |

## Reports and ECOs

| Command | Supported syntax / switches | Simulator behavior |
|---|---|---|
| `report_timing` | `[-delay_type max\|min] [-max_paths N]` | Reports deterministic setup or hold paths from the database. |
| `report_clocks` | `[clock_names] [-skew] [-group] [-modes mode_names] [-exclusivity]` | Reports clock periods, waveforms, source and attributes. `-skew` adds modeled latency, skew, and uncertainty; `-group` reports modeled grouping; `-exclusivity` reports modeled exclusivity points. Mode-specific timing is not yet modeled. |
| `report_qor` | No switches modeled | Reports timing and physical summary metrics. |
| `report_area` | No switches modeled | Reports modeled cell area. |
| `report_power` | No switches modeled | Reports modeled dynamic, leakage, and IR estimate. |
| `report_congestion` | No switches modeled | Reports congestion and wirelength estimates. |
| `report_utilization` | No switches modeled | Reports the simulated core utilization. |
| `report_clock_qor` | No switches modeled | Reports clock tree status, insertion delay, and skew. |
| `report_logic_levels` | No switches modeled | Reports a simplified logic depth summary. |
| `report_clock_gating` | No switches modeled | Reports a simplified clock-gating summary. |
| `size_cell` | `size_cell <instance> <cell_type>` | Resizes a modeled cell and updates area, power, and timing. |
| `insert_buffer` | `insert_buffer <net> <cell_type>` | Inserts a modeled buffer and updates fanout, wirelength, transition, area, power, and timing. |

Commands with “No switches modeled” still execute in the simulator, but extra switches are rejected. For command syntax details in a real installation, consult that release's `help <command>` or `<command> -help` output.

## Document basis

The command families and selected options above were cross-checked against Fusion Compiler User Guide P-2019.03-SP4, Fusion Compiler Design Planning User Guide T-2022.03, and Fusion Compiler Timing Analysis User Guide S-2021.06. These are references for syntax patterns, not proof that every listed switch is available in every release: [Fusion Compiler User Guide](https://iccircle.com/static/upload/img20240411102946.pdf), [Fusion Compiler Design Planning User Guide](https://studylib.net/doc/27891017/dessignplanning-fc), [Fusion Compiler Timing Analysis User Guide](https://www.scribd.com/document/734273636/Fusion-Cm-Timing). The simulator switch set remains explicitly approximate.
