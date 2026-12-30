# EDA Practice Lab

A reusable, persistent VLSI physical-design simulator for training projects. It models selected Fusion Compiler, PrimeTime, and Innovus workflows using a project-local JSON design database. No commercial EDA executable is invoked; all library data, timing, physical behavior, and reports are simulated.

## Create a project

From this repository, create a project scaffold at a new path:

```sh
python3 eda_sim.py --new /path/to/my_block
cd /path/to/my_block
```

The new project contains `eda_sim.py`, an `eda` launcher, the standard RTL/SDC/library/scripts/reports/logs directories, and `.sim/project_spec.json`.

Edit `.sim/project_spec.json` from the project’s inventory, SDC, and STA evidence. The input profile schema is described in [docs/project_profile_format.md](docs/project_profile_format.md). Set `ready_to_initialize` to `true`, then run:

```sh
./eda init
./eda
```

The simulator validates that each timing path points to a modeled cell, net, and launch/capture clock before it creates the persistent design database. Enter one EDA command per prompt. The prompt remains open until `exit`.

## Reuse an existing project

Use `./eda` from the project directory. To point this engine at another initialized project, run:

```sh
python3 eda_sim.py --project /path/to/project status
```

The project database under `.sim/design_db.json` is the source of truth. Timing and physical reports are generated from the current database, and ECOs persist across invocations. See [AI_HANDOFF.md](AI_HANDOFF.md) for the project structure, state model, supported interfaces, extension workflow, and training rules.

## Current scope

The Fusion Compiler simulator includes common import, floorplan, placement, CTS, routing, report, PG, signoff-check, query, and ECO commands. PrimeTime and Innovus have separate, smaller command subsets. Use `help fusion_compiler`, `help <command>`, and `<command> -help` for the command and switch set implemented by this simulator. Commercial releases have more commands and release-specific options than this model.

`read_verilog` currently imports module names. `read_sdc` imports supported `create_clock` and clock-uncertainty values. Arbitrary third-party log/RPT formats are not parsed automatically: copy their measured design and timing values into the JSON profile. Keep customer RTL, reports, libraries, and project state out of source control unless authorized.
