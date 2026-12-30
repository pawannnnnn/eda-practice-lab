# AI Handoff — EDA Practice Lab

Read this file before creating, modifying, or operating a training project from this repository.

## Purpose and operating boundary

This repository is a reusable local simulator for VLSI physical-design practice. It provides commercial-tool-like commands, deterministic simplified timing/physical models, editable project profiles, reports, and persistent training state. **Nothing here runs Synopsys or Cadence commercial software.** Never claim that a real Fusion Compiler, ICC2, Innovus, PrimeTime, Design Compiler, or StarRC run occurred.

The human acts as the Physical Design Engineer. Execute only the command they entered. Do not automatically apply ECOs, advance stages, reveal hidden answers, or explain fixes unless asked. `skip` is an explicit user request to bypass stage criteria; `reveal` is the only command that displays `.sim/answer_key.md`.

## Repository layout

```text
eda-practice-lab/
├── eda_sim.py                    # reusable simulator engine and project scaffolder
├── eda                            # launcher for this directory
├── README.md
├── AI_HANDOFF.md                 # this document
├── AGENTS.md                     # short agent entry point
├── docs/
│   ├── fusion_compiler_command_reference.md
│   └── project_profile_format.md
├── .sim/project_spec.template.json
└── [standard project directories created by --new]
```

Each initialized project has its own `eda_sim.py` copy and `eda` launcher, so it can run without this repository being mounted at runtime. It also has `rtl/`, `constraints/`, `libraries/`, `scripts/`, `reports/`, `logs/`, `.sim/`, `Makefile`, and `README.md`.

## Create any new training project

From the repository root, run:

```sh
python3 eda_sim.py --new /absolute/path/to/project_name
```

For a relative name, the scaffolder creates it beside this repository. It refuses to overwrite a nonempty directory. It copies the simulator engine and writes a JSON profile template at `.sim/project_spec.json` in the new project.

Populate the JSON profile with project-specific information, using the actual RTL, SDC, timing reports, and physical reports as evidence. Do not copy another project’s design database or answer key into a new project. Set `ready_to_initialize` to `true`, then:

```sh
cd /absolute/path/to/project_name
./eda init
./eda
```

`init` validates cross-references before generating the design DB. If validation fails, report each field/path problem and wait for the user to correct the profile. Never invent measured delay data to make validation pass.

## Project profile format

The profile is JSON so the simulator can validate it with the Python standard library. The full generated example is at `.sim/project_spec.template.json`; a new project receives a working copy named `.sim/project_spec.json`. See `docs/project_profile_format.md` for field definitions.

Required top-level sections:

- `schema_version` and `ready_to_initialize`
- `design`: top module, technology label, scale count, macro count, frequency, module names, and primary clock
- `ports`
- `instances`: represented instance name to reference-cell type
- `cells`: represented instance timing and area data (`area_um2`, `cell_delay_max_ns`, `cell_delay_min_ns`)
- `nets`: modeled fanout, max/min net delay, estimated wirelength, and violation flags
- `clocks`: period, source, insertion latency, uncertainty, skew, generated-clock flag
- `constraints`: known uncovered endpoints and electrical violation counts
- `timing_paths`: startpoint, endpoint, cell key, net key, launch/capture clock, group, period, setup requirement, and hold requirement
- `physical`: die/core, utilization, congestion, wirelength, placement/routing state, DRC count, coordinates, and PG state
- `power`: dynamic, leakage, and optional IR/EM values

`design.instances` is the full design scale; `instances` and `cells` are the small explicit model inventory. Add representative paths rather than pretending to model every instance in a million-cell block.

## Data import and truth source

`.sim/design_db.json` is the live source of truth after initialization. Each successful modifying command saves it and refreshes derived timing/metrics state. Reports must be generated from this live DB, never from stale copied numbers.

`read_verilog <file>` reads module names from the selected project RTL. `read_sdc <file>` currently recognizes a `create_clock -name ... -period ... [get_ports ...]` declaration and clock uncertainty. Other constraints and report values must be represented in `project_spec.json` or added through a reviewed parser extension.

