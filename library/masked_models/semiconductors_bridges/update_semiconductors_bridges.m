function update_semiconductors_bridges(step)
%UPDATE_SEMICONDUCTORS_BRIDGES  Build the 27 bridge libraries of masked_models/semiconductors_bridges:
%   each masked block holds one Simscape language component (the whole power stage: all the switch
%   cells, and the clamp diode cells of the NPC bridges, with their snubbers and thermal networks) and
%   one MATLAB Function (the measurements).
%
%   update_semiconductors_bridges           % all: the 27 bridge components, ssc_build, the 27 libraries
%   update_semiconductors_bridges('ssc')    % only the 27 bridge components and ssc_build
%   update_semiconductors_bridges('slx')    % only the 27 libraries (bridges_ssc_lib.slx already built)
%
%   Bridges: half / full / three-phase bridge x two-level / three-level T-type / three-level NPC x
%   ideal switch / mos_simple_2th / igbt_simple_2th.
%
%   Sources
%     ../../foundation/pwr_electronics/+bridges_ssc/+cells/  the cells, written by hand: switch cells
%         ideal_switch_cell.ssc, igbt_simple_2th_cell.ssc, mos_simple_2th_cell.ssc; clamp diode cells
%         of the NPC bridges ideal_clamp_diode_cell.ssc, clamp_diode_th_cell.ssc (device
%         clamp_diode_th.ssc)
%     ../../foundation/pwr_electronics/+bridges_ssc/         the 27 bridge components, WRITTEN BY THIS
%         FUNCTION from the switch cells (their parameter sections are copied), the clamp parameters
%         of the families below and the topology rules below: change a cell or this function, not
%         the bridge files
%     private/bridge_meas_ideal.m, private/bridge_meas_2th.m, private/bridge_meas_2th_npc.m  code of
%         the MATLAB Function blocks
%   ssc_build compiles the package into ../../foundation/pwr_electronics/bridges_ssc_lib.slx; it needs
%   library/foundation/semiconductors (igbt_simple_2th, mos_simple_2th) on the path, added here when
%   missing (with library/foundation/pwr_electronics). Commit the .ssc files, bridges_ssc_lib.slx and the
%   27 libraries together.
%
%   Library <topology>/<name>.slx, one masked block <name> (block name = file name), inside:
%     gate_commands (Inport) -> Bus Selector (gate signals Q1..Qn) -> Mux -> gates (Simulink-PS
%       Converter, dimensionless) -> input G of power_stage
%     power_stage: Simscape block of the component bridges_ssc.<name> (library link to bridges_ssc_lib),
%       every parameter set to a mask variable
%     output M of power_stage -> meas (PS-Simulink Converter, dimensionless) -> bridge_meas_ideal,
%       bridge_meas_2th or bridge_meas_2th_npc (MATLAB Function, inherited sample time) -> Demux ->
%       Bus Creator (one named element per measurement) -> m (Outport)
%     Connection Ports udc(+), [np], udc(-) (left) and the ac terminals (right) on the nodes of power_stage
%   The mask parameters (names, prompts, defaults, groups), the ports, the elements of the bus m, the
%   icon and the Help of the two-level and T-type bridges are the ones of the former Simulink bridges,
%   so the models that link the blocks keep working; the NPC bridges have the ports and the gate bus of
%   the T-type bridges, the mask of the T-type bridges plus the group Clamp diodes (2th families) and
%   the clamp diode measurements at the end of the bus m. Each library is built from scratch: the
%   existing .slx is replaced.

    if nargin < 1
        step = 'all';
    end
    step = lower(char(step));
    assert(any(strcmp(step, {'all', 'ssc', 'slx'})), ...
        'update_semiconductors_bridges: argument ''all'', ''ssc'' or ''slx'' expected, not ''%s''', step);

    here    = fileparts(mfilename('fullpath'));
    libroot = fileparts(fileparts(here));                       % .../library
    pe      = fullfile(libroot, 'foundation', 'pwr_electronics');
    semis   = fullfile(libroot, 'foundation', 'semiconductors');
    pkg     = 'bridges_ssc';
    pkgdir  = fullfile(pe, ['+' pkg]);
    ssclib  = [pkg '_lib'];
    assert(exist(fullfile(pkgdir, '+cells'), 'dir') == 7, 'update_semiconductors_bridges: %s not found', ...
        fullfile(pkgdir, '+cells'));
    if isempty(which('igbt_simple_2th_lib'))
        addpath(semis);
        fprintf('added to the path: %s\n', semis);
    end
    if isempty(which('ideal_bridges_lib'))
        addpath(pe);
        fprintf('added to the path: %s\n', pe);
    end

    T  = topologies();
    Lv = levels();
    F  = families();

    % ---- 1. the 27 bridge components and ssc_build
    if any(strcmp(step, {'all', 'ssc'}))
        for f = 1:numel(F)
            cellfile = fullfile(pkgdir, '+cells', [F(f).cell '.ssc']);
            [secs, pnames] = cell_parameters(fileread(cellfile));
            check_mapping(F(f), pnames, cellfile);
            clampfile = fullfile(pkgdir, '+cells', [F(f).clamp.cell '.ssc']);
            [~, cnames] = cell_parameters(fileread(clampfile));
            check_clamp(F(f), cnames, pnames, clampfile);
            for t = 1:numel(T)
                for l = 1:numel(Lv)
                    name = bridge_name(T(t), Lv(l), F(f));
                    write_if_changed(fullfile(pkgdir, [name '.ssc']), bridge_ssc(T(t), Lv(l), F(f), secs, pnames));
                end
            end
        end
        if bdIsLoaded(ssclib)
            close_system(ssclib, 0);
        end
        old = cd(pe);
        restore = onCleanup(@() cd(old));
        ssc_build(pkg);
        clear restore
        fprintf('ssc_build %s -> %s\n', pkg, fullfile(pe, [ssclib '.slx']));
    end

    % ---- 2. the 27 libraries
    if any(strcmp(step, {'all', 'slx'}))
        assert(exist(ssclib, 'file') == 4, ['update_semiconductors_bridges: %s.slx not found on the path: ' ...
            'run update_semiconductors_bridges(''ssc'') first'], ssclib);
        load_system(ssclib);
        blks = find_system(ssclib, 'LookUnderMasks', 'all', 'FollowLinks', 'on', 'BlockType', 'SimscapeBlock');
        cps  = cellfun(@(b) get_param(b, 'ComponentPath'), blks, 'UniformOutput', false);
        for t = 1:numel(T)
            for l = 1:numel(Lv)
                for f = 1:numel(F)
                    name = bridge_name(T(t), Lv(l), F(f));
                    k = find(strcmp(cps, [pkg '.' name]), 1);
                    assert(~isempty(k), 'update_semiconductors_bridges: block of %s.%s not found in %s', pkg, name, ssclib);
                    build_library(here, T(t), Lv(l), F(f), blks{k}, pkg);
                end
            end
        end
    end
end

% ======================================================================================================
%  tables
% ======================================================================================================
function T = topologies()
%TOPOLOGIES  name, titles, number of legs, ac port labels (block) and ac node names (component).
    T = struct( ...
        'name',  {'half_bridge', 'full_bridge', 'three_phase_bridge'}, ...
        'title', {'half bridge', 'full bridge', 'three-phase bridge'}, ...
        'Title', {'Half Bridge', 'Full Bridge', 'Three-Phase Bridge'}, ...
        'legs',  {1, 2, 3}, ...
        'ac',    {{'u'}, {'uac(+)', 'uac(-)'}, {'u', 'v', 'w'}}, ...
        'acn',   {{'u'}, {'acp', 'acm'}, {'u', 'v', 'w'}});
