# Project profile format

Copy the generated `.sim/project_spec.template.json` to `.sim/project_spec.json`, or use the new-project scaffold, then replace example values from the target project. Set `ready_to_initialize` to `true` only after completing the fields. Run `./eda init` to validate the file and build the database.

## Fields

| Field | Meaning | Units / rules |
|---|---|---|
| `schema_version` | Profile format version | Currently `1` |
| `ready_to_initialize` | Explicit confirmation that profile values are complete | Boolean `true` required |
| `design.top` | Top module name | String; do not leave `replace_with_top_module` |
| `design.technology` | Technology label | Informational string; simulated data only |
| `design.instances`, `design.macros` | Full design scale | Counts; modeled inventory can be much smaller |
| `design.frequency_mhz` | Nominal design frequency | MHz |
| `design.primary_clock` | Name of the main clock object | Must exist under `clocks` |
| `design.modules` | RTL hierarchy module names | String array |
| `ports` | Top-level ports for lightweight database queries | String array |
| `instances` | Modeled instance name to reference-cell type | Each key must also exist in `cells` with matching `type` |
| `cells` | Per-instance timing and area values | Area in µm²; delays in ns |
| `nets` | Modeled net fanout/delay/wire data | Delays in ns, wirelength in µm |
| `clocks` | Clock definitions and latency/skew/uncertainty | Time in ns; each timing path must reference existing clocks |
| `constraints` | Known uncovered endpoints and electrical violation counts | Counts are integers; endpoint list is explicit |
| `timing_paths` | Representative timing graph edges/path records | Must reference an existing `cells` key, `nets` key, and launch/capture clock |
| `physical` | Floorplan and implementation starting values | Geometry in µm, utilization/congestion in percent |
| `power` | Starting power estimates | mW; IR drop in mV |

## Timing path record

Each `timing_paths` object needs:

```json
{
  "id": "P_SETUP_1",
  "startpoint": "U_LAUNCH/Q",
  "endpoint": "U_CAPTURE/D",
  "cell": "U_COMB",
  "net": "n_data",
  "launch_clock": "core_clk",
  "capture_clock": "core_clk",
  "path_group": "CORE_CLK",
  "period_ns": 2.0,
  "setup_ns": 0.08,
  "hold_ns": 0.05
}
```

`cell` and `net` reference keys in the profile's `cells` and `nets` dictionaries. The timing engine uses the associated max/min cell and net delays plus the launch/capture clock properties to calculate setup and hold slack. Use path components from a timing report when available; do not reverse-engineer or invent them from WNS alone.

## Source data

Use reports and logs to populate the profile, and preserve the source report in the project if allowed. This version does not parse arbitrary report formats. `read_verilog` and `read_sdc` remain available for the supported module/clock import subset after initialization.