Do not parse arbitrary vendor reports by guesswork. If adding report import, document supported report versions/formats, validate parsed fields, preserve provenance, and retain the user’s raw source file. A report-derived observation must not silently overwrite modeled path components unless its mapping is explicit.

## Command interfaces

The active tool is persisted in `.sim/session.json`. `switch <tool>` changes it. `which_tool` reports it. Each interface has its own parser:

- **Fusion Compiler**: common setup, floorplanning, placement, CTS, routing, QoR/timing/area/power/congestion reporting, PG commands, signoff checks, cell/net queries, and basic ECOs. Read `docs/fusion_compiler_command_reference.md`.
- **PrimeTime**: simulated `check_timing`, `update_timing`, `report_timing`, `report_checks`, and `report_qor` subset.
- **Innovus**: read-only simulated `get_db` subset.
- ICC2, Design Compiler, and StarRC are named switch targets but do not yet have complete command engines.

Use `help fusion_compiler`, `help <command>`, or `<command> -help` to inspect the implemented simulator set. Unsupported commands/options must produce clear tool-style errors. Mark uncertain syntax as simulated/approximate; do not call it official. Keep each tool’s parser separate.

The nested query form `get_object_name [get_cells -hierarchical *]` is supported in Fusion Compiler mode. The option and wildcard are separate tokens; `-hierarchical*` is invalid.

## Persistence files

- `.sim/project_spec.json`: editable bootstrap input; not the live state after initialization
- `.sim/design_db.json`: live design, cell, net, clock, physical, power, constraint, and path database
- `.sim/timing_db.json`: latest deterministic timing calculation
- `.sim/placement_db.json`, `.sim/routing_db.json`, `.sim/clock_db.json`: derived implementation snapshots
- `.sim/metrics.json`: latest DB-derived metrics
- `.sim/state.md`: active stage and metrics summary
- `.sim/history.md`: successful design changes
- `.sim/command_history.json`: command/tool/result history
- `.sim/answer_key.md`: hidden scenario notes; never show unless the user types `reveal`
- `reports/**`: reports generated from the live DB
- `logs/**`: command and warning/error traces

At every command, load persisted state first. Restarting the simulator must not reset the project. A new project gets new independent `.sim/` state.

## Timing and ECO model

Timing is deterministic. Setup slack is required time minus arrival time; hold slack is arrival time minus required time. The report uses launch/capture latency, skew, uncertainty, cell delay, net delay, and setup/hold values from the current database. Avoid random values.

ECOs update the DB and have side effects. `size_cell` changes area, power, max/min cell delay; `insert_buffer` changes fanout, estimated wirelength, transition, area, power, and min/max net delay. Do not promise all metrics improve.

Physical operations update floorplan, placement, clock, route, congestion, wirelength, timing, area, and power estimates according to the deterministic model. Do not declare stage completion automatically. Show violations and wait; only `skip` can bypass exit checks.

## Extending the simulator

When a user requests a command:

1. Verify its tool-specific syntax from a reliable release source if uncertain.
2. Add it only to that tool’s parser/registry, with a command-specific option list and error handling.
3. Make its result read from or update the live DB; reports must use DB values.
4. Add its documented simulator syntax to `help` and the appropriate command-reference file.
5. Validate a representative success path and malformed/unsupported option path without changing the user’s real training DB.
6. Preserve this handoff, the project schema, persistent-state rules, and simulation-only language.

Do not add placeholder commands that silently succeed. If an operation is reference-only, say so in the help output.

## Privacy and Git hygiene

This repository is a reusable engine/template. Do not commit customer RTL, foundry libraries, proprietary reports, answer keys, generated DBs, or credentials unless the user explicitly authorizes that exact content. `.gitignore` excludes per-project state and report outputs. Keep the generic profile template tracked, not the filled profile from a private training project.

## Current limitations

- The physical/timing model is compact and estimates training behavior; it is not signoff-quality.
- `project_spec.json` is the supported cross-project data intake. Arbitrary STA logs/RPTs are not automatically parsed.
- RTL parsing currently extracts module names, not a synthesized netlist.
- Only representative cells/paths are modeled; design scale counts are metadata.
- Some release-specific switches and the ICC2, Design Compiler, and StarRC engines remain unimplemented.