end

function Lv = levels()
%LEVELS  Bridge levels: name (in the block names), titles, switching devices and clamp diodes per leg,
%   dc ports (block labels, left side, top to bottom).
    Lv = struct( ...
        'name',  {'two_level', 'three_level_ttype', 'three_level_npc'}, ...
        'title', {'two-level', 'three-level T-type', 'three-level NPC'}, ...
        'Title', {'Two-Level', 'T-Type', 'NPC'}, ...
        'icon',  {'2 levels', 'T-type 3 levels', 'NPC 3 levels'}, ...
        'nsw',   {2, 4, 4}, ...
        'ncl',   {0, 0, 2}, ...
        'dc',    {{'udc(+)', 'udc(-)'}, {'udc(+)', 'np', 'udc(-)'}, {'udc(+)', 'np', 'udc(-)'}});
end

function F = families()
%FAMILIES  Device families. params: {mask variable, prompt, default, component parameter, unit}, in the
%   order of the mask; groups: {group prompt, {mask variables}}.
    thermal = @(jh_t, jh_d, cj) { ...
        'rth_switch_JH_m',      'Thermal resistance junction-heatsink, transistor die [K/W]', jh_t,   'Rth_jh_t', 'K/W';
        'rth_switch_HA_m',      'Thermal resistance heatsink-ambient, transistor die [K/W]',  '0.05', 'Rth_ha_t', 'K/W';
        'rth_diode_JH_m',       'Thermal resistance junction-heatsink, diode die [K/W]',      jh_d,   'Rth_jh_d', 'K/W';
        'rth_diode_HA_m',       'Thermal resistance heatsink-ambient, diode die [K/W]',       '0.05', 'Rth_ha_d', 'K/W';
        'JunctionTermalMass_m', 'Junction thermal mass of each die [J/K]',                    cj,     'Cth_j',    'J/K';
        'Tambient_m',           'Ambient temperature [degC]',                                 '40',   'Tamb',     'degC';
        'mass_heatsink_m',      'Heatsink mass seen by each die [kg]',                        '1',    'm_hs',     'kg';
        'specific_heat_m',      'Specific heat of the heatsink [J/(K kg)]',                   '900',  'c_hs',     'J/(kg*K)'};
    thermal_names = {'rth_switch_JH_m', 'rth_switch_HA_m', 'rth_diode_JH_m', 'rth_diode_HA_m', ...
                     'JunctionTermalMass_m', 'Tambient_m', 'mass_heatsink_m', 'specific_heat_m'};
    sig2th = @(p, k) {sprintf('%s_current_Q%d', p, k), sprintf('%s_voltage_Q%d', p, k), ...
        sprintf('%s_ploss_Q%d', p, k), sprintf('%s_JH_temp_Q%d', p, k), sprintf('%s_HA_temp_Q%d', p, k), ...
        sprintf('diode_current_Q%d', k), sprintf('diode_ploss_Q%d', k), sprintf('diode_JH_temp_Q%d', k), ...
        sprintf('diode_HA_temp_Q%d', k)};

    % clamp diodes of the NPC bridges. clamp.params: mask parameters of the group Clamp diodes, as
    % params (the component parameter is declared in the bridge component); clamp.args: {parameter of
    % the clamp cell, expression of parameters of the bridge component}.
    clamp_th_params = @(vf, rd, err, jh, p_vf, p_rd, p_err) { ...
        'v_gamma_clamp_m', p_vf,  vf,  'Vf_cl',  'V';
        'rd_on_clamp_m',   p_rd,  rd,  'Rd_cl',  'mOhm';
        'Err_clamp_m',     p_err, err, 'Err_cl', 'mJ';
        'rth_clamp_JH_m',  'Thermal resistance junction-heatsink, clamp diode die [K/W]', jh,     'Rth_jh_cl', 'K/W';
        'rth_clamp_HA_m',  'Thermal resistance heatsink-ambient, clamp diode die [K/W]',  '0.05', 'Rth_ha_cl', 'K/W'};
    clamp_th_desc = ['Clamp diodes D1..D2L, two per leg between np and the inner nodes of the leg: ' ...
        'loss-oriented diodes (knee + slope, recovery energy scaled from one datasheet point at Ic_ref, ' ...
        'Vdc_ref and charged when the commutation reverse biases the diode) with RC snubber and their own ' ...
        'thermal network; the group Clamp diodes holds their conduction, recovery and thermal resistance ' ...
        'data, the other parameters are those of the switch cells. Bus m, after the devices, per clamp ' ...
        'diode k: clamp_current (forward), clamp_voltage (reverse), clamp_ploss, clamp_JH_temp, ' ...
        'clamp_HA_temp.'];
    sigcl_th = @(k) {sprintf('clamp_current_D%d', k), sprintf('clamp_voltage_D%d', k), ...
        sprintf('clamp_ploss_D%d', k), sprintf('clamp_JH_temp_D%d', k), sprintf('clamp_HA_temp_D%d', k)};

    F = struct('name', {}, 'short', {}, 'Title', {}, 'cell', {}, 'ports', {}, 'nout', {}, 'mfun', {}, ...
               'mfun_params', {}, 'sigs', {}, 'params', {}, 'groups', {}, 'description', {}, 'clamp', {});

    F(1).name  = 'ideal_switch';
    F(1).short = 'ideal switch';
    F(1).Title = 'Ideal Switch';
    F(1).cell  = 'ideal_switch_cell';
    F(1).ports = {'C', 'E'};
    F(1).nout  = 2;
    F(1).mfun  = 'bridge_meas_ideal';
    F(1).mfun_params = {};
    F(1).sigs  = @(k) {sprintf('switch_current_Q%d', k), sprintf('switch_voltage_Q%d', k)};
    F(1).params = {
        'Rds_on',     'On-state resistance of the switch [Ohm]', '1.85e-3', 'Ron', 'Ohm';
        'Vdon_diode', 'Diode forward voltage [V]',               '0.35',    'Vf',  'V';
        'Rdon_diode', 'Diode on-state resistance [Ohm]',         '1.85e-3', 'Rd',  'Ohm';
        'Csnubber',   'RC snubber capacitance [F]',              '6e-9',    'Csn', 'F';
        'Rsnubber',   'RC snubber resistance [Ohm]',             '3e3',     'Rsn', 'Ohm';
        'Vth',        'Gate threshold: the switch is closed when the gate command is above Vth', '7.5', 'Vth', '1'};
    F(1).groups = {'Switch and diode', {'Rds_on', 'Vdon_diode', 'Rdon_diode', 'Vth'};
                   'RC snubber',       {'Csnubber', 'Rsnubber'}};
    F(1).description = ['Ideal switch cells: Simscape Foundation controlled switch (closed when the gate ' ...
        'command is above Vth) with antiparallel piecewise-linear diode and RC snubber. No losses are ' ...
        'computed; the cell measures the device current (positive from collector/drain to emitter/source, ' ...
        'diode current negative) and the device voltage. Bus m: switch_current_Qk, switch_voltage_Qk.'];
    F(1).clamp = struct('cell', 'ideal_clamp_diode_cell', 'nout', 2, 'mfun', 'bridge_meas_ideal', ...
        'sigs', @(k) {sprintf('clamp_current_D%d', k), sprintf('clamp_voltage_D%d', k)}, ...
        'params', {cell(0, 5)}, ...
        'args', {{'Vf', 'Vf'; 'Rd', 'Rd'; 'Csn', 'Csn'; 'Rsn', 'Rsn'}}, ...
        'description', ['Clamp diodes D1..D2L, two per leg between np and the inner nodes of the leg: ' ...
            'piecewise-linear diodes with the diode forward voltage, diode resistance and RC snubber of the ' ...
            'switch cells. Bus m, after the devices: clamp_current_Dk (forward current, anode to cathode), ' ...
            'clamp_voltage_Dk (reverse voltage).']);

    F(2).name  = 'mos_simple_2th';
    F(2).short = 'mos_simple_2th';
    F(2).Title = 'MOSFET Simple 2th';
    F(2).cell  = 'mos_simple_2th_cell';
    F(2).ports = {'D', 'S'};
    F(2).nout  = 9;
    F(2).mfun  = 'bridge_meas_2th';
    F(2).mfun_params = {'Tambient_m'};
    F(2).sigs  = @(k) sig2th('mosfet', k);
    F(2).params = [{
        'rds_on_m',              'On-state resistance at Tj_ref [mOhm]',                     '2.6',    'Rds_on',   'mOhm';
        'alpha_R_m',             'Rds_on temperature coefficient, 0 disables it [1/K]',      '0',      'alpha_R',  '1/K';
        'Tj_ref_m',              'Reference junction temperature of Rds_on [degC]',          '125',    'Tj_ref',   'degC';
        'Roff_m',                'Off-state resistance [Ohm]',                               '1e7',    'Roff',     'Ohm';
        'v_gamma_m',             'Diode knee voltage [V]',                                   '4.5',    'Vf',       'V';
        'rd_on_m',               'Diode differential resistance [mOhm]',                     '0.185',  'Rd',       'mOhm';
        'two_die_m',             'Diode die: 1 = separate die (losses to Hd), 0 = body diode (losses to Ht)', '0', 'two_die', '1';
        'G_th_m',                'Gate threshold: on when the gate command is above G_th',   '0.5',    'G_th',     '1';
        'Eon_m',                 'Turn-on energy at Ic_ref, Vdc_ref [mJ]',                   '24',     'Eon_ref',  'mJ';
        'Eoff_m',                'Turn-off energy at Ic_ref, Vdc_ref [mJ]',                  '8',      'Eoff_ref', 'mJ';
        'Err_m',                 'Diode recovery energy at Ic_ref, Vdc_ref [mJ]',            '1.1',    'Err_ref',  'mJ';
        'Ic_ref_m',              'Reference current of the energies [A]',                    '450',    'Iref',     'A';
        'Vdc_ref_m',             'Reference voltage of the energies [V]',                    '600',    'Vref',     'V';
        'ki_m',                  'Current exponent of the energy scaling',                   '1',      'ki',       '1';
        'kv_m',                  'Voltage exponent of the energy scaling',                   '1',      'kv',       '1';
        'Vth_off_m',             'Turn-off / recovery detection threshold [V]',              '50',     'Vth_off',  'V';
        'Vth_on_m',              'Turn-on detection threshold (< Vth_off) [V]',              '25',     'Vth_on',   'V';
        'V_sm_m',                'Smoothing width of the blocking detector [V]',             '10',     'V_sm',     'V';
        'time_constant_edge_m',  'Sample-and-hold time constant (<< dead time) [us]',        '0.1',    'tau_s',    'us';
        'tau_v_m',               'Blocking voltage estimator time constant [us]',            '10',     'tau_v',    'us';
        'time_constant_ploss_m', 'Energy-to-power lag time constant (2-5 x Tsw) [us]',       '200',    'tau_p',    'us';
        'i_eps_m',               'Current smoothing [A]',                                    '1e-3',   'i_eps',    'A';
        'Csnubber_m',            'RC snubber capacitance [F]',                               '12e-12', 'Csn',      'F';
        'Rsnubber_m',            'RC snubber resistance [Ohm]',                              '2200',   'Rsn',      'Ohm'};
        thermal('0.116', '0.116', '0.2')];
    F(2).groups = {'Conduction',           {'rds_on_m', 'alpha_R_m', 'Tj_ref_m', 'Roff_m', 'v_gamma_m', 'rd_on_m', 'two_die_m'};
                   'Gate',                 {'G_th_m'};
                   'Switching energies',   {'Eon_m', 'Eoff_m', 'Err_m', 'Ic_ref_m', 'Vdc_ref_m', 'ki_m', 'kv_m', ...
                                            'Vth_off_m', 'Vth_on_m', 'V_sm_m'};
                   'Numerics and snubber', {'time_constant_edge_m', 'tau_v_m', 'time_constant_ploss_m', 'i_eps_m', ...
                                            'Csnubber_m', 'Rsnubber_m'};
                   'Thermal network',      thermal_names};
    F(2).description = ['MOSFET cells built on mos_simple_2th (library/foundation/semiconductors): resistive ' ...
        'bidirectional channel (synchronous rectification), piecewise-linear diode, switching energies scaled ' ...
        'from one datasheet point, optional Rds_on temperature coefficient, separate thermal ports for the ' ...
        'channel and the diode die (two_die = 0 charges the body diode losses to the transistor die). Each die ' ...
        'drives its own junction thermal mass -> Rth JH -> heatsink mass -> Rth HA -> ambient temperature ' ...
        'source. The gate command is compared with G_th (works with 0/1 logic and with +15/-10 V). Bus m per ' ...
        'device k: mosfet_current, mosfet_voltage, mosfet_ploss, mosfet_JH_temp, mosfet_HA_temp, diode_current, ' ...
        'diode_ploss, diode_JH_temp, diode_HA_temp (temperatures are differences in K). Default data: ' ...
        'Wolfspeed CAB450M12XM3.'];
    F(2).clamp = struct('cell', 'clamp_diode_th_cell', 'nout', 5, 'mfun', 'bridge_meas_2th_npc', ...
        'sigs', sigcl_th, ...
        'params', {clamp_th_params('4.5', '0.185', '1.1', '0.116', ...
            'Clamp diode knee voltage [V]', 'Clamp diode differential resistance [mOhm]', ...
            'Clamp diode recovery energy at Ic_ref, Vdc_ref [mJ]')}, ...
        'args', {{'Vf', 'Vf_cl'; 'Rd', 'Rd_cl'; 'Goff', '1/Roff'; 'Err_ref', 'Err_cl'; 'I_ref', 'Iref'; ...
                  'V_ref', 'Vref'; 'ki', 'ki'; 'kv', 'kv'; 'V_rr_th', 'Vth_off'; 'tau_s', 'tau_s'; ...
                  'tau_p', 'tau_p'; 'Csn', 'Csn'; 'Rsn', 'Rsn'; 'Rth_jh', 'Rth_jh_cl'; 'Rth_ha', 'Rth_ha_cl'; ...
                  'Cth_j', 'Cth_j'; 'm_hs', 'm_hs'; 'c_hs', 'c_hs'; 'Tamb', 'Tamb'}}, ...
        'description', [clamp_th_desc ' Default data of the clamp diodes: the body diode of the ' ...
            'switches (replace them with the data of the clamp diodes of the module).']);

    F(3).name  = 'igbt_simple_2th';
    F(3).short = 'igbt_simple_2th';
    F(3).Title = 'IGBT Simple 2th';
    F(3).cell  = 'igbt_simple_2th_cell';
    F(3).ports = {'C', 'E'};
    F(3).nout  = 9;
    F(3).mfun  = 'bridge_meas_2th';
    F(3).mfun_params = {'Tambient_m'};
    F(3).sigs  = @(k) sig2th('igbt', k);
    F(3).params = [{
        'vce_sat_m',             'Collector-emitter on-state voltage (knee) [V]',            '0.96',   'Vce_sat',  'V';
        'rce_on_m',              'IGBT on-state series resistance (slope) [mOhm]',           '3.05',   'Ron',      'mOhm';
        'v_gamma_m',             'Diode forward voltage (knee) [V]',                         '0.90',   'Vf',       'V';
        'rd_on_m',               'Diode series resistance (slope) [mOhm]',                   '2.15',   'Rd',       'mOhm';
        'Gce_off_m',             'Off-state conductance [1/Ohm]',                            '1e-6',   'Goff',     '1/Ohm';
        'Vth_gate_m',            'Gate-emitter threshold voltage [V]',                       '5.8',    'Vth',      'V';
        'Vth_gate_hyst_m',       'Half hysteresis band for the switching events [V]',        '0.85',   'Vhyst',    'V';
        'Eon_m',                 'Turn-on energy at Ic_ref, Vdc_ref [mJ]',                   '135',    'Eon_ref',  'mJ';
        'Eoff_m',                'Turn-off energy at Ic_ref, Vdc_ref [mJ]',                  '155',    'Eoff_ref', 'mJ';
        'Err_m',                 'Reverse recovery energy at Ic_ref, Vdc_ref [mJ]',          '110',    'Err_ref',  'mJ';
        'Ic_ref_m',              'Reference current of the energies [A]',                    '450',    'Ic_ref',   'A';
        'Vdc_ref_m',             'Reference voltage of the energies [V]',                    '900',    'Vdc_ref',  'V';
        'Vblock_Errf_m',         'Blocking detection level for the Err event [V]',           '50',     'V_rr_th',  'V';
        'time_constant_edge_m',  'Sample&hold time constant (<< on-time) [us]',              '1',      'tau_s',    'us';
        'time_constant_ploss_m', 'Loss averaging time constant (2-5 x Tsw) [us]',            '200',    'tau_p',    'us';
        'Csnubber_m',            'RC snubber capacitance [F]',                               '12e-12', 'Csn',      'F';
        'Rsnubber_m',            'RC snubber resistance [Ohm]',                              '2200',   'Rsn',      'Ohm'};
        thermal('0.093', '0.152', '0.81')];
    F(3).groups = {'Conduction',           {'vce_sat_m', 'rce_on_m', 'v_gamma_m', 'rd_on_m', 'Gce_off_m'};
                   'Gate',                 {'Vth_gate_m', 'Vth_gate_hyst_m'};
                   'Switching energies',   {'Eon_m', 'Eoff_m', 'Err_m', 'Ic_ref_m', 'Vdc_ref_m', 'Vblock_Errf_m'};
                   'Numerics and snubber', {'time_constant_edge_m', 'time_constant_ploss_m', 'Csnubber_m', 'Rsnubber_m'};
                   'Thermal network',      thermal_names};
    F(3).description = ['IGBT cells built on igbt_simple_2th (library/foundation/semiconductors): knee + slope ' ...
        'conduction, switching energies scaled from one datasheet point, separate thermal ports for the IGBT ' ...
        'and the free-wheeling diode. Each die drives its own junction thermal mass -> Rth JH -> heatsink mass ' ...
        '-> Rth HA -> ambient temperature source. Gate command in volts (modulators: +15/-10 V). Bus m per ' ...
        'device k: igbt_current, igbt_voltage, igbt_ploss, igbt_JH_temp, igbt_HA_temp, diode_current, ' ...
        'diode_ploss, diode_JH_temp, diode_HA_temp (temperatures are differences in K). Default data: ' ...
        'Infineon FF450R17ME4 at 125 degC.'];
    F(3).clamp = struct('cell', 'clamp_diode_th_cell', 'nout', 5, 'mfun', 'bridge_meas_2th_npc', ...
        'sigs', sigcl_th, ...
        'params', {clamp_th_params('0.90', '2.15', '110', '0.152', ...
            'Clamp diode forward voltage (knee) [V]', 'Clamp diode series resistance (slope) [mOhm]', ...
            'Clamp diode reverse recovery energy at Ic_ref, Vdc_ref [mJ]')}, ...
        'args', {{'Vf', 'Vf_cl'; 'Rd', 'Rd_cl'; 'Goff', 'Goff'; 'Err_ref', 'Err_cl'; 'I_ref', 'Ic_ref'; ...
                  'V_ref', 'Vdc_ref'; 'ki', '1'; 'kv', '1'; 'V_rr_th', 'V_rr_th'; 'tau_s', 'tau_s'; ...
                  'tau_p', 'tau_p'; 'Csn', 'Csn'; 'Rsn', 'Rsn'; 'Rth_jh', 'Rth_jh_cl'; 'Rth_ha', 'Rth_ha_cl'; ...
                  'Cth_j', 'Cth_j'; 'm_hs', 'm_hs'; 'c_hs', 'c_hs'; 'Tamb', 'Tamb'}}, ...
        'description', [clamp_th_desc ' Default data of the clamp diodes: the free-wheeling diode of ' ...
            'the switches (replace them with the data of the clamp diodes of the module).']);
