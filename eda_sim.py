#!/usr/bin/env python3
"""Persistent, deterministic miniature EDA training simulator (Iteration 1)."""
from __future__ import annotations
import json, re, shlex, sys, shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIM = ROOT / '.sim'

def set_project_root(path):
    global ROOT, SIM
    ROOT=Path(path).expanduser().resolve()
    SIM=ROOT/'.sim'

def load(name, default):
    p = SIM / name
    return json.loads(p.read_text()) if p.exists() else default

def save(name, value):
    (SIM / name).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')

def ns(v): return f"{v:.3f} ns"

def timing(db):
    paths = []
    for p in db['timing_paths']:
        c = db['cells'][p['cell']]
        n = db['nets'][p['net']]
        launch = db['clocks'][p['launch_clock']]['latency_ns']
        capture_clock = db['clocks'][p['capture_clock']]
        capture = capture_clock['latency_ns'] + capture_clock.get('skew_ns', 0.0)
        uncertainty = db['clocks'][p['capture_clock']]['uncertainty_ns']
        skew = capture - launch
        cell_max = c['cell_delay_max_ns']; net_max = n['net_delay_max_ns']
        arrival = launch + cell_max + net_max
        required = p['period_ns'] + capture - uncertainty - p['setup_ns']
        setup = required - arrival
        min_arrival = launch + c['cell_delay_min_ns'] + n['net_delay_min_ns']
        min_required = capture + p['hold_ns'] + uncertainty
        hold = min_arrival - min_required
        paths.append({**p, 'cell_delay_ns':cell_max, 'net_delay_ns':net_max,
                      'launch_latency_ns':launch, 'capture_latency_ns':capture,
                      'uncertainty_ns':uncertainty, 'clock_skew_ns':skew,
                      'arrival_ns':arrival, 'required_ns':required, 'setup_slack_ns':setup,
                      'min_arrival_ns':min_arrival, 'min_required_ns':min_required,
                      'hold_slack_ns':hold})
    return paths

def metrics(db):
    ps = timing(db)
    primary_clock=db.get('design',{}).get('primary_clock') or next(iter(db.get('clocks',{})), 'core_clk')
    clock=db.get('clocks',{}).get(primary_clock, next(iter(db.get('clocks',{}).values()),{}))
    setup = [p['setup_slack_ns'] for p in ps if not p.get('false_path')]
    hold = [p['hold_slack_ns'] for p in ps if not p.get('false_path')]
    return {'wns_ns': min(setup, default=0), 'tns_ns': sum(x for x in setup if x < 0),
            'hold_wns_ns': min(hold, default=0), 'area_um2': round(sum(c['area_um2'] for c in db['cells'].values()),2),
            'utilization_pct': db['physical']['utilization_pct'], 'congestion_pct':db['physical']['congestion_pct'],
            'wirelength_um':db['physical']['wirelength_um'], 'clock_skew_ns':clock.get('skew_ns',0.0),
            'insertion_delay_ns':clock.get('latency_ns',0.0), 'drc_count':db['physical']['drc_count'],
            'setup_violations':sum(x < 0 for x in setup), 'hold_violations':sum(x < 0 for x in hold),
            'unconstrained_endpoints':db['constraints']['unconstrained_endpoints'],
            'max_transition_violations':db['constraints']['max_transition_violations']}

def report_timing(db, delay_type='max', count=10):
    ps = timing(db)
    key = 'setup_slack_ns' if delay_type == 'max' else 'hold_slack_ns'
    ps.sort(key=lambda p:p[key])
    chosen = ps[:count]
    lines = ['****************************************', 'Report : timing', f'Type   : {delay_type}', f'Paths  : {len(chosen)}', '****************************************', '']
    for p in chosen:
        slack = p[key]
        lines += [f"Startpoint: {p['startpoint']}", f"Endpoint  : {p['endpoint']}",
                  f"Path Group: {p['path_group']}", f"Launch Clock Latency : {ns(p['launch_latency_ns'])}",
                  f"Capture Clock Latency: {ns(p['capture_latency_ns'])}", f"Clock Skew           : {ns(p['clock_skew_ns'])}",
                  f"Cell Delay           : {ns(p['cell_delay_ns'] if delay_type == 'max' else db['cells'][p['cell']]['cell_delay_min_ns'])}",
                  f"Net Delay            : {ns(p['net_delay_ns'] if delay_type == 'max' else db['nets'][p['net']]['net_delay_min_ns'])}",
                  f"Data Arrival Time    : {ns(p['arrival_ns'] if delay_type == 'max' else p['min_arrival_ns'])}",
                  f"Data Required Time   : {ns(p['required_ns'] if delay_type == 'max' else p['min_required_ns'])}",
                  f"Slack                : {ns(slack)}", 'VIOLATED' if slack < 0 else 'MET', '']
    return '\n'.join(lines)

def save_report(rel, content):
    p = ROOT / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content.rstrip()+'\n')

def init_files():
    # The engine does not seed a design. Project data comes from project_spec.json.
    SIM.mkdir(parents=True,exist_ok=True)

def project_spec_template(project_name):
    return {
      '_instructions':'Edit this structured profile from your design data and timing reports, then set ready_to_initialize to true and run ./eda init.',
      'schema_version':1,'ready_to_initialize':False,
      'design':{'top':'replace_with_top_module','technology':'simulated technology','instances':100000,'macros':0,'frequency_mhz':500,'primary_clock':'core_clk','modules':['replace_with_top_module']},
      'ports':['clk'],
      'instances':{'U_LAUNCH':'DFF_X1','U_COMB':'AOI21_X1','U_CAPTURE':'DFF_X1'},
      'cells':{'U_LAUNCH':{'type':'DFF_X1','area_um2':1.0,'cell_delay_max_ns':0.10,'cell_delay_min_ns':0.03},'U_COMB':{'type':'AOI21_X1','area_um2':0.8,'cell_delay_max_ns':0.30,'cell_delay_min_ns':0.06},'U_CAPTURE':{'type':'DFF_X1','area_um2':1.0,'cell_delay_max_ns':0.10,'cell_delay_min_ns':0.03}},
      'nets':{'n_data':{'fanout':4,'net_delay_max_ns':0.10,'net_delay_min_ns':0.02,'wirelength_um':100.0,'max_transition_violation':False}},
      'clocks':{'core_clk':{'period_ns':2.0,'latency_ns':0.05,'uncertainty_ns':0.05,'skew_ns':0.0,'generated':False,'source':'clk'}},
      'constraints':{'unconstrained_endpoints':[],'max_transition_violations':0,'max_capacitance_violations':0,'max_fanout_violations':0,'exceptions':[]},
      'timing_paths':[{'id':'P_SETUP_1','startpoint':'U_LAUNCH/Q','endpoint':'U_CAPTURE/D','cell':'U_COMB','net':'n_data','launch_clock':'core_clk','capture_clock':'core_clk','path_group':'CORE_CLK','period_ns':2.0,'setup_ns':0.08,'hold_ns':0.05}],
      'physical':{'die_um':[1000,1000],'core_um':[900,900],'utilization_pct':65.0,'congestion_pct':40.0,'wirelength_um':100.0,'placement_status':'unplaced','routing_status':'unrouted','drc_count':0,'coordinates':{},'power_grid':'not_created'},
      'power':{'dynamic_mw':1.0,'leakage_mw':0.1,'ir_drop_mv':0.0,'em_violations':None},
      'history':[]
    }