end

function name = bridge_name(T, Lv, F)
    name = sprintf('%s_%s_%s', T.name, Lv.name, F.name);
end

function sel = gate_signals(T, Lv)
%GATE_SIGNALS  Elements of the bus gate_commands read by the Bus Selector, in device order Q1..Qn.
%   The NPC bridges read the bus of the T-type bridges: the three-level modulators of
%   masked_models/modulators give per leg P = Q1 + Q2, O = Q2 + Q3, N = Q3 + Q4 (Q1 / Q3 and Q2 / Q4
%   complementary), the switching states of both topologies.
    if Lv.nsw == 2
        sel = arrayfun(@(k) sprintf('gate_cmd_Q%d', k), 1:2*T.legs, 'UniformOutput', false);
    elseif T.legs == 1
        sel = arrayfun(@(k) sprintf('cmd_gate_Q%d', k), 1:4, 'UniformOutput', false);
    else
        if T.legs == 2
            ph = {'1', '2'};
        else
            ph = {'u', 'v', 'w'};
        end
        sel = {};
        for l = 1:T.legs
            for k = 1:4
                sel{end + 1} = sprintf('gate_cmds_ph%s.cmd_gate_Q%d', ph{l}, k); %#ok<AGROW>
            end
        end
    end
end

% ======================================================================================================
%  Simscape language: the bridge components
% ======================================================================================================
function [secs, names] = cell_parameters(txt)
%CELL_PARAMETERS  The parameter sections of a cell component: secs(k).header ('parameters' or
%   'parameters (Conversion = absolute)') and secs(k).body (lines, as in the file); names = all the
%   parameter names in declaration order.
    lines = splitlines(txt);
    secs  = struct('header', {}, 'body', {});
    names = {};
    k = 1;
    while k <= numel(lines)
        s = strtrim(lines{k});
        if startsWith(s, 'parameters')
            body = {};
            k = k + 1;
            while ~strcmp(strtrim(lines{k}), 'end')
                body{end + 1} = lines{k}; %#ok<AGROW>
                tok = regexp(lines{k}, '^\s*([A-Za-z]\w*)\s*=', 'tokens', 'once');
                if ~isempty(tok)
                    names{end + 1} = tok{1}; %#ok<AGROW>
                end
                k = k + 1;
            end
            secs(end + 1) = struct('header', s, 'body', {body}); %#ok<AGROW>
        end
        k = k + 1;
    end
end

function check_mapping(F, pnames, cellfile)
%CHECK_MAPPING  Every parameter of the cell is set by exactly one mask variable and vice versa.
    mapped = F.params(:, 4)';
    missing = setdiff(pnames, mapped);
    extra   = setdiff(mapped, pnames);
    assert(isempty(missing) && isempty(extra) && numel(unique(mapped)) == numel(mapped), ...
        'update_semiconductors_bridges: parameters of %s not set by the mask: %s; mask entries without parameter: %s', ...
        cellfile, strjoin(missing, ', '), strjoin(extra, ', '));
end

function check_clamp(F, cnames, pnames, cellfile)
%CHECK_CLAMP  Every parameter of the clamp diode cell is set by exactly one argument, the arguments use
%   only parameters of the bridge component (those of the switch cell and the clamp parameters of the
%   mask), and the clamp parameters and mask variables are new names.
    set_ = F.clamp.args(:, 1)';
    missing = setdiff(cnames, set_);
    extra   = setdiff(set_, cnames);
    assert(isempty(missing) && isempty(extra) && numel(unique(set_)) == numel(set_), ...
        'update_semiconductors_bridges: parameters of %s not set: %s; arguments without parameter: %s', ...
        cellfile, strjoin(missing, ', '), strjoin(extra, ', '));
    cl = F.clamp.params(:, 4)';
    assert(isempty(intersect(cl, pnames)) && isempty(intersect(F.clamp.params(:, 1), F.params(:, 1))), ...
        'update_semiconductors_bridges: clamp parameters of %s already used by the switch cell or the mask', F.name);
    known = [pnames, cl];
    for k = 1:size(F.clamp.args, 1)
        ids = regexp(F.clamp.args{k, 2}, '[A-Za-z]\w*', 'match');
        bad = setdiff(ids, known);
        assert(isempty(bad), ['update_semiconductors_bridges: argument %s = %s of %s uses %s, not a ' ...
            'parameter of the bridge'], F.clamp.args{k, 1}, F.clamp.args{k, 2}, cellfile, strjoin(bad, ', '));
    end