def validate_project_spec(spec):
    problems=[]
    if spec.get('schema_version')!=1: problems.append('schema_version must be 1')
    if spec.get('ready_to_initialize') is not True: problems.append('set ready_to_initialize to true after replacing the template data')
    design=spec.get('design',{})
    if not design.get('top') or str(design.get('top')).startswith('replace_'): problems.append('design.top must be the real top module name')
    for key in ('instances','cells','nets','clocks','constraints','timing_paths','physical','power'):
        if key not in spec: problems.append(f'missing required field: {key}')
    clocks=spec.get('clocks',{}); primary=design.get('primary_clock') or next(iter(clocks),None)
    if not clocks: problems.append('at least one clock is required')
    elif primary not in clocks: problems.append(f'design.primary_clock {primary!r} is not listed in clocks')
    for path in spec.get('timing_paths',[]):
        if path.get('cell') not in spec.get('cells',{}): problems.append(f"timing path {path.get('id')} refers to missing cell record {path.get('cell')}")
        if path.get('net') not in spec.get('nets',{}): problems.append(f"timing path {path.get('id')} refers to missing net record {path.get('net')}")
        for clkkey in ('launch_clock','capture_clock'):
            if path.get(clkkey) not in clocks: problems.append(f"timing path {path.get('id')} refers to missing clock {path.get(clkkey)}")
        for key in ('period_ns','setup_ns','hold_ns'):
            if key not in path: problems.append(f"timing path {path.get('id')} missing {key}")
    for name,typ in spec.get('instances',{}).items():
        if name not in spec.get('cells',{}): problems.append(f'instance {name} has no matching cell timing/area record')
        elif spec['cells'][name].get('type')!=typ: problems.append(f'instance {name} type does not match its cell record')
    return problems

def initialize_from_project_spec():
    spec_path=SIM/'project_spec.json'
    if not spec_path.exists(): return False, ['.sim/project_spec.json is missing']
    try: spec=json.loads(spec_path.read_text())
    except Exception as exc: return False, [f'project_spec.json is invalid JSON: {exc}']
    problems=validate_project_spec(spec)
    if problems: return False, problems
    db={k:v for k,v in spec.items() if not k.startswith('_') and k not in ('schema_version','ready_to_initialize')}
    db.setdefault('design',{})['primary_clock']=db['design'].get('primary_clock') or next(iter(db['clocks']))
    db.setdefault('history',[])
    SIM.mkdir(parents=True,exist_ok=True)
    save('design_db.json',db); save('timing_db.json',{'method':'deterministic graph-based simplified STA','units':'ns','last_calculated':timing(db)})
    save('placement_db.json',db['physical']); save('routing_db.json',{'status':db['physical'].get('routing_status','unrouted'),'wirelength_um':db['physical'].get('wirelength_um',0),'drc_count':db['physical'].get('drc_count',0)})
    save('clock_db.json',db['clocks']); save('metrics.json',metrics(db)); save('command_history.json',[])
    save('session.json',{'active_tool':'fusion_compiler','active_stage':1,'completed_stages':[],'last_command':None})
    (SIM/'state.md').write_text('# Persistent simulator state\n\nActive stage: 1 — Design import and constraint audit\nActive tool: fusion_compiler\nCompleted stages: none\n')
    (SIM/'history.md').write_text('# Change history\n\n- Design database initialized from project_spec.json.\n')
    (SIM/'answer_key.md').write_text('# Hidden scenario notes\n\nThis project profile was supplied by the user. The simulator does not add hidden violations automatically. Use reveal only if an answer key is later authored for this project.\n')
    return True, []

def create_project(path):
    dest=Path(path).expanduser()
    if not dest.is_absolute(): dest=ROOT.parent/dest
    dest=dest.resolve()
    if dest.exists() and any(dest.iterdir()): return False, f"Error: target directory already exists and is not empty: {dest}"
    dest.mkdir(parents=True,exist_ok=True)
    for sub in ('rtl/submodules','constraints','libraries/technology_data','scripts','reports/timing','reports/area','reports/congestion','reports/power','reports/drc','reports/summary','logs','.sim'):
        (dest/sub).mkdir(parents=True,exist_ok=True)
    shutil.copy2(Path(__file__).resolve(),dest/'eda_sim.py')
    launcher=dest/'eda'; launcher.write_text('#!/usr/bin/env sh\nexec python3 "$(dirname "$0")/eda_sim.py" "$@"\n'); launcher.chmod(0o755)
    save_path=dest/'.sim/project_spec.json'; save_path.write_text(json.dumps(project_spec_template(dest.name),indent=2)+'\n')
    (dest/'README.md').write_text(f"# {dest.name} — EDA Practice Project\n\nThis directory was created by the project-independent EDA simulator. Edit `.sim/project_spec.json` using your design inventory and report data, set `ready_to_initialize` to `true`, then run `./eda init`. The profile requires representative cell and net delay data for each timing path.\n\nAll outputs are deterministic simulation estimates.\n")
    (dest/'rtl/README.md').write_text('Place the project RTL here. Record the top module and design inventory in .sim/project_spec.json.\n')
    (dest/'constraints/README.md').write_text('Place the project SDC files here; import supported clock definitions with read_sdc.\n')
    (dest/'libraries/technology_data/README.md').write_text('Place only user-authorized simulated library or technology inputs here.\n')
    (dest/'scripts/import.tcl').write_text('read_verilog rtl/design.v\nread_sdc constraints/design.sdc\ncheck_design\ncheck_timing\n')
    return True, f"Created project scaffold: {dest}\nInput profile: {save_path}\nEdit the profile, set ready_to_initialize=true, then run: ./eda init"

def log_line(text, kind='tool'):
    (ROOT/'logs').mkdir(exist_ok=True)
    with (ROOT/'logs'/(kind+'.log')).open('a') as f: f.write(f"[{datetime.now(timezone.utc).isoformat()}] {text}\n")

FC_SWITCHES = {
    'initialize_floorplan': {'-core_utilization':'value','-shape':'value','-orientation':'value','-side_ratio':'value','-side_length':'value','-core_offset':'value','-flip_first_row':'value','-coincident_boundary':'value','-control_type':'value','-boundary':'value'},
    'create_placement': {'-floorplan':'flag','-host_options':'value','-effort':'value','-incremental':'flag','-congestion':'flag','-congestion_effort':'value','-timing_driven':'flag','-buffering_aware_timing_driven':'flag','-from':'value'},
    'compile_fusion': {'-check_only':'flag','-from':'value','-to':'value'},
    'clock_opt': {'-from':'value','-to':'value'},
    'report_timing': {'-delay_type':'value','-max_paths':'value'},
    'report_clocks': {'-skew':'flag','-group':'flag','-modes':'value','-exclusivity':'flag'},
    'set_host_options': {'-max_cores':'value'},
    'set_qor_strategy': {'-stage':'value','-metric':'value','-output':'value','-report_only':'flag','-diff_only':'flag'},
    'create_track': {'-layer':'value','-space':'value','-coord':'value','-dir':'value','-relative_to':'value','-end_grid_relative_to':'value'},
    'create_net': {'-power':'value','-ground':'value'},
    'connect_pg_net': {'-net':'value','-automatic':'flag'},
    'check_pg_drc': {'-nets':'value','-ignore_clock_nets':'value','-coordinates':'value','-bottom_layer':'value','-top_layer':'value'},
    'set_app_options': {'-name':'value','-value':'value'},
    'get_cells': {'-hierarchical':'flag','-filter':'value'},
    'get_nets': {'-hierarchical':'flag','-filter':'value'},
    'get_pins': {'-hierarchical':'flag','-filter':'value'},
    'get_ports': {'-filter':'value'},
    'get_clocks': {'-filter':'value'},
    'place_opt': {'-from':'value','-to':'value'},
}
FC_COMMANDS = {
    'check_design','check_timing','report_timing','report_clocks','report_qor','report_area','report_power','report_logic_levels','report_clock_gating','report_congestion','report_clock_qor','report_utilization',
    'read_verilog','read_sdc','compile_fusion','initialize_floorplan','create_placement','place_opt','clock_opt','route_auto','route_global','route_track','route_detail','route_eco','route_opt',
    'check_legality','check_routes','set_host_options','set_qor_strategy','create_track','report_tracks','create_net','connect_pg_net','check_pg_drc','signoff_check_drc','signoff_fix_drc','signoff_create_metal_fill','signoff_fix_isolated_via','size_cell','insert_buffer',
    'set_app_options','get_app_options','report_app_options','get_cells','get_nets','get_pins','get_ports','get_clocks','get_object_name'
}
FC_COMMAND_HELP = {
 'check_design':'check_design — database consistency checks. No switches modeled.',
 'check_timing':'check_timing — constraint coverage and timing setup checks. No switches modeled.',
 'report_timing':'report_timing [-delay_type max|min] [-max_paths N] — deterministic path report.',
 'report_clocks':'report_clocks [clock_names] [-skew] [-group] [-modes mode_names] [-exclusivity] — reports clock definitions and modeled network data.',
 'report_qor':'report_qor — WNS, TNS, hold, area and physical summary. No switches modeled.',
 'report_area':'report_area — cell area summary. No switches modeled.',
 'report_power':'report_power — estimated dynamic and leakage power. No switches modeled.',
 'report_logic_levels':'report_logic_levels — simplified logic depth summary. No switches modeled.',
 'report_clock_gating':'report_clock_gating — simulated clock-gating summary. No switches modeled.',
 'report_congestion':'report_congestion — current congestion estimate. No switches modeled.',
 'report_clock_qor':'report_clock_qor — insertion delay, skew and clock-tree summary. No switches modeled.',
 'report_utilization':'report_utilization — simulated core utilization summary. No switches modeled.',
 'read_verilog':'read_verilog <rtl_file> — imports module names into the design database.',
 'read_sdc':'read_sdc <sdc_file> — imports supported create_clock and uncertainty values.',
 'compile_fusion':'compile_fusion [-check_only] [-from stage] [-to stage] — simulated unified physical synthesis/precheck.',
 'initialize_floorplan':'initialize_floorplan [-core_utilization 0..1] [-shape R|L|T|U] [-orientation N|S|E|W|FN|FS|FE|FW] [-side_ratio {..}] [-side_length {..}] [-core_offset value|{..}] [-flip_first_row true|false] [-coincident_boundary true|false] [-control_type core|die] [-boundary {..}]',
 'create_placement':'create_placement -floorplan [-incremental] [-congestion] [-timing_driven] [-buffering_aware_timing_driven] [-congestion_effort low|medium|high] [-effort low|medium|high] [-from macro_legalization|combined_placement|channel_sizing] [-host_options distributed]',
 'place_opt':'place_opt — simulated placement and optimization. No command switches modeled; use set_app_options for separately modeled settings.',
 'clock_opt':'clock_opt [-from stage] [-to stage] — simulated CTS/clock optimization. Common documented stage values include build_clock, route_clock, final_opto.',
 'route_auto':'route_auto — simulated automatic routing. No switches modeled.',
 'route_global':'route_global — simulated global routing. No switches modeled.',
 'route_track':'route_track — simulated track assignment. No switches modeled.',
 'route_detail':'route_detail — simulated detailed routing. No switches modeled.',
 'route_eco':'route_eco — simulated incremental routing. No switches modeled.',
 'route_opt':'route_opt — simulated post-route optimization. No switches modeled.',
 'check_legality':'check_legality — placement legality check. No switches modeled.',
 'check_routes':'check_routes — connectivity and route check. No switches modeled.',
 'set_host_options':'set_host_options -max_cores N — simulated host option setting.',
 'set_qor_strategy':'set_qor_strategy -stage pnr -metric {area congestion leakage_power timing total_power} [-output file] [-report_only] [-diff_only]',
 'create_track':'create_track -layer layer -space distance [-coord {x y}] [-dir X|Y] [-relative_to core|boundary] [-end_grid_relative_to core|boundary]',
 'report_tracks':'report_tracks — track summary. No switches modeled.',
 'create_net':'create_net -power net_name | create_net -ground net_name',
 'connect_pg_net':'connect_pg_net -automatic | connect_pg_net -net net_name',
 'check_pg_drc':'check_pg_drc [-nets list] [-ignore_clock_nets true|false] [-coordinates bbox] [-bottom_layer layer] [-top_layer layer]',
 'signoff_check_drc':'signoff_check_drc — simulated signoff DRC report. No switches modeled.',
 'signoff_fix_drc':'signoff_fix_drc — simulated signoff DRC repair; applies modeled edits only when explicitly entered.',
 'signoff_create_metal_fill':'signoff_create_metal_fill — simulated metal fill operation. No switches modeled.',
 'signoff_fix_isolated_via':'signoff_fix_isolated_via — simulated isolated-via repair. No switches modeled.',
 'size_cell':'size_cell <instance> <cell_type> — simulated instance resize ECO.',
 'insert_buffer':'insert_buffer <net> <cell_type> — simulated buffer insertion ECO.'
 ,'set_app_options':'set_app_options -name option_name -value value — stores a simulated app option; specific option effects are modeled only when documented.',
 'get_app_options':'get_app_options [pattern] — list simulated app options. No switches modeled.',
 'report_app_options':'report_app_options [pattern] — report simulated app options. No switches modeled.',
 'get_cells':'get_cells [-hierarchical] [-filter expression] [pattern] — read-only simulated cell query.',
 'get_nets':'get_nets [-hierarchical] [-filter expression] [pattern] — read-only simulated net query.',
 'get_pins':'get_pins [-hierarchical] [-filter expression] [pattern] — read-only simulated pin query.',
 'get_ports':'get_ports [-filter expression] [pattern] — read-only simulated port query.',
 'get_clocks':'get_clocks [-filter expression] [pattern] — read-only simulated clock query.',
 'get_object_name':'get_object_name [get_cells -hierarchical *] — returns names from a supported nested object query.'
}

def fusion_help(command=None):
    if command:
        return FC_COMMAND_HELP.get(command, f"No Fusion Compiler simulator reference for '{command}'.")
    return 'Fusion Compiler physical-design simulator commands:\n' + ', '.join(sorted(FC_COMMANDS)) + "\nUse 'help <command>' or '<command> -help' for supported switches."

def command_args(command):
    # Tcl braces group whitespace-delimited values for the supported simulator grammar.
    return [x[1:-1] if x.startswith('{') and x.endswith('}') else x for x in re.findall(r'\{[^}]*\}|"[^"]*"|\S+',command)]

def command_options(command):
    words=command_args(command); opts={}; i=1; cmd=words[0].lower()
    while i<len(words):
        word=words[i]
        if word.startswith('-'):
            if FC_SWITCHES.get(cmd,{}).get(word)=='flag':
                opts[word]=True; i+=1
            elif i+1<len(words) and not words[i+1].startswith('-'):
                opts[word]=words[i+1]; i+=2
            else: opts[word]=None; i+=1
        else: i+=1
    return opts