end

function txt = bridge_ssc(T, Lv, F, secs, pnames)
%BRIDGE_SSC  Source of the bridge component: nodes, gate input G, measurement output M, the parameters
%   of the cells, an array of switch cells Q(1..n), in the NPC bridges an array of clamp diode cells
%   D(1..2L), and the connections of the topology.
    name  = bridge_name(T, Lv, F);
    legs  = T.legs;
    ttype = strcmp(Lv.name, 'three_level_ttype');
    npc   = strcmp(Lv.name, 'three_level_npc');
    ndev  = Lv.nsw*legs;
    ncl   = Lv.ncl*legs;
    nsig  = ndev*F.nout;
    if npc
        nsig = nsig + ncl*F.clamp.nout;
    end
    pC = F.ports{1};
    pE = F.ports{2};
    sel = gate_signals(T, Lv);

    L = mit_header();
    L{end + 1} = '';
    L{end + 1} = sprintf('component %s', name);
    L{end + 1} = sprintf('%% %s %s %s', T.Title, Lv.Title, F.Title);
    L{end + 1} = sprintf('%% Power stage of the masked block %s of', name);
    L{end + 1} = sprintf('%% masked_models/semiconductors_bridges/%s: %s %s of %d cells', T.name, Lv.title, T.title, ndev);
    if npc
        L{end + 1} = sprintf('%% bridges_ssc.cells.%s, all with the same parameters, and %d clamp', F.cell, ncl);
        L{end + 1} = sprintf('%% diode cells bridges_ssc.cells.%s.', F.clamp.cell);
    else
        L{end + 1} = sprintf('%% bridges_ssc.cells.%s, all with the same parameters.', F.cell);
    end
    L{end + 1} = '%';
    if npc
        L{end + 1} = '% Devices, collector (drain) -> emitter (source), and clamp diodes, anode -> cathode:';
    else
        L{end + 1} = '% Devices, collector (drain) -> emitter (source):';
    end
    for l = 1:legs
        ac = T.ac{l};
        if ttype
            b = 4*(l - 1);
            L{end + 1} = sprintf('%%   Q%-2d udc(+) -> %s', b + 1, ac);
            L{end + 1} = sprintf('%%   Q%-2d np -> common emitter of the neutral pair of leg %s', b + 2, ac);
            L{end + 1} = sprintf('%%   Q%-2d %s -> common emitter of the neutral pair of leg %s', b + 3, ac, ac);
            L{end + 1} = sprintf('%%   Q%-2d %s -> udc(-)', b + 4, ac);
        elseif npc
            b = 4*(l - 1);
            d = 2*(l - 1);
            L{end + 1} = sprintf('%%   Q%-2d udc(+) -> upper inner node of leg %s', b + 1, ac);
            L{end + 1} = sprintf('%%   Q%-2d upper inner node of leg %s -> %s', b + 2, ac, ac);
            L{end + 1} = sprintf('%%   Q%-2d %s -> lower inner node of leg %s', b + 3, ac, ac);
            L{end + 1} = sprintf('%%   Q%-2d lower inner node of leg %s -> udc(-)', b + 4, ac);
            L{end + 1} = sprintf('%%   D%-2d np -> upper inner node of leg %s (clamp diode)', d + 1, ac);
            L{end + 1} = sprintf('%%   D%-2d lower inner node of leg %s -> np (clamp diode)', d + 2, ac);
        else
            b = 2*(l - 1);
            L{end + 1} = sprintf('%%   Q%-2d udc(+) -> %s', b + 1, ac);
            L{end + 1} = sprintf('%%   Q%-2d %s -> udc(-)', b + 2, ac);
        end
    end
    L{end + 1} = '%';
    L{end + 1} = sprintf('%% Gate input G [%dx1], dimensionless, order Q1..Q%d (elements %s .. %s of the', ...
        ndev, ndev, sel{1}, sel{end});
    L{end + 1} = '% bus gate_commands of the masked block).';
    L{end + 1} = sprintf('%% Output M [%dx1], dimensionless: the %d values of the cell (output M of', nsig, F.nout);
    if npc
        L{end + 1} = sprintf('%% bridges_ssc.cells.%s) of Q1, then of Q2, ..., Q%d, then the %d values', F.cell, ndev, ...
            F.clamp.nout);
        L{end + 1} = sprintf('%% of the clamp diode cell (output M of bridges_ssc.cells.%s) of D1, ..., D%d.', ...
            F.clamp.cell, ncl);
    else
        L{end + 1} = sprintf('%% bridges_ssc.cells.%s) of Q1, then of Q2, ..., Q%d.', F.cell, ndev);
    end
    L{end + 1} = '%';
    L{end + 1} = '% Written by update_semiconductors_bridges.m (masked_models/semiconductors_bridges):';
    L{end + 1} = '% change the cell or that function, not this file.';
    L{end + 1} = '';

    % ---- ports
    L{end + 1} = '  nodes';
    L{end + 1} = '    dcp = foundation.electrical.electrical; % udc(+):left';
    if numel(Lv.dc) == 3
        L{end + 1} = '    np  = foundation.electrical.electrical; % np:left';
    end
    L{end + 1} = '    dcm = foundation.electrical.electrical; % udc(-):left';
    for l = 1:legs
        L{end + 1} = sprintf('    %-3s = foundation.electrical.electrical; %% %s:right', T.acn{l}, T.ac{l});
    end
    L{end + 1} = '  end';
    L{end + 1} = '';
    L{end + 1} = '  inputs';
    L{end + 1} = sprintf('    G = {zeros(%d, 1), ''1''}; %% G:left', ndev);
    L{end + 1} = '  end';
    L{end + 1} = '';
    L{end + 1} = '  outputs';
    L{end + 1} = sprintf('    M = {zeros(%d, 1), ''1''}; %% M:right', nsig);
    L{end + 1} = '  end';

    % ---- parameters of the cell (and of the clamp diodes)
    for s = 1:numel(secs)
        L{end + 1} = ''; %#ok<AGROW>
        L{end + 1} = ['  ' secs(s).header]; %#ok<AGROW>
        L = [L, secs(s).body(:)']; %#ok<AGROW>
        L{end + 1} = '  end'; %#ok<AGROW>
    end
    if npc && ~isempty(F.clamp.params)
        P = F.clamp.params;
        wn = max(cellfun(@numel, P(:, 4)));
        wv = max(cellfun(@numel, P(:, 3)));
        wu = max(cellfun(@numel, P(:, 5))) + 2;
        L{end + 1} = '';
        L{end + 1} = '  parameters';
        L{end + 1} = '    % --- clamp diodes ---';
        fmt = sprintf('    %%-%ds = {%%-%ds %%-%ds}; %%%% %%s', wn, wv + 1, wu);
        for k = 1:size(P, 1)
            L{end + 1} = sprintf(fmt, P{k, 4}, [P{k, 3} ','], ['''' P{k, 5} ''''], ...
                regexprep(P{k, 2}, '\s*\[[^\]]*\]$', '')); %#ok<AGROW>
        end
        L{end + 1} = '  end';
    end

    % ---- cells
    args = cellfun(@(p) sprintf('%s = %s', p, p), pnames, 'UniformOutput', false);
    head = sprintf('      Q(k) = bridges_ssc.cells.%s(', F.cell);
    L{end + 1} = '';
    L{end + 1} = sprintf('  for k = 1:%d', ndev);
    L{end + 1} = '    components (ExternalAccess = observe)';
    L = [L, wrap_list(head, args, ');', 100)];
    L{end + 1} = '    end';
    L{end + 1} = '  end';
    if npc
        cargs = cellfun(@(p, e) sprintf('%s = %s', p, e), F.clamp.args(:, 1)', F.clamp.args(:, 2)', ...
            'UniformOutput', false);
        head = sprintf('      D(k) = bridges_ssc.cells.%s(', F.clamp.cell);
        L{end + 1} = '';
        L{end + 1} = sprintf('  for k = 1:%d', ncl);
        L{end + 1} = '    components (ExternalAccess = observe)';
        L = [L, wrap_list(head, cargs, ');', 100)];
        L{end + 1} = '    end';
        L{end + 1} = '  end';
    end
    L{end + 1} = '';
    L{end + 1} = sprintf('  for k = 1:%d', ndev);
    L{end + 1} = '    connections';
    L{end + 1} = '      connect(G(k), Q(k).g);';
    L{end + 1} = '    end';
    L{end + 1} = '  end';
    L{end + 1} = '';

    % ---- topology
    q = @(k, p) sprintf('Q(%d).%s', k, p);
    dd = @(k, p) sprintf('D(%d).%s', k, p);
    L{end + 1} = '  connections';
    if ttype
        b = 4*(0:legs - 1);
        L = [L, wrap_list('    connect(dcp, ', arrayfun(@(x) q(x + 1, pC), b, 'UniformOutput', false), ...
            ');   % Q1 of each leg', 100)];
        L = [L, wrap_list('    connect(np, ', arrayfun(@(x) q(x + 2, pC), b, 'UniformOutput', false), ...
            ');    % Q2 of each leg', 100)];
        L = [L, wrap_list('    connect(dcm, ', arrayfun(@(x) q(x + 4, pE), b, 'UniformOutput', false), ...
            ');   % Q4 of each leg', 100)];
        for l = 1:legs
            x = b(l);
            L{end + 1} = sprintf('    connect(%s, %s, %s, %s);   %% leg %s: Q%d, Q%d, Q%d', T.acn{l}, ...
                q(x + 1, pE), q(x + 3, pC), q(x + 4, pC), T.ac{l}, x + 1, x + 3, x + 4); %#ok<AGROW>
            L{end + 1} = sprintf('    connect(%s, %s);   %% common emitter of Q%d and Q%d', ...
                q(x + 2, pE), q(x + 3, pE), x + 2, x + 3); %#ok<AGROW>
        end
    elseif npc
        b = 4*(0:legs - 1);
        d = 2*(0:legs - 1);
        L = [L, wrap_list('    connect(dcp, ', arrayfun(@(x) q(x + 1, pC), b, 'UniformOutput', false), ...
            ');   % Q1 of each leg', 100)];
        L = [L, wrap_list('    connect(dcm, ', arrayfun(@(x) q(x + 4, pE), b, 'UniformOutput', false), ...
            ');   % Q4 of each leg', 100)];
        npn = reshape([arrayfun(@(x) dd(x + 1, 'A'), d, 'UniformOutput', false); ...
                       arrayfun(@(x) dd(x + 2, 'K'), d, 'UniformOutput', false)], 1, []);
        L = [L, wrap_list('    connect(np, ', npn, ');    % clamp diodes of each leg', 100)];
        for l = 1:legs
            x = b(l);
            y = d(l);
            L{end + 1} = sprintf('    connect(%s, %s, %s);   %% leg %s: Q%d, Q%d', T.acn{l}, ...
                q(x + 2, pE), q(x + 3, pC), T.ac{l}, x + 2, x + 3); %#ok<AGROW>
            L{end + 1} = sprintf('    connect(%s, %s, %s);   %% upper inner node of leg %s: Q%d, Q%d, D%d', ...
                q(x + 1, pE), q(x + 2, pC), dd(y + 1, 'K'), T.ac{l}, x + 1, x + 2, y + 1); %#ok<AGROW>
            L{end + 1} = sprintf('    connect(%s, %s, %s);   %% lower inner node of leg %s: Q%d, Q%d, D%d', ...
                q(x + 3, pE), q(x + 4, pC), dd(y + 2, 'A'), T.ac{l}, x + 3, x + 4, y + 2); %#ok<AGROW>
        end
    else
        b = 2*(0:legs - 1);
        L = [L, wrap_list('    connect(dcp, ', arrayfun(@(x) q(x + 1, pC), b, 'UniformOutput', false), ...
            ');   % upper devices', 100)];
        L = [L, wrap_list('    connect(dcm, ', arrayfun(@(x) q(x + 2, pE), b, 'UniformOutput', false), ...
            ');   % lower devices', 100)];
        for l = 1:legs
            x = b(l);
            L{end + 1} = sprintf('    connect(%s, %s, %s);   %% leg %s: Q%d, Q%d', T.acn{l}, ...
                q(x + 1, pE), q(x + 2, pC), T.ac{l}, x + 1, x + 2); %#ok<AGROW>
        end
    end
    outs = arrayfun(@(k) q(k, 'M'), 1:ndev, 'UniformOutput', false);
    if npc
        outs = [outs, arrayfun(@(k) dd(k, 'M'), 1:ncl, 'UniformOutput', false)];
    end
    L = [L, wrap_list('    connect([', outs, '], M);', 100, '; ')];
    L{end + 1} = '  end';
    L{end + 1} = 'end';
    txt = [strjoin(L, newline) newline];
end

function L = wrap_list(head, items, tail, width, sep)
%WRAP_LIST  head item1, item2, ... tail, wrapped at width with MATLAB continuations.
    if nargin < 5
        sep = ', ';
    end
    sepc   = strtrim(sep);                      % ',' or ';'
    indent = repmat(' ', 1, numel(head));
    L      = {};
    cur    = head;
    first  = true;                              % no item on the current line yet
    for k = 1:numel(items)
        piece = items{k};
        if k < numel(items)
            piece = [piece sepc]; %#ok<AGROW>
        end
        if ~first && numel(cur) + 1 + numel(piece) + 4 > width
            L{end + 1} = [cur ' ...']; %#ok<AGROW>
            cur   = indent;
            first = true;
        end
        if first
            cur   = [cur piece]; %#ok<AGROW>
            first = false;
        else
            cur = [cur ' ' piece]; %#ok<AGROW>
        end
    end
    L{end + 1} = [cur tail];
end

function L = mit_header()
    L = {
        '% MIT License'
        '%'
        '% Copyright (c) 2026 Davide Bagnara'
        '%'
        '% Permission is hereby granted, free of charge, to any person obtaining a copy'
        '% of this software and associated documentation files (the "Software"), to deal'
        '% in the Software without restriction, including without limitation the rights'
        '% to use, copy, modify, merge, publish, distribute, sublicense, and/or sell'
        '% copies of the Software, and to permit persons to whom the Software is'
        '% furnished to do so, subject to the following conditions:'
        '%'
        '% The above copyright notice and this permission notice shall be included in all'
        '% copies or substantial portions of the Software.'
        '%'
        '% THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR'
        '% IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,'
        '% FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE'
        '% AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER'
        '% LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,'
        '% OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE'
        '% SOFTWARE.'}';
end

function write_if_changed(file, txt)
    if exist(file, 'file') == 2 && strcmp(strrep(fileread(file), sprintf('\r\n'), newline), txt)
        return
    end
    fid = fopen(file, 'w');
    assert(fid > 0, 'update_semiconductors_bridges: cannot write %s', file);
    fwrite(fid, txt, 'char');
    fclose(fid);
    fprintf('written %s\n', file);
end

% ======================================================================================================
%  Simulink: the masked libraries
% ======================================================================================================
function build_library(here, T, Lv, F, ssc_src, pkg)
    name = bridge_name(T, Lv, F);
    lib  = name;
    blk  = [lib '/' name];
    file = fullfile(here, T.name, [lib '.slx']);
    legs = T.legs;
    npc  = strcmp(Lv.name, 'three_level_npc');
    ndev = Lv.nsw*legs;
    ncl  = Lv.ncl*legs;
    dc   = Lv.dc;
    P    = F.params;                % mask parameters: {variable, prompt, default, component parameter, unit}
    G    = F.groups;
    mfun = F.mfun;
    nsig = ndev*F.nout;
    if npc
        P    = [P; F.clamp.params];
        if ~isempty(F.clamp.params)
            G = [G; {'Clamp diodes', F.clamp.params(:, 1)'}];
        end
        mfun = F.clamp.mfun;
        nsig = nsig + ncl*F.clamp.nout;
    end
    ndc  = numel(dc);
    nac  = numel(T.ac);
    src  = fullfile(here, 'private', [mfun '.m']);
    assert(exist(src, 'file') == 2, 'update_semiconductors_bridges: %s not found', src);

    if bdIsLoaded(lib)
        close_system(lib, 0);
    end
    if exist(file, 'file') == 2
        delete(file);
        rehash;
    end
    new_system(lib, 'Library');
    hroot = 40 + 36*max(ndc + 1, nac + 1);
    add_block('built-in/SubSystem', blk, 'Position', [300 120 530 120 + hroot]);

    % ---- power stage: every parameter of the component from the mask
    hps = max(220, 60*max(ndc + 1, nac + 1));
    ps = add_block(ssc_src, [blk '/power_stage'], 'Position', [420 60 600 60 + hps]);
    for k = 1:size(P, 1)
        set_param(ps, P{k, 4}, P{k, 1}, [P{k, 4} '_unit'], P{k, 5});
    end
    ph_ps = get_param(ps, 'PortHandles');
    assert(numel(ph_ps.LConn) == ndc + 1 && numel(ph_ps.RConn) == nac + 1, ...
        'update_semiconductors_bridges: %s has %d left and %d right physical ports, %d and %d expected', ...
        name, numel(ph_ps.LConn), numel(ph_ps.RConn), ndc + 1, nac + 1);
    yG = port_y(ph_ps.LConn(end));
    yM = port_y(ph_ps.RConn(end));

    % ---- gates: bus -> vector -> physical signal (positions set after the port counts, which resize)
    hsel = max(60, 24*ndev);
    gin = add_block('built-in/Inport', [blk '/gate_commands'], 'Port', '1', ...
        'Position', [10 yG - 7 40 yG + 7]);
    bs  = add_block('simulink/Signal Routing/Bus Selector', [blk '/Bus Selector']);
    set_param(bs, 'OutputSignals', strjoin(gate_signals(T, Lv), ','));
    set_param(bs, 'Position', [120 yG - hsel/2 125 yG + hsel/2]);
    mux = add_block('built-in/Mux', [blk '/gates_mux'], 'Inputs', num2str(ndev), 'DisplayOption', 'bar');
    set_param(mux, 'Position', [220 yG - hsel/2 225 yG + hsel/2]);
    gps = add_block('nesl_utility/Simulink-PS Converter', [blk '/gates'], 'Position', [300 yG - 8 330 yG + 8]);
    set_param(gps, 'Unit', '1', 'FilteringAndDerivatives', 'provide');

    % ---- measurements: physical signal -> MATLAB Function -> bus m
    meas = add_block('nesl_utility/PS-Simulink Converter', [blk '/meas'], 'Position', [690 yM - 8 720 yM + 8]);
    set_param(meas, 'Unit', '1');
    mf = [blk '/' mfun];
    add_block('simulink/User-Defined Functions/MATLAB Function', mf, 'Position', [790 yM - 30 930 yM + 30]);
    cfg = get_param(mf, 'MATLABFunctionConfiguration');
    cfg.FunctionScript = fileread(src);
    chart = find(sfroot, '-isa', 'Stateflow.EMChart', 'Path', mf);
    assert(~isempty(chart), 'update_semiconductors_bridges: chart of %s not found', mf);
    chart = chart(1);
    ensure_data(chart, 'M', 'Input', 1, sprintf('[%d 1]', nsig));
    for k = 1:numel(F.mfun_params)
        ensure_data(chart, F.mfun_params{k}, 'Parameter', 0, '');
    end
    ensure_data(chart, 'm', 'Output', 1, sprintf('[%d 1]', nsig));
    keep = [{'M', 'm'}, F.mfun_params];
    alld = find(chart, '-isa', 'Stateflow.Data');
    for k = 1:numel(alld)
        if ~any(strcmp(alld(k).Name, keep))
            delete(alld(k));
        end
    end
    % Demux and Bus Creator: 21 px per element, room for the element name on each line
    hbc  = max(80, 21*nsig);
    ytop = yM - floor(hbc/2);
    dmx = add_block('built-in/Demux', [blk '/meas_demux'], 'Outputs', num2str(nsig), 'DisplayOption', 'bar');
    set_param(dmx, 'Position', [1000 ytop 1005 ytop + hbc]);
    bc  = add_block('simulink/Signal Routing/Bus Creator', [blk '/m_bus'], 'Inputs', num2str(nsig));
    set_param(bc, 'Position', [1260 ytop 1265 ytop + hbc]);
    mout = add_block('built-in/Outport', [blk '/m'], 'Port', '1', 'Position', [1350 yM - 7 1380 yM + 7]);

    % ---- connection ports: dc on the left, ac on the right (numbers over all the physical ports)
    cps_l = zeros(1, ndc);
    for k = 1:ndc
        y = port_y(ph_ps.LConn(k));
        cps_l(k) = add_block('nesl_utility/Connection Port', [blk '/' dc{k}], 'Side', 'Left', ...
            'Port', num2str(k), 'Position', [340 y - 7 370 y + 7]);
    end
    cps_r = zeros(1, nac);
    for k = 1:nac
        y = port_y(ph_ps.RConn(k));
        cps_r(k) = add_block('nesl_utility/Connection Port', [blk '/' T.ac{k}], 'Side', 'Right', ...
            'Port', num2str(ndc + k), 'Position', [660 y - 7 690 y + 7], 'Orientation', 'left');
    end

    % ---- lines
    ph_bs  = get_param(bs,   'PortHandles');
    ph_mux = get_param(mux,  'PortHandles');
    ph_g   = get_param(gps,  'PortHandles');
    ph_me  = get_param(meas, 'PortHandles');
    ph_mf  = get_param(mf,   'PortHandles');
    ph_dm  = get_param(dmx,  'PortHandles');
    ph_bc  = get_param(bc,   'PortHandles');
    add_line(blk, port1(gin, 'Outport'), ph_bs.Inport(1));
    for k = 1:ndev
        add_line(blk, ph_bs.Outport(k), ph_mux.Inport(k));
    end
    add_line(blk, ph_mux.Outport(1), ph_g.Inport(1));
    add_line(blk, ph_g.RConn(1), ph_ps.LConn(ndc + 1), 'autorouting', 'on');
    add_line(blk, ph_ps.RConn(nac + 1), ph_me.LConn(1), 'autorouting', 'on');
    add_line(blk, ph_me.Outport(1), ph_mf.Inport(1));
    add_line(blk, ph_mf.Outport(1), ph_dm.Inport(1));
    names = {};
    for k = 1:ndev
        names = [names, F.sigs(k)]; %#ok<AGROW>
    end
    for k = 1:ncl
        names = [names, F.clamp.sigs(k)]; %#ok<AGROW>
    end
    assert(numel(names) == nsig, 'update_semiconductors_bridges: %d bus element names for %d measurements', ...
        numel(names), nsig);
    for j = 1:nsig
        h = add_line(blk, ph_dm.Outport(j), ph_bc.Inport(j));
        set_param(h, 'Name', names{j});
    end
    h = add_line(blk, ph_bc.Outport(1), port1(mout, 'Inport'));
    set_param(h, 'Name', 'm');
    for k = 1:ndc
        add_line(blk, conn_port(cps_l(k)), ph_ps.LConn(k), 'autorouting', 'on');
    end
    for k = 1:nac
        add_line(blk, conn_port(cps_r(k)), ph_ps.RConn(k), 'autorouting', 'on');
    end

    % ---- mask
    mk = Simulink.Mask.create(blk);
    mk.Type = name;
    if Lv.nsw == 2
        mod_txt = 'two-level';
    else
        mod_txt = 'three-level';
    end
    if npc
        cl_txt = [' ' F.clamp.description];
    else
        cl_txt = '';
    end
    mk.Description = sprintf(['%s, %s, %s devices. %s%s Ports: gate_commands (bus from the %s PWM modulators ' ...
        'of masked_models/modulators), m (measurement bus), left dc terminals %s, right ac terminals %s. ' ...
        'Device numbering: see %s/README.md. Inside: the Simscape language component %s.%s (all the cells ' ...
        'of the bridge, library/foundation/pwr_electronics/+%s) and the MATLAB Function %s (measurements, ' ...
        'source private/%s.m), built by update_semiconductors_bridges.m.'], ...
        [upper(T.title(1)) T.title(2:end)], Lv.title, F.short, F.description, cl_txt, mod_txt, strjoin(dc, ' / '), ...
        strjoin(T.ac, ' / '), T.name, pkg, name, pkg, mfun, mfun);
    mk.Help = sprintf(['web(''https://github.com/pwr-control/library/blob/dev/library/masked_models/' ...
        'semiconductors_bridges/%s/README.md'', ''-browser'')'], T.name);
    icon = ['disp(sprintf(''' T.title '\n' Lv.icon '\n' F.short '''))' newline ...
            'port_label(''input'', 1, ''gate_commands'')' newline ...
            'port_label(''output'', 1, ''m'')' newline];
    for k = 1:ndc
        icon = [icon sprintf('port_label(''LConn'', %d, ''%s'')\n', k, dc{k})]; %#ok<AGROW>
    end
    for k = 1:nac
        icon = [icon sprintf('port_label(''RConn'', %d, ''%s'')\n', k, T.ac{k})]; %#ok<AGROW>
    end
    mk.Display = icon;
    gname = cell(1, size(G, 1));
    for g = 1:size(G, 1)
        if g == 1
            gname{g} = 'ParameterGroupVar';
        else
            gname{g} = sprintf('ParameterGroupVar%d', g - 1);
        end
        ctrl = mk.getDialogControl(gname{g});
        if isempty(ctrl)
            ctrl = mk.addDialogControl('group', gname{g});
        end
        ctrl.Prompt = G{g, 1};
    end
    for k = 1:size(P, 1)
        g = find(cellfun(@(c) any(strcmp(c, P{k, 1})), G(:, 2)), 1);
        assert(~isempty(g), 'update_semiconductors_bridges: mask parameter %s in no group', P{k, 1});
        mk.addParameter('Type', 'edit', 'Name', P{k, 1}, 'Prompt', P{k, 2}, ...
            'Value', P{k, 3}, 'Container', gname{g});
    end

    save_system(lib, file);
    close_system(lib, 0);
    fprintf('%-52s %3d devices, %3d bus elements -> %s\n', name, ndev + ncl, nsig, file);
end

% ------------------------------------------------------------------------------------------------------
function ensure_data(chart, name, scope, port, sz)
%ENSURE_DATA  Data object "name" of the MATLAB Function chart with the given scope, port number and size.
    d = find(chart, '-isa', 'Stateflow.Data', 'Name', name);
    if isempty(d)
        d = Stateflow.Data(chart);
        d.Name = name;
    else
        d = d(1);
    end
    d.Scope = scope;
    if port > 0
        d.Port = port;
    end
    if ~isempty(sz)
        d.Props.Array.Size = sz;
    end
end

function y = port_y(h)
    p = get_param(h, 'Position');
    y = p(2);
end

function h = port1(blk_h, kind)
    ph = get_param(blk_h, 'PortHandles');
    h = ph.(kind)(1);
end

function h = conn_port(blk_h)
%CONN_PORT  The single physical port of a Connection Port block.
    ph = get_param(blk_h, 'PortHandles');
    hs = [ph.LConn(:); ph.RConn(:)];
    assert(numel(hs) == 1, 'update_semiconductors_bridges: Connection Port block with %d physical ports', numel(hs));
    h = hs(1);
end