def parse_fusion(command):
    """Fusion Compiler command validation; intentionally separate from PT and Innovus."""
    nested=re.fullmatch(r'\s*get_object_name\s+\[(get_cells|get_nets|get_pins|get_ports|get_clocks)\s+(.+)\]\s*',command)
    if command.lstrip().startswith('get_object_name'):
        if not nested: return "Error: simulator syntax is get_object_name [get_cells -hierarchical *] (supported collections: cells, nets, pins, ports, clocks)."
        return parse_fusion(nested.group(1)+' '+nested.group(2))
    words=command_args(command); cmd=words[0].lower()
    if cmd=='get_db': return "Error: get_db is enabled only in the Innovus simulator interface here; enter 'switch innovus' first."
    if cmd not in FC_COMMANDS: return f"Error: unknown command '{cmd}' in Fusion Compiler simulator interface."
    allowed=FC_SWITCHES.get(cmd,{})
    switches=[word for word in words[1:] if word.startswith('-')]
    for sw in switches:
        if sw not in allowed: return f"Error: unsupported Fusion Compiler {cmd} option '{sw}'. Use '{cmd} -help' for this simulator's supported options."
    opts=command_options(command)
    for sw,kind in allowed.items():
        if sw in opts and kind=='value' and opts[sw] is None: return f"Error: Fusion Compiler {cmd} option '{sw}' requires a value."
    if cmd=='report_timing':
        if re.search(r'-delay_type\s+(?!max|min|maximum|minimum)\S+',command): return "Error: Fusion Compiler simulator accepts -delay_type max|min."
        if re.search(r'-max_paths\s+\D',command): return "Error: -max_paths requires an integer."
    if cmd=='initialize_floorplan' and '-core_utilization' in opts:
        try:
            if not 0<float(opts['-core_utilization'])<=1: return "Error: simulated -core_utilization must be greater than 0 and no more than 1."
        except (TypeError,ValueError): return "Error: -core_utilization requires a number between 0 and 1."
    if cmd=='initialize_floorplan' and opts.get('-shape','R').upper() not in ('R','L','T','U'): return "Error: -shape accepts R, L, T, or U in this simulator."
    if cmd=='create_placement' and opts.get('-effort','medium') not in ('low','medium','high'): return "Error: -effort accepts low, medium, or high."
    if cmd=='create_placement' and opts.get('-congestion_effort','medium') not in ('low','medium','high'): return "Error: -congestion_effort accepts low, medium, or high."
    place_stages={'initial_place','initial_drc','initial_opto','final_place','final_opto'}
    clock_stages={'build_clock','route_clock','final_opto','global_route_opt'}
    if cmd=='place_opt' and any(opts.get(sw) not in place_stages for sw in ('-from','-to') if sw in opts): return "Error: place_opt -from/-to stage must be initial_place, initial_drc, initial_opto, final_place, or final_opto."
    if cmd=='clock_opt' and any(opts.get(sw) not in clock_stages for sw in ('-from','-to') if sw in opts): return "Error: clock_opt -from/-to stage must be build_clock, route_clock, final_opto, or global_route_opt."
    if cmd=='set_host_options' and ('-max_cores' not in opts or not str(opts['-max_cores']).isdigit()): return "Error: set_host_options requires -max_cores followed by a positive integer."
    if cmd=='set_app_options' and (opts.get('-name') is None or opts.get('-value') is None): return "Error: set_app_options requires -name and -value."
    if cmd=='set_qor_strategy' and (opts.get('-stage') is None or opts.get('-metric') is None): return "Error: set_qor_strategy requires -stage and -metric."
    if cmd=='create_track' and (opts.get('-layer') is None or opts.get('-space') is None): return "Error: create_track requires -layer and -space."
    if cmd=='create_net' and not (opts.get('-power') or opts.get('-ground')): return "Error: create_net requires -power or -ground and a net name."
    if cmd=='connect_pg_net' and not (opts.get('-net') or opts.get('-automatic')): return "Error: connect_pg_net requires -net net_name or -automatic."
    return None

def parse_primetime(command):
    """PrimeTime simulator command grammar; accepts its own supported command set."""
    words=shlex.split(command); cmd=words[0].lower(); allowed={'check_timing','report_qor','report_timing','report_checks','update_timing','read_verilog','read_sdc'}
    if cmd=='get_db': return "Error: get_db is enabled only in the Innovus simulator interface here; enter 'switch innovus' first."
    if cmd not in allowed: return f"Error: unknown command '{cmd}' in PrimeTime simulator interface."
    if cmd in ('report_timing','report_checks'):
        if re.search(r'-(?!delay_type|max_paths)\w+',command): return f"Error: unsupported PrimeTime timing-report option in '{command}'."
        if re.search(r'-delay_type\s+(?!max|min|maximum|minimum)\S+',command): return "Error: PrimeTime simulator accepts -delay_type max|min."
        if re.search(r'-max_paths\s+\D',command): return "Error: -max_paths requires an integer."
    return None

def parse_innovus(command):
    """Small read-only Cadence Innovus Common UI query subset."""
    words=shlex.split(command); cmd=words[0].lower()
    if cmd!='get_db': return f"Error: unknown command '{cmd}' in Innovus simulator interface."
    if len(words)==1: return "Error: get_db requires an object class; enter 'get_db ?' for supported simulator queries."
    if len(words)==2 and words[1]=='?': return None
    if words[1] not in {'insts','nets','ports','clocks','current_design','physical','power'}:
        return f"Error: unsupported get_db object '{words[1]}'. Enter 'get_db ?' for supported simulator queries."
    return None

FC_EXTENDED = FC_COMMANDS - {'check_design','check_timing','report_timing','report_qor','read_verilog','read_sdc','size_cell','insert_buffer'}

def execute_fc_extended(command, db, state):
    args=command_args(command); cmd=args[0].lower(); opts=command_options(command); m=metrics(db)
    def report(rel, body):
        save_report(rel,body); return body+f"\nReport saved: {rel}"
    def log_change(s): db.setdefault('history',[]).append(s)
    if cmd in ('initialize_floorplan','floorplan'):
        util=float(opts.get('-core_utilization',db['physical']['utilization_pct']/100))*100
        if util>1 and opts.get('-core_utilization') is None: util=db['physical']['utilization_pct']
        shape=opts.get('-shape','R').upper(); db['physical']['utilization_pct']=util
        db['physical']['floorplan_status']='initialized'; db['physical']['floorplan_shape']=shape
        db['physical']['core_um']=[round(1000*(68.0/util)**0.5,2)]*2
        db['physical']['congestion_pct']=round(max(35,min(95,db['physical']['congestion_pct']+(util-68)*.35)),2)
        db['physical']['placement_status']='unplaced'; db['physical']['routing_status']='unrouted'
        log_change(f"initialize_floorplan utilization={util:.1f}% shape={shape}")
        return f"Fusion Compiler: floorplan initialized (shape {shape}, core utilization {util:.1f}%).\nFloorplan database updated; placement and routing remain pending."
    if cmd=='create_placement':
        if db['physical'].get('floorplan_status')!='initialized': return 'Error: create_placement requires an initialized floorplan.'
        db['physical']['placement_status']='macro_global' if opts.get('-floorplan') else 'global'
        if opts.get('-floorplan'): db['physical']['macro_placement_status']='global'
        names=list(db.get('instances',{})); coords={}
        side=db['physical']['core_um'][0]
        for i,name in enumerate(names): coords[name]=[round(side*(.15+.17*(i%4)),2),round(side*(.2+.16*(i//4)),2)]
        db['physical']['coordinates']=coords
        if opts.get('-congestion'): db['physical']['congestion_pct']=round(max(20,db['physical']['congestion_pct']-3.0),2)
        log_change('create_placement '+command)
        return f"Fusion Compiler: create_placement completed ({db['physical']['placement_status']}); {len(coords)} modeled instance coordinates updated."
    if cmd in ('place_opt','compile_fusion'):
        if cmd=='compile_fusion' and opts.get('-check_only'):
            return f"compile_fusion -check_only: precheck complete; {len(db['constraints']['unconstrained_endpoints'])} unconstrained endpoint(s), {db['constraints']['max_transition_violations']} transition violation(s)."
        if db['physical'].get('floorplan_status')!='initialized': return f"Error: {cmd} requires an initialized floorplan."
        db['physical']['placement_status']='legal'
        for net in db['nets'].values():
            old=net['wirelength_um']; net['wirelength_um']*=.97; net['net_delay_max_ns']*=.96; net['net_delay_min_ns']+=.004
        db['physical']['wirelength_um']=round(sum(n['wirelength_um'] for n in db['nets'].values()),2)
        db['physical']['congestion_pct']=round(max(20,db['physical']['congestion_pct']-5.0),2)
        log_change(command)
        return f"Fusion Compiler: {cmd} completed; placement legal, estimated wirelength and net delays updated. Congestion estimate: {db['physical']['congestion_pct']:.1f}%."
    if cmd=='clock_opt':
        if db['physical'].get('placement_status') not in ('legal','global','detailed'): return 'Error: clock_opt requires placed standard cells.'
        primary=db.get('design',{}).get('primary_clock') or next(iter(db['clocks']))
        clk=db['clocks'][primary]; clk['latency_ns']=.110; clk['skew_ns']=.035; db['physical']['clock_tree_status']='built'
        for name in ('CTS_BUF_1','CTS_BUF_2'):
            if name not in db['cells']:
                db['cells'][name]={'type':'BUF_X2','area_um2':.42,'cell_delay_max_ns':.035,'cell_delay_min_ns':.020}; db['instances'][name]='BUF_X2'
        db['power']['dynamic_mw']+=.65; db['power']['leakage_mw']+=.04
        log_change(command)
        return f"Fusion Compiler: clock_opt completed; clock tree built. Insertion delay {clk['latency_ns']:.3f} ns, modeled skew {clk['skew_ns']:.3f} ns."
    if cmd in ('route_auto','route_global','route_track','route_detail','route_eco','route_opt'):
        if db['physical'].get('placement_status')=='unplaced': return f"Error: {cmd} requires a placed design."
        if cmd=='route_auto': db['physical']['routing_status']='routed'; factor=1.08
        elif cmd=='route_global': db['physical']['routing_status']='global'; factor=1.05
        elif cmd=='route_track': db['physical']['routing_status']='track_assigned'; factor=1.02
        elif cmd=='route_detail': db['physical']['routing_status']='detailed'; factor=1.04
        elif cmd=='route_eco': db['physical']['routing_status']='eco_updated'; factor=1.01
        else: db['physical']['routing_status']='optimized'; factor=.94
        for net in db['nets'].values(): net['net_delay_max_ns']*=factor; net['wirelength_um']*=1.025 if factor>1 else .99
        db['physical']['wirelength_um']=round(sum(n['wirelength_um'] for n in db['nets'].values()),2)
        db['physical']['congestion_pct']=round(min(99,max(20,db['physical']['congestion_pct']+(2 if factor>1 else -2))),2)
        if cmd=='route_opt': db['power']['dynamic_mw']+=.18; db['power']['leakage_mw']+=.02
        log_change(command)
        return f"Fusion Compiler: {cmd} completed; routing state is {db['physical']['routing_status']}. Estimated wirelength {db['physical']['wirelength_um']:.1f} um; congestion {db['physical']['congestion_pct']:.1f}%."
    if cmd=='report_clocks':
        if opts.get('-exclusivity'):
            body='Clock exclusivity points\nNo exclusivity points are present in the simulated design database.'
        else:
            names=[]; skip_value=False
            for word in args[1:]:
                if skip_value: skip_value=False; continue
                if word=='-modes': skip_value=True; continue
                if word.startswith('-'): continue
                names.append(word)
            clocks=db.get('clocks',{}); chosen={n:c for n,c in clocks.items() if not names or n in names}
            if names and len(chosen)!=len(names): return 'Error: one or more requested clocks are not present in the design database.'
            lines=['Fusion Compiler Clock Report (simulated)','']
            for name,c in chosen.items():
                period=c.get('period_ns',1.0); attrs=[]
                if c.get('generated'): attrs.append('generated_clock')
                if db['physical'].get('clock_tree_status')=='built': attrs.append('propagated_clock')
                lines += [f"Clock: {name}",f"  Period: {period:.3f} ns",f"  Waveform: {{0.000 {period/2:.3f}}} ns",f"  Source: {c.get('source','clk')}",f"  Attributes: {', '.join(attrs) if attrs else 'ideal_clock'}"]
                if opts.get('-skew'): lines += [f"  Network latency: {c.get('latency_ns',0.0):.3f} ns",f"  Clock skew: {c.get('skew_ns',0.0):.3f} ns",f"  Uncertainty: {c.get('uncertainty_ns',0.0):.3f} ns"]
            if opts.get('-group'): lines.append('Clock groups: none defined in the simulated database.')
            if opts.get('-modes'): lines.append(f"Mode scope requested: {opts['-modes']} (mode-specific clock data is not modeled in Iteration 1).")
            body='\n'.join(lines)
        return report('reports/timing/clocks.rpt',body)
    if cmd in ('report_area','report_qor','report_power','report_congestion','report_utilization','report_clock_qor','report_logic_levels','report_clock_gating'):
        if cmd=='report_area': body=f"Design Area Summary\nCell area: {m['area_um2']:.2f} um^2"
        elif cmd=='report_power': body=f"Power Summary (simulated estimate)\nDynamic: {db['power']['dynamic_mw']:.2f} mW\nLeakage: {db['power']['leakage_mw']:.2f} mW\nIR drop estimate: {db['power'].get('ir_drop_mv',0):.2f} mV"
        elif cmd=='report_congestion': body=f"Congestion Summary\nEstimated congestion: {m['congestion_pct']:.1f}%\nEstimated wirelength: {m['wirelength_um']:.1f} um"
        elif cmd=='report_utilization': body=f"Utilization Summary\nCore utilization: {m['utilization_pct']:.1f}%\nCell area: {m['area_um2']:.2f} um^2"
        elif cmd=='report_clock_qor': body=f"Clock QoR Summary\nClock tree: {db['physical'].get('clock_tree_status','not built')}\nInsertion delay: {m['insertion_delay_ns']:.3f} ns\nSkew: {m['clock_skew_ns']:.3f} ns"
        elif cmd=='report_logic_levels': body='Logic level summary (simulated)\nModeled critical combinational depth: 1 stage'
        elif cmd=='report_clock_gating': body='Clock gating summary (simulated)\nModeled clock-gating cells: 0'
        else: body=f"QoR Summary\nWNS: {m['wns_ns']:.3f} ns\nTNS: {m['tns_ns']:.3f} ns\nHold WNS: {m['hold_wns_ns']:.3f} ns\nArea: {m['area_um2']:.2f} um^2\nCongestion: {m['congestion_pct']:.1f}%\nWirelength: {m['wirelength_um']:.1f} um"
        return report('reports/'+('area/area.rpt' if cmd=='report_area' else 'power/power.rpt' if cmd=='report_power' else 'congestion/congestion.rpt' if cmd=='report_congestion' else 'summary/'+cmd+'.rpt'),body)
    if cmd in ('check_legality','check_routes','signoff_check_drc','check_pg_drc'):
        if cmd=='check_legality': body=f"check_legality: placement status {db['physical'].get('placement_status')}; modeled legality {'PASS' if db['physical'].get('placement_status') in ('legal','detailed') else 'NOT ESTABLISHED'}."
        elif cmd=='check_routes': body=f"check_routes: route status {db['physical'].get('routing_status')}; modeled DRC count {db['physical'].get('drc_count',0)}."
        elif cmd=='check_pg_drc': body=f"check_pg_drc: PG grid {db['physical'].get('power_grid','not_created')}; modeled PG DRC count {db['physical'].get('pg_drc_count',0)}."
        else: body=f"signoff_check_drc: modeled DRC count {db['physical'].get('drc_count',0)}."
        return report('reports/drc/'+cmd+'.rpt',body)
    if cmd=='signoff_fix_drc':
        before=db['physical'].get('drc_count',0); db['physical']['drc_count']=max(0,before-1); log_change(f"signoff_fix_drc reduced modeled DRC count {before}->{db['physical']['drc_count']}")
        return f"signoff_fix_drc (simulated): modeled DRC count {before}->{db['physical']['drc_count']}; review with signoff_check_drc."
    if cmd in ('signoff_create_metal_fill','signoff_fix_isolated_via'):
        db['physical'][cmd]='complete'; log_change(command); return f"{cmd} (simulated): operation recorded in physical database."
    if cmd=='set_host_options':
        db.setdefault('settings',{})['max_cores']=int(opts['-max_cores']); log_change(command); return f"set_host_options: simulated max_cores set to {opts['-max_cores']}."
    if cmd=='set_app_options':
        db.setdefault('settings',{}).setdefault('app_options',{})[opts.get('-name')]=opts.get('-value'); log_change(command); return f"set_app_options: stored simulated option {opts.get('-name')}={opts.get('-value')}."
    if cmd in ('get_app_options','report_app_options'):
        stored=db.get('settings',{}).get('app_options',{}); pattern=args[1] if len(args)>1 else '*'; rows=[f"{k} = {v}" for k,v in stored.items() if pattern=='*' or pattern in k]
        return '\n'.join(rows) if rows else 'No matching simulated application options.'
    if cmd=='set_qor_strategy':
        db.setdefault('settings',{})['qor_strategy']={k:v for k,v in opts.items()}; log_change(command); return f"set_qor_strategy: stored simulated strategy {json.dumps(db['settings']['qor_strategy'],sort_keys=True)}."
    if cmd=='get_object_name':
        nested=re.fullmatch(r'\s*get_object_name\s+\[(get_cells|get_nets|get_pins|get_ports|get_clocks)\s+(.+)\]\s*',command)
        if not nested: return "Error: expected get_object_name [get_cells -hierarchical *]."
        result=execute_fc_extended(nested.group(1)+' '+nested.group(2),db,state)
        return result
    if cmd in ('get_cells','get_nets','get_pins','get_ports','get_clocks'):
        objects={'get_cells':list(db.get('instances',{})),'get_nets':list(db.get('nets',{})),'get_pins':[p for p in db.get('ports',[])],'get_ports':db.get('ports',[]),'get_clocks':list(db.get('clocks',{}))}[cmd]
        pat=next((x for x in args[1:] if not x.startswith('-') and x not in ('true','false')), '*')
        return '\n'.join(x for x in objects if pat=='*' or re.fullmatch(pat.replace('*','.*').replace('?','.'),x)) or '(empty collection)'
    if cmd=='create_track':
        db['physical'].setdefault('tracks',[]).append({k:v for k,v in opts.items()}); log_change(command); return f"create_track: simulated track definition added on {opts.get('-layer','unspecified layer')} with spacing {opts.get('-space','unspecified')}."
    if cmd=='report_tracks': return report('reports/summary/report_tracks.rpt',json.dumps(db['physical'].get('tracks',[]),indent=2) if db['physical'].get('tracks') else 'No simulated routing tracks defined.')
    if cmd in ('create_net','connect_pg_net'):
        if cmd=='create_net':
            kind='power' if '-power' in opts else 'ground'; name=opts.get('-power') or opts.get('-ground'); db['power'].setdefault('pg_nets',{})[name]={'type':kind,'connected':False}; msg=f"Created simulated {kind} net {name}."
        else:
            if opts.get('-automatic'):
                for n in db['power'].setdefault('pg_nets',{}).values(): n['connected']=True
                msg='Automatically connected modeled PG nets.'
            elif opts.get('-net') in db['power'].setdefault('pg_nets',{}): db['power']['pg_nets'][opts['-net']]['connected']=True; msg=f"Connected modeled PG net {opts['-net']}."
            else: return f"Error: PG net '{opts.get('-net')}' has not been created."
        db['physical']['power_grid']='connected' if all(n['connected'] for n in db['power']['pg_nets'].values()) else 'defined'; log_change(command); return msg
    return f"Error: '{cmd}' has a reference entry but no simulator operation is enabled yet."

def run_command(command):
    init_files(); state=load('session.json',{'active_tool':'fusion_compiler','active_stage':1,'completed_stages':[],'last_command':None})
    low=command.lower().strip()
    if not (SIM/'design_db.json').exists():
        if low in ('init','initialize'):
            ok,problems=initialize_from_project_spec()
            print('Project database initialized from .sim/project_spec.json.' if ok else 'Project profile needs attention:\n'+'\n'.join('- '+x for x in problems))
            return
        if low in ('help','help project'):
            print('Project is not initialized. Edit .sim/project_spec.json, set ready_to_initialize to true, then enter init.'); return
        print("Error: this project has no design database yet. Complete .sim/project_spec.json and enter 'init'.")
        return
    db=load('design_db.json',{}); m=metrics(db); tool=state['active_tool']; out=''
    if low in ('exit','quit'): return
    if low=='help':
        out="Fusion Compiler physical-design command families: import, floorplan, placement, CTS, routing, reporting, PG and signoff. Use 'help fusion_compiler' to list supported commands and 'help <command>' for simulator switches.\nPrimeTime: check_timing, update_timing, report_timing, report_checks, report_qor.\nInnovus: get_db query subset. Session: which_tool, switch, status, hint, explain, mentor, interview, skip, reveal."
    elif low in ('help fusion_compiler','help fc','man fusion_compiler'):
        out=fusion_help()
    elif low.startswith(('help ','man ')):
        target=low.split(None,1)[1].strip()
        if target.endswith(' -help'): target=target[:-6].strip()
        out=fusion_help(target) if tool=='fusion_compiler' else f"No command reference is configured for {tool} command '{target}'."
    elif low.endswith(' -help'):
        target=low[:-6].strip().split()[0]
        out=fusion_help(target) if tool=='fusion_compiler' else f"No command reference is configured for {tool} command '{target}'."
    elif low=='which_tool': out=f"Active command interface: {tool} (simulated)."
    elif low.startswith('switch '):
        candidate=low.split(None,1)[1]
        aliases={'fusion_compiler':'fusion_compiler','fc':'fusion_compiler','primetime':'primetime','pt':'primetime','icc2':'icc2','innovus':'innovus','design_compiler':'design_compiler','starrc':'starrc'}
        if candidate not in aliases: out=f"Error: unknown tool '{candidate}'. Supported tools: fusion_compiler, primetime, icc2, innovus, design_compiler, starrc."
        else: state['active_tool']=aliases[candidate]; tool=state['active_tool']; out=f"Active command interface: {tool} (simulated)."
    elif low=='status':
        m=metrics(db); out='\n'.join([f"Active stage: {state['active_stage']} | {['Design import / constraint audit','Floorplan iteration','Placement and congestion','Electrical rule closure','CTS and post-CTS closure','Pre-layout timing correlation','Routing and post-layout closure','Signoff review'][state['active_stage']-1]}",f"Active tool: {tool}",f"WNS: {ns(m['wns_ns'])} | TNS: {ns(m['tns_ns'])} | Hold WNS: {ns(m['hold_wns_ns'])}",f"Area: {m['area_um2']:.2f} um^2 | Utilization: {m['utilization_pct']:.1f}% | Congestion: {m['congestion_pct']:.1f}%",f"Wirelength: {m['wirelength_um']:.1f} um | Clock skew: {ns(m['clock_skew_ns'])} | Insertion delay: {ns(m['insertion_delay_ns'])}",f"Setup violations: {m['setup_violations']} | Hold violations: {m['hold_violations']} | DRC: {m['drc_count']}",f"Unconstrained endpoints: {m['unconstrained_endpoints']} | Max transition violations: {m['max_transition_violations']}",f"Completed stages: {state['completed_stages'] or 'none'}"])
    elif low=='reveal': out=(SIM/'answer_key.md').read_text()
    elif low=='hint': out='Start by separating constraint coverage from data-path delay. Compare the active clock definitions and inspect the worst max and min paths.'
    elif low=='explain': out=state.get('last_explanation','No previous command to explain.')
    elif low=='mentor': out='Mentor mode: establish constraint coverage first, then compare path components (clock latency, cell delay, net delay, uncertainty) before selecting an ECO. Which report would help isolate your current issue?'
    elif low=='interview': out=f"Interview: In this design, how would you distinguish a setup problem caused by cell delay from one dominated by interconnect? Current setup WNS is {ns(m['wns_ns'])}; explain which report fields you would compare."
    elif low=='skip':
        state['completed_stages'].append(state['active_stage']); state['active_stage']=min(8,state['active_stage']+1); out=f"Stage skipped by request. Active stage: {state['active_stage']}."
    elif tool=='fusion_compiler' and command_args(command)[0].lower() in FC_EXTENDED:
        error=parse_fusion(command)
        out=error if error else execute_fc_extended(command,db,state)
    elif low in ('check_design','check_timing','report_qor','report_checks','update_timing') or low.startswith(('report_timing','size_cell ','insert_buffer ','read_verilog ','read_sdc ','floorplan','place_opt','clock_opt','route_opt','get_db')):
        if tool not in ('fusion_compiler','primetime','innovus'):
            out=f"Error: command '{command.split()[0]}' is not supported by the {tool} simulator interface in Iteration 1."
        elif ({'fusion_compiler':parse_fusion,'primetime':parse_primetime,'innovus':parse_innovus}[tool])(command):
            out=({'fusion_compiler':parse_fusion,'primetime':parse_primetime,'innovus':parse_innovus}[tool])(command)
        elif low.startswith('get_db'):
            args=shlex.split(command)
            if args==['get_db','?']:
                out='Innovus Common UI simulator subset:\n  get_db insts|nets|ports|clocks\n  get_db insts|nets|ports|clocks .name\n  get_db insts .ref_name|.location\n  get_db nets .fanout|.wirelength\n  get_db clocks .period\n  get_db current_design .name\n  get_db physical .utilization_pct|.congestion_pct|.wirelength_um\nThe question-mark form is simulator help; these supported queries are approximate.'
            elif len(args)==2:
                cls=args[1]
                objects={'insts':list(db.get('instances',{})),'nets':list(db.get('nets',{})),'ports':db.get('ports',[]),'clocks':list(db.get('clocks',{}))}
                if cls in objects: out='\n'.join(str(x) for x in objects[cls]) or '(empty)'
                elif cls=='current_design': out=db.get('design',{}).get('top','(unset)')
                elif cls in ('physical','power'): out=json.dumps(db.get(cls,{}),indent=2)
                else: out=f"Error: unsupported get_db object '{cls}'."
            else:
                cls,attr=args[1],args[2].lstrip('.') if len(args)>2 else ''
                if cls in ('current_design',) and attr=='name': out=db.get('design',{}).get('top','(unset)')
                elif cls=='insts' and attr=='name': out='\n'.join(db.get('instances',{}))
                elif cls=='insts' and attr=='ref_name': out='\n'.join(f"{i} {t}" for i,t in db.get('instances',{}).items())
                elif cls=='insts' and attr=='location': out='\n'.join(f"{i} {db['physical'].get('coordinates',{}).get(i,'<unplaced>')}" for i in db.get('instances',{}))
                elif cls=='nets' and attr=='name': out='\n'.join(db.get('nets',{}))
                elif cls=='nets' and attr=='fanout': out='\n'.join(f"{n} {v.get('fanout')}" for n,v in db.get('nets',{}).items())
                elif cls=='nets' and attr=='wirelength': out='\n'.join(f"{n} {v.get('wirelength_um')} um" for n,v in db.get('nets',{}).items())
                elif cls=='clocks' and attr=='period': out='\n'.join(f"{n} {v.get('period_ns')} ns" for n,v in db.get('clocks',{}).items())
                elif cls=='physical' and attr in ('utilization_pct','congestion_pct','wirelength_um'): out=str(db.get('physical',{}).get(attr,'(unset)'))
                else: out=f"Error: unsupported simulated get_db query: {' '.join(args)}"
        elif low.startswith('report_timing') or low.startswith('report_checks'):
            dt='min' if re.search(r'-delay_type\s+(min|minimum)',low) else 'max'; mm=re.search(r'-max_paths\s+(\d+)',low); count=int(mm.group(1)) if mm else 10
            out=report_timing(db,dt,count); rel='reports/timing/'+('hold_timing.rpt' if dt=='min' else 'setup_timing.rpt'); save_report(rel,out); out+='\n\nReport saved: '+rel
            save('timing_db.json',{'method':'deterministic graph-based simplified STA','units':'ns','last_calculated':timing(db)})
        elif low.startswith(('read_verilog ','read_sdc ')):
            args=shlex.split(command)
            if len(args)!=2: out=f"Error: {args[0]} syntax requires one project file path."
            else:
                source=(ROOT/args[1]).resolve()
                if ROOT not in source.parents or not source.is_file(): out=f"Error: cannot read project file '{args[1]}'."
                else:
                    content=source.read_text()
                    if args[0]=='read_verilog':
                        modules=re.findall(r'\bmodule\s+([A-Za-z_]\w*)',content)
                        if not modules: out=f"Error: no Verilog module declaration found in '{args[1]}'."
                        else:
                            db['design']['modules']=modules; db['design']['top']=modules[0]; db['history'].append(f"read_verilog {args[1]}"); out=f"Read simulated RTL: {args[1]} ({len(modules)} module(s)); design database hierarchy refreshed."
                    else:
                        cm=re.search(r'create_clock\s+-name\s+(\S+)\s+-period\s+([0-9.]+)',content)
                        srcm=re.search(r'\[get_(?:ports|pins)\s+([^\]\s]+)\]',content)
                        um=re.search(r'set_clock_uncertainty\s+([0-9.]+)',content)
                        if not cm: out=f"Error: no supported create_clock declaration found in '{args[1]}'."
                        else:
                            clk=cm.group(1); period=float(cm.group(2)); db['clocks'].setdefault(clk,{'latency_ns':0.0,'skew_ns':0.0,'generated':False}); db['clocks'][clk]['period_ns']=period
                            if srcm: db['clocks'][clk]['source']=srcm.group(1)
                            if um: db['clocks'][clk]['uncertainty_ns']=float(um.group(1))
                            for p in db['timing_paths']:
                                if p['launch_clock']==clk or p['capture_clock']==clk: p['period_ns']=period
                            db['history'].append(f"read_sdc {args[1]} clock={clk} period={period:.3f}ns"); out=f"Read simulated constraints: {args[1]} (clock {clk}, period {period:.3f} ns); timing database refreshed."
        elif low=='check_design':
            errors=[]; warnings=[]
            if not db.get('design',{}).get('top'): errors.append('top design is not defined')
            elif db['design']['top'] not in db.get('design',{}).get('modules',[]): errors.append('top design is absent from the loaded module list')
            cells=db.get('cells',{}); insts=db.get('instances',{})
            for inst,typ in insts.items():
                if inst not in cells: errors.append(f"instance {inst} has no cell record")
                elif cells[inst].get('type')!=typ: errors.append(f"instance {inst} type disagrees with its cell record")
            for path in db.get('timing_paths',[]):
                if path.get('cell') not in cells: errors.append(f"timing path {path.get('id')} references missing cell {path.get('cell')}")
                if path.get('net') not in db.get('nets',{}): errors.append(f"timing path {path.get('id')} references missing net {path.get('net')}")
                for ck in ('launch_clock','capture_clock'):
                    if path.get(ck) not in db.get('clocks',{}): errors.append(f"timing path {path.get('id')} references missing clock {path.get(ck)}")
            report=['Fusion Compiler check_design (simulated)','Design: '+str(db.get('design',{}).get('top')),
                    f"Modules: {len(db.get('design',{}).get('modules',[]))} | Instances: {len(insts)} | Timing paths: {len(db.get('timing_paths',[]))}",
                    f"Errors: {len(errors)} | Warnings: {len(warnings)}"]
            report.extend('ERROR: '+x for x in errors); report.extend('WARNING: '+x for x in warnings)
            if not errors and not warnings: report.append('Design database consistency checks passed.')
            rel='reports/summary/check_design.rpt'; save_report(rel,'\n'.join(report)); out='\n'.join(report)+f"\nReport saved: {rel}"
        elif low=='check_timing':
            out=f"check_timing: 0 errors, {len(db['constraints']['unconstrained_endpoints'])} unconstrained endpoint(s), {db['constraints']['max_transition_violations']} max_transition violation(s).\nReport saved: reports/timing/check_timing.rpt"; save_report('reports/timing/check_timing.rpt',out)
        elif low=='update_timing':
            save('timing_db.json',{'method':'deterministic graph-based simplified STA','units':'ns','last_calculated':timing(db)}); out='PrimeTime update_timing: simulated timing graph recalculated from current design database.'
        elif low=='report_qor' or low.startswith('report_qor'):
            m=metrics(db); out=f"QoR Summary\nWNS: {ns(m['wns_ns'])}\nTNS: {ns(m['tns_ns'])}\nHold WNS: {ns(m['hold_wns_ns'])}\nArea: {m['area_um2']:.2f} um^2\n"; save_report('reports/summary/qor.rpt',out); out+='Report saved: reports/summary/qor.rpt'
        elif low.startswith('size_cell '):
            args=shlex.split(command)
            if len(args)!=3 or args[1] not in db['cells']: out='Error: size_cell syntax is size_cell <existing_instance> <cell_type>.'
            else:
                inst,typ=args[1],args[2]; c=db['cells'][inst]; old=c['type']; factors={'BUF_X2':.78,'BUF_X4':.63,'AOI21_X2':.78,'DFF_X2':.82,'INV_X2':.75}
                if typ not in factors: out=f"Error: cell '{typ}' is not in the simulated library. See libraries/simulated.lib."
                else:
                    f=factors[typ]; c['type']=typ; db['instances'][inst]=typ; c['area_um2']*=1.35; c['cell_delay_max_ns']*=f; c['cell_delay_min_ns']*=max(.72,f-.05); db['power']['dynamic_mw']+=.12; db['power']['leakage_mw']+=.025; db['history'].append(f"size_cell {inst} {old}->{typ}")
                    state['last_explanation']=f"Upsized {inst} from {old} to {typ}; modeled max/min cell delay and area changed. Check setup, hold, and area reports for side effects."; out=f"Information: resized {inst} from {old} to {typ}.\nArea and timing database updated."
        elif low.startswith('insert_buffer '):
            args=shlex.split(command)
            if len(args)!=3 or args[1] not in db['nets']: out='Error: insert_buffer syntax is insert_buffer <existing_net> <cell_type>.'
            elif args[2] not in ('BUF_X2','BUF_X4'): out=f"Error: cell '{args[2]}' is not in the simulated library."
            else:
                n=db['nets'][args[1]]; n['fanout']=max(1,n['fanout']-8); n['net_delay_max_ns']*=.72; n['net_delay_min_ns']+=.018; old_wire=n['wirelength_um']; n['wirelength_um']*=.94; db['physical']['wirelength_um']-=old_wire-n['wirelength_um']; n['max_transition_violation']=False; db['constraints']['max_transition_violations']=max(0,db['constraints']['max_transition_violations']-1); eco_inst='ECO_BUF_'+str(len(db['history'])+1); db['cells'][eco_inst]={'type':args[2],'area_um2':.42,'cell_delay_max_ns':.035,'cell_delay_min_ns':.020}; db['instances'][eco_inst]=args[2]; db['power']['dynamic_mw']+=.08; db['power']['leakage_mw']+=.018; db['history'].append(f"insert_buffer {args[1]} {args[2]}"); state['last_explanation']=f"Inserted {args[2]} on {args[1]}; fanout, estimated wirelength, and net delay fell, while cell area, power, and minimum delay rose. The simplified model does not guarantee all path slacks improve."; out=f"Information: inserted {args[2]} on {args[1]}.\nUpdated fanout, wirelength, net delay, transition status, area, power, and timing database."
        else:
            # Physical features are deliberately gated to Iteration 2.
            out=f"Error: '{command.split()[0]}' is planned for Iteration 2 and is not enabled in the current simulator."
    else: out=f"Error: unknown command '{command.split()[0]}'. Type 'help' for supported commands."
    state['last_command']=command
    save('session.json',state)
    if not out.startswith('Error:'):
        save('design_db.json',db); save('metrics.json',metrics(db)); save('timing_db.json',{'method':'deterministic graph-based simplified STA','units':'ns','last_calculated':timing(db)})
        (SIM/'state.md').write_text(f"# Persistent simulator state\n\nActive stage: {state['active_stage']}\nActive tool: {state['active_tool']}\nCompleted stages: {state['completed_stages'] or 'none'}\n\nLatest metrics (derived from design_db.json): `{json.dumps(metrics(db),sort_keys=True)}`\n")
        if db.get('history'):
            (SIM/'history.md').write_text('# Change history\n\n- Project initialized from the supplied radar processor partition resume excerpt.\n- Iteration 1 database seeded with deterministic setup/hold paths and physical summary context.\n' + ''.join(f"- {item}\n" for item in db['history']))
    history=load('command_history.json',[]); history.append({'time_utc':datetime.now(timezone.utc).isoformat(),'tool':tool,'command':command,'success':not out.startswith('Error:')}); save('command_history.json',history)
    log_line(f"{tool}> {command}\n{out}", 'errors' if out.startswith('Error:') else 'tool')
    print(out)

def main():
    argv=sys.argv[1:]
    if argv and argv[0]=='--new':
        if len(argv)<2: print('Usage: python3 eda_sim.py --new <project_name_or_path>'); return
        ok,message=create_project(argv[1]); print(message); return
    selected_project=False
    if argv and argv[0]=='--project':
        if len(argv)<2: print('Usage: eda_sim.py --project <project_dir> [command]'); return
        project_path=Path(argv[1]).expanduser()
        if not project_path.is_dir(): print(f'Error: project directory does not exist: {project_path}'); return
        set_project_root(project_path); selected_project=True; argv=argv[2:]
    if selected_project and not (SIM/'design_db.json').exists() and not (SIM/'project_spec.json').exists():
        print(f"Error: {ROOT} has no .sim/project_spec.json. Create a profile or use --new to scaffold one."); return
    init_files()
    if argv:
        run_command(' '.join(argv)); return
    state=load('session.json',{'active_tool':'fusion_compiler'})
    print(f"EDA Practice Lab | {ROOT.name} | active tool: {state['active_tool']}")
    if not (SIM/'design_db.json').exists(): print("Project profile required: edit .sim/project_spec.json, set ready_to_initialize=true, then enter 'init'.")
    else: print("Enter a command, 'help' for supported syntax, or 'exit' to leave.")
    while True:
        try: command=input('eda> ').strip()
        except (EOFError,KeyboardInterrupt):
            print()
            return
        if command.lower() in ('exit','quit'): return
        if not command: continue
        run_command(command)

if __name__=='__main__': main()
