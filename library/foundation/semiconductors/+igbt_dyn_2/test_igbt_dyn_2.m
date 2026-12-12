function [nfail, res] = test_igbt_dyn_2(tol, h, lib, nl, vs)
%TEST_IGBT_DYN_2  Simscape check of igbt_dyn_2.igbt_dyn_2 against check_igbt_dyn_2.py.
%
%   nfail = igbt_dyn_2.test_igbt_dyn_2        (library/foundation/semiconductors on the path, any folder)
%   nfail = igbt_dyn_2.test_igbt_dyn_2(tol)   relative tolerance, default 2e-3
%   nfail = igbt_dyn_2.test_igbt_dyn_2([], h) the same cases with a fixed step h [s]: 10e-9, 100e-9 or
%                                     250e-9. Simscape local solver, backward Euler, fixed cost with 5
%                                     nonlinear iterations, as in the benches of this library. Default
%                                     tolerance 1e-2 (see below)
%   nfail = igbt_dyn_2.test_igbt_dyn_2([], h, true)  the same cases with the blocks copied from the
%                                     libraries igbt_dyn_2_lib.slx and diode_rr_lib.slx, as in a model
%                                     that uses them: it checks the library that ssc_build wrote (h
%                                     empty or 0 for the variable step)
%   nfail = igbt_dyn_2.test_igbt_dyn_2([], h, lib, nl)  nl nonlinear iterations instead of 5; 0 for
%                                     iterations to convergence (fixed cost off)
%   nfail = igbt_dyn_2.test_igbt_dyn_2([], [], lib, [], vs)  variable step with other settings, to see
%                                     what they cost: vs = {relative tolerance, maximum step} as text,
%                                     for instance {'1e-4', 'auto'}; default {'1e-6', '2e-9'}. The
%                                     reference values are the same, so some checks may fail
%   [nfail, res] = igbt_dyn_2.test_igbt_dyn_2(...) also returns what was read from the log of each
%                                     case, for a plot or a closer look: res.off_low.t, .vce, .ic,
%                                     .vge (at the terminals), .vgi (at the chip), .ig, .itl, .qg,
%                                     .qc, .iD, .vD (diode), .M (output of the block), .m (times,
%                                     energies and charges of the case)
%
%   The circuit is the double pulse test of the datasheets with the load as an ideal current source,
%   built in memory with Simscape Component blocks on the source files (no ssc_build needed, nothing
%   is saved). The device is the default of the block, Mitsubishi CM1000HG-130XA at 25 degC, at the
%   point of its datasheet: VCC = 3600 V, I0 = 1000 A, Ls = 150 nH, driver +-15 V through RG(off) =
%   39 Ohm or RG(on) = 4.3 Ohm; the diode is diode_rr.diode_rr with the set of the diode of the module.
%   The run starts from the steady state (IGBT on with I0, or diode conducting I0), the command steps
%   at 1 us and the run ends at 22 us. Four cases:
%     off_low   turn-off, IGBT on the low side:
%                 VCC+ - Ls - P ; load current I0 from P to C ; diode from C (anode) to P (cathode) ;
%                 IGBT from C to E ; E on the reference with VCC-
%     on_low    turn-on, the same circuit
%     off_high  turn-off, IGBT on the high side, emitter floating between two inductances:
%                 VCC+ - Lc - C ; IGBT from C to E ; E - Le - X ; load current I0 from X to the
%                 reference ; diode from the reference (anode) to X (cathode) ; Lc = 2/3 Ls, Le = 1/3 Ls
%     on_high   turn-on, the same circuit
%   Driver, in every case: Step -> Simulink-PS Converter -> Controlled Voltage Source, whose + goes
%   through the resistor RG to G and whose - goes to E. The output M goes to the workspace.
%   The voltages and currents of the device are the same on the two sides: the cases on the high side
%   are compared with the same values.
%
%   Checked in each case, against the values printed by check_igbt_dyn_2.py (part H):
%   - the steady state at the start: collector current, vce, tail state (turn-off: VCEsat at I0), or
%     leakage current, vce and diode voltage (turn-on);
%   - times and energies with the definitions of the datasheet (IEC 60747-9; levels of VGE referred to
%     0 V): td(off), tf, Eoff(10 %), Eoff, peak of vce; td(on), tr, Eon(10 %), Eon, peak of ic, and of
%     the diode Irr, Qrr(10 %), Qrr, trr, Erec(10 %), Erec;
%   - the heat of the run, integral of M(7), and that M(7) is never negative;
%   - the charge of the gate: the change of qg over the run, and that the integral of the gate current
%     is that change (with a fixed step: the sum of ig*h, to rounding);
%   - the output M against the log: M(1:4) = ic, vce, vge at the chip, ig.
%   One line per check is printed; the function returns the number of failed checks.
%
%   Variable step: daessc, relative tolerance 1e-6, maximum step 2 ns; the reference is a run of the
%   check script with a fourth-order method and a step of 2 ns.
%   Fixed step: the reference is backward Euler with the same step and iterations to convergence. With
%   5 iterations at fixed cost the values are the same within 1e-4, but for the one step at which the
%   diode snaps off: at 100 ns Irr comes out 0.5 % high and trr 0.3 % short (with 10 iterations, or to
%   convergence, they are the reference to 5 digits). Hence the default tolerance of 1e-2 with a fixed
%   step. Do not go beyond 250 ns with a fixed cost: at 500 ns the turn-on does not converge in 5
%   iterations and the run diverges.

    if nargin < 5 || isempty(vs)
        vs = {'1e-6', '2e-9'};        % variable step: relative tolerance, maximum step [s]
    end
    if nargin < 4 || isempty(nl)
        nl = 5;
    end
    if nargin < 3 || isempty(lib)
        lib = false;                  % false: Simscape Component blocks on the source files
    end
    if nargin < 2 || isempty(h)
        h = 0;                        % 0: variable step
    end
    if nargin < 1 || isempty(tol)
        if h > 0
            tol = 1e-2;
        else
            tol = 2e-3;
        end
    end
    % check_igbt_dyn_2.py, part H (us, J, V, A, uC): variable step, and backward Euler at 10, 100, 250 ns
    ref.off.var = struct('td_off', 7.4918, 'tf', 0.559839, 'Eoff10', 5.32383, 'Eoff', 5.87854, 'Vpk', 3873.39, ...
        'Eheat', 6.29401, 'dqg', -9.27662, 'ic0', 1000, 'vce0', 2.58884, 'itl0', 72.5437);
    ref.off.be10 = struct('td_off', 7.48955, 'tf', 0.56458, 'Eoff10', 5.32184, 'Eoff', 5.87714, 'Vpk', 3870.57, ...
        'Eheat', 6.29157, 'dqg', -9.27703);
    ref.off.be100 = struct('td_off', 7.47058, 'tf', 0.609167, 'Eoff10', 5.30345, 'Eoff', 5.85271, 'Vpk', 3845.99, ...
        'Eheat', 6.26974, 'dqg', -9.28072);
    ref.off.be250 = struct('td_off', 7.44949, 'tf', 0.676047, 'Eoff10', 5.28903, 'Eoff', 5.82901, 'Vpk', 3810.45, ...
        'Eheat', 6.25023, 'dqg', -9.28695);
    ref.on.var = struct('td_on', 0.850264, 'tr', 0.401271, 'Eon10', 8.95343, 'Eon', 9.13484, 'Ipk', 2141.63, ...
        'Irr', 1141.63, 'Qrr10', 2007.15, 'Qrr', 2153.2, 'trr', 2.94186, 'Erec10', 3.838, 'Erec', 4.36372, ...
        'Eheat', 9.23221, 'dqg', 11.3556, 'ic0', 0.00367911, 'vce0', 3602.39, 'vD0', 2.39401);
    ref.on.be10 = struct('td_on', 0.853899, 'tr', 0.403992, 'Eon10', 8.96207, 'Eon', 9.14339, 'Ipk', 2118.31, ...
        'Irr', 1118.31, 'Qrr10', 2010.5, 'Qrr', 2156.89, 'trr', 2.93983, 'Erec10', 3.85127, 'Erec', 4.37825, ...
        'Eheat', 9.24103, 'dqg', 11.3556);
    ref.on.be100 = struct('td_on', 0.884802, 'tr', 0.428892, 'Eon10', 9.03157, 'Eon', 9.21368, 'Ipk', 2043.76, ...
        'Irr', 1043.76, 'Qrr10', 1997.03, 'Qrr', 2146.98, 'trr', 3.10119, 'Erec10', 3.81328, 'Erec', 4.35313, ...
        'Eheat', 9.31544, 'dqg', 11.3554);
    ref.on.be250 = struct('td_on', 0.925944, 'tr', 0.47496, 'Eon10', 9.0942, 'Eon', 9.27876, 'Ipk', 1975.67, ...
        'Irr', 975.668, 'Qrr10', 1967.05, 'Qrr', 2122.76, 'trr', 3.27322, 'Erec10', 3.77465, 'Erec', 4.33529, ...
        'Eheat', 9.39816, 'dqg', 11.3551);
    if h > 0
        tag = sprintf('be%d', round(h*1e9));
        assert(isfield(ref.off, tag), 'test_igbt_dyn_2: no reference values for a step of %g ns (10, 100 or 250 ns)', h*1e9);
        if nl > 0
            fprintf('\ntest_igbt_dyn_2: local solver, backward Euler, step %g ns, fixed cost, %d iterations (MATLAB %s)\n', ...
                h*1e9, nl, version);
        else
            fprintf('\ntest_igbt_dyn_2: local solver, backward Euler, step %g ns, iterations to convergence (MATLAB %s)\n', ...
                h*1e9, version);
        end
    else
        tag = 'var';
        if strcmp(vs{2}, 'auto')
            fprintf('\ntest_igbt_dyn_2: daessc, RelTol %s, step left to the solver (MATLAB %s)\n', vs{1}, version);
        else
            fprintf('\ntest_igbt_dyn_2: daessc, RelTol %s, maximum step %s s (MATLAB %s)\n', vs{1}, vs{2}, version);
        end
    end
    libs = {'igbt_dyn_2_lib', 'diode_rr_lib'};
    if lib
        for k = 1:numel(libs)
            was_loaded = bdIsLoaded(libs{k});
            try
                load_system(libs{k});
            catch ME
                error(['test_igbt_dyn_2: cannot load %s.slx (%s); build it with ssc_build in ' ...
                    'library/foundation/semiconductors and put that folder on the MATLAB path'], libs{k}, ME.message);
            end
            if ~was_loaded
                close_lib{k} = onCleanup(@() close_system(libs{k}, 0)); %#ok<AGROW,NASGU>
            end
            fprintf('blocks copied from the library %s\n', get_param(libs{k}, 'FileName'));
        end
    end

    base = struct('VCC', 3600, 'I0', 1000, 'Ls', 150e-9, 'Von', 15, 'Voff', -15, 't_sw', 1e-6, 'Tend', 22e-6, ...
                  'RGoff', 39, 'RGon', 4.3, 'h', h, 'nl', nl, 'lib', lib);
    base.vs = vs;
    nfail = 0;
    res = struct();
    cases = {'off', 'low'; 'on', 'low'; 'off', 'high'; 'on', 'high'};
    for n = 1:size(cases, 1)
        c = base;
        c.kind = cases{n, 1};
        c.side = cases{n, 2};
        name = [c.kind '_' c.side];
        x = ref.(c.kind).(tag);
        x0 = ref.(c.kind).var;                    % the steady state at the start does not depend on the step
        if strcmp(c.side, 'low')
            fprintf('%s: turn-%s, emitter on the reference\n', name, c.kind);
        else
            fprintf('%s: turn-%s, emitter floating between Lc and Le\n', name, c.kind);
        end
        try
            r = run_dpt(c);
            if strcmp(c.kind, 'off')
                m = m_off(r, c);
                nfail = nfail + chk('collector current at the start [A]', r.ic(1), x0.ic0, tol*x0.ic0);
                nfail = nfail + chk('vce at the start: VCEsat at I0 [V]', r.vce(1), x0.vce0, tol*x0.vce0);
                nfail = nfail + chk('tail state at the start [A]', r.itl(1), x0.itl0, tol*x0.itl0);
                nfail = nfail + chk('td(off) [us]', m.td_off, x.td_off, tol*x.td_off);
                nfail = nfail + chk('tf [us]', m.tf, x.tf, tol*x.tf);
                nfail = nfail + chk('Eoff(10 %) [J]', m.Eoff10, x.Eoff10, tol*x.Eoff10);
                nfail = nfail + chk('Eoff [J]', m.Eoff, x.Eoff, tol*x.Eoff);
                nfail = nfail + chk('peak of vce [V]', m.Vpk, x.Vpk, tol*x.Vpk);
            else
                m = m_on(r, c);
                nfail = nfail + chk('collector current at the start: leakage [mA]', 1e3*r.ic(1), 1e3*x0.ic0, tol*1e3*x0.ic0);
                nfail = nfail + chk('vce at the start [V]', r.vce(1), x0.vce0, tol*x0.vce0);
                nfail = nfail + chk('diode voltage at the start, I0 [V]', r.vD(1), x0.vD0, tol*x0.vD0);
                nfail = nfail + chk('td(on) [us]', m.td_on, x.td_on, tol*x.td_on);
                nfail = nfail + chk('tr [us]', m.tr, x.tr, tol*x.tr);
                nfail = nfail + chk('Eon(10 %) [J]', m.Eon10, x.Eon10, tol*x.Eon10);
                nfail = nfail + chk('Eon [J]', m.Eon, x.Eon, tol*x.Eon);
                nfail = nfail + chk('peak of ic [A]', m.Ipk, x.Ipk, tol*x.Ipk);
                nfail = nfail + chk('diode: Irr [A]', m.Irr, x.Irr, tol*x.Irr);
                nfail = nfail + chk('diode: Qrr(10 %) [uC]', m.Qrr10, x.Qrr10, tol*x.Qrr10);
                nfail = nfail + chk('diode: Qrr [uC]', m.Qrr, x.Qrr, tol*x.Qrr);
                nfail = nfail + chk('diode: trr [us]', m.trr, x.trr, tol*x.trr);
                nfail = nfail + chk('diode: Erec(10 %) [J]', m.Erec10, x.Erec10, tol*x.Erec10);
                nfail = nfail + chk('diode: Erec [J]', m.Erec, x.Erec, tol*x.Erec);
            end
            nfail = nfail + chk('heat of the run, integral of M(7) [J]', m.Eheat, x.Eheat, tol*x.Eheat);
            nfail = nfail + chk('smallest dissipated power M(7) [W]: not negative', min(min(r.M(:, 7)), 0), 0, 1e-6);
            dqg = (r.qg(end) - r.qg(1))*1e6;
            nfail = nfail + chk('change of the gate charge qg [uC]', dqg, x.dqg, tol*abs(x.dqg));
            if h > 0
                nfail = nfail + chk('sum of ig*h less the change of qg [uC]', sum(r.ig(2:end))*h*1e6 - dqg, 0, 1e-6);
            else
                nfail = nfail + chk('integral of ig less the change of qg [uC]', trapz(r.t, r.ig)*1e6 - dqg, 0, 1e-3);
            end
            scale = max(abs([r.ic r.vce r.vgi r.ig]), [], 1);
            nfail = nfail + chk('M(1:4) against the log: ic, vce, vge, ig', max(max(abs(r.M(:, 1:4) - [r.ic r.vce r.vgi r.ig])./scale)), 0, 1e-9);
            r.m = m;
            res.(name) = r;
        catch ME
            nfail = nfail + failed(ME);
        end
    end
    if nfail == 0
        fprintf('test_igbt_dyn_2: all checks passed\n');
    else
        fprintf('test_igbt_dyn_2: %d checks FAILED\n', nfail);
    end
end

% ================================================================================= the test circuit
function r = run_dpt(c)
%RUN_DPT  Double pulse test (see the header): model in memory, run, log.
    mdl = 'test_igbt_dyn_2_mdl';
    if bdIsLoaded(mdl), close_system(mdl, 0); end
    new_system(mdl);
    cleanup = onCleanup(@() close_system(mdl, 0)); %#ok<NASGU>
    fl = 'fl_lib/Electrical/Electrical ';
    load_system('fl_lib');
    load_system('nesl_utility');
    sc = add_block('nesl_utility/Solver Configuration', [mdl '/solver'], 'Position', [40 300 80 330]);
    set_param(sc, 'DoDC', 'on');                  % start from the steady state
    if c.h > 0
        set_param(sc, 'UseLocalSolver', 'on', 'LocalSolverChoice', 'NE_BACKWARD_EULER_ADVANCER', ...
            'LocalSolverSampleTime', num2str(c.h, 17));
        if c.nl > 0
            set_param(sc, 'DoFixedCost', 'on', 'MaxNonlinIter', num2str(c.nl));
        else
            set_param(sc, 'DoFixedCost', 'off');
        end
    end
    gnd = add_block([fl 'Elements/Electrical Reference'], [mdl '/ground'], 'Position', [120 380 140 400]);
    hg = pconn(gnd);
    add_line(mdl, pconn(sc), hg, 'autorouting', 'on');

    V = add_block([fl 'Sources/DC Voltage Source'], [mdl '/VCC'], 'v0', num2str(c.VCC, 17), 'Position', [100 150 140 190]);
    pV = get_param(V, 'PortHandles');             % + on the left connection
    I = add_block([fl 'Sources/DC Current Source'], [mdl '/Iload'], 'i0', num2str(c.I0, 17), 'Position', [300 20 340 60]);
    pI = get_param(I, 'PortHandles');             % the current leaves the block from its left connection
    % diode of the module CM1000HG-130XA as a diode_rr (Lauritzen-Ma), 25 degC
    tau = 4.250e-6;
    TM = 3.198e-6;
    component_block([mdl '/D'], 'diode_rr.diode_rr', [300 100 360 130], ...
        {'Is', num2str(2.8e-11*(tau + TM)/tau, 17), 'N', '2', 'Vt', '25.7e-3', 'tau', num2str(tau, 17), 'TM', num2str(TM, 17), ...
         'Rs', '0.79e-3', 'Rr', '1e12', 'Cj0', '40e-9', 'Vjp', '0.7', 'mg', '0.5'}, c.lib);
    pD = get_param([mdl '/D'], 'PortHandles');    % anode on the left connection
    component_block([mdl '/Q'], 'igbt_dyn_2.igbt_dyn_2', [420 180 500 260], {}, c.lib);
    [hG, hC, hE, hM] = igbt_ports([mdl '/Q']);

    % driver: Step -> Simulink-PS Converter -> Controlled Voltage Source -> RG -> G, source - on E
    if strcmp(c.kind, 'off')
        v0 = c.Von;  v1 = c.Voff; RG = c.RGoff;
    else
        v0 = c.Voff; v1 = c.Von;  RG = c.RGon;
    end
    add_block('simulink/Sources/Step', [mdl '/cmd'], 'Time', num2str(c.t_sw, 17), 'Before', num2str(v0), ...
        'After', num2str(v1), 'SampleTime', '0', 'Position', [40 500 70 530]);
    s2p = add_block('nesl_utility/Simulink-PS Converter', [mdl '/cmd_ps'], 'Unit', 'V', 'Position', [120 505 150 525]);
    p2 = get_param(s2p, 'PortHandles');
    add_line(mdl, 'cmd/1', 'cmd_ps/1', 'autorouting', 'on');
    cvs = add_block([fl 'Sources/Controlled Voltage Source'], [mdl '/Vdrv'], 'Position', [200 480 240 540]);
    [hpos, hneg] = cvs_ports(cvs, mdl, p2.RConn(1));
    Rg = add_block([fl 'Elements/Resistor'], [mdl '/RG'], 'R', num2str(RG, 17), 'Position', [300 480 340 500]);
    pR = get_param(Rg, 'PortHandles');
    add_line(mdl, hpos, pR.LConn(1), 'autorouting', 'on');
    add_line(mdl, pR.RConn(1), hG, 'autorouting', 'on');
    add_line(mdl, hneg, hE, 'autorouting', 'on');

    if strcmp(c.side, 'low')
        L = add_block([fl 'Elements/Inductor'], [mdl '/Ls'], 'l', num2str(c.Ls, 17), 'Position', [200 100 240 120]);
        pL = get_param(L, 'PortHandles');
        add_line(mdl, pV.LConn(1), pL.LConn(1), 'autorouting', 'on');     % VCC+ - Ls
        add_line(mdl, pV.RConn(1), hg, 'autorouting', 'on');              % VCC- on the reference
        add_line(mdl, pL.RConn(1), pI.RConn(1), 'autorouting', 'on');     % P - load
        add_line(mdl, pI.LConn(1), hC, 'autorouting', 'on');              % load - C
        add_line(mdl, pD.LConn(1), hC, 'autorouting', 'on');              % anode on C
        add_line(mdl, pD.RConn(1), pL.RConn(1), 'autorouting', 'on');     % cathode on P
        add_line(mdl, hE, hg, 'autorouting', 'on');                       % E on the reference
    else
        Lc = add_block([fl 'Elements/Inductor'], [mdl '/Lc'], 'l', num2str(c.Ls*2/3, 17), 'Position', [200 100 240 120]);
        pLc = get_param(Lc, 'PortHandles');
        Le = add_block([fl 'Elements/Inductor'], [mdl '/Le'], 'l', num2str(c.Ls/3, 17), 'Position', [440 300 480 320]);
        pLe = get_param(Le, 'PortHandles');
        add_line(mdl, pV.LConn(1), pLc.LConn(1), 'autorouting', 'on');    % VCC+ - Lc
        add_line(mdl, pV.RConn(1), hg, 'autorouting', 'on');              % VCC- on the reference
        add_line(mdl, pLc.RConn(1), hC, 'autorouting', 'on');             % Lc - C
        add_line(mdl, hE, pLe.LConn(1), 'autorouting', 'on');             % E - Le
        add_line(mdl, pLe.RConn(1), pI.RConn(1), 'autorouting', 'on');    % X - load
        add_line(mdl, pI.LConn(1), hg, 'autorouting', 'on');              % load - reference
        add_line(mdl, pD.LConn(1), hg, 'autorouting', 'on');              % anode on the reference
        add_line(mdl, pD.RConn(1), pLe.RConn(1), 'autorouting', 'on');    % cathode on X
    end

    % output M to the workspace
    p2s = add_block('nesl_utility/PS-Simulink Converter', [mdl '/M_ps'], 'Position', [600 30 630 50]);
    p3 = get_param(p2s, 'PortHandles');
    add_block('simulink/Sinks/To Workspace', [mdl '/M'], 'VariableName', 'M', 'SaveFormat', 'Array', ...
        'Position', [700 30 760 50]);
    add_line(mdl, hM, p3.LConn(1), 'autorouting', 'on');
    add_line(mdl, 'M_ps/1', 'M/1', 'autorouting', 'on');

    % first guess of the steady state at the start (targets with low priority)
    if strcmp(c.kind, 'off')
        target([mdl '/Q'], 'vge', num2str(c.Von));
        target([mdl '/Q'], 'vce', '3');
        target([mdl '/Q'], 'itl', num2str(0.073*c.I0));
        target([mdl '/D'], 'vj', num2str(-c.VCC));
        target([mdl '/D'], 'qE', '0');
        target([mdl '/D'], 'qM', '0');
    else
        target([mdl '/Q'], 'vge', num2str(c.Voff));
        target([mdl '/Q'], 'vce', num2str(c.VCC));
        target([mdl '/Q'], 'itl', '0');
        target([mdl '/D'], 'vj', '0.9');
        target([mdl '/D'], 'qE', num2str((tau + TM)*c.I0, 17));
        target([mdl '/D'], 'qM', num2str(tau*c.I0, 17));
    end

    if c.h > 0
        set_param(mdl, 'StopTime', num2str(c.Tend, 17), 'SolverType', 'Fixed-step', ...
            'Solver', 'FixedStepDiscrete', 'FixedStep', num2str(c.h, 17));
    else
        set_param(mdl, 'StopTime', num2str(c.Tend, 17), 'Solver', 'daessc', 'RelTol', c.vs{1}, 'MaxStep', c.vs{2});
    end
    set_param(mdl, 'SimscapeLogType', 'all', 'SimscapeLogName', 'simlog', 'SimscapeLogLimitData', 'off');
    set_param(mdl, 'MinStepSizeMsg', 'error', 'MaxConsecutiveMinStep', '20');
    out = sim(mdl, 'ReturnWorkspaceOutputs', 'on', 'TimeOut', 900);
    q = out.simlog.Q;
    d = out.simlog.D;
    Rgi = str2double(get_param([mdl '/Q'], 'Rg'));            % internal gate resistance [Ohm]
    r.t   = q.vce.series.time;
    r.vce = q.vce.series.values('V');
    r.vgi = q.vge.series.values('V');             % at the chip
    r.ig  = q.ig.series.values('A');
    r.ic  = q.ic.series.values('A');
    r.itl = q.itl.series.values('A');
    r.qg  = q.qg.series.values('C');
    r.qc  = q.qc.series.values('C');
    r.vge = r.vgi + Rgi*r.ig;                     % at the terminals
    r.iD  = d.i.series.values('A');
    r.vD  = d.v.series.values('V');
    r.M   = squeeze(out.M);
    if size(r.M, 2) ~= 7
        r.M = r.M.';
    end
    assert(size(r.M, 1) == numel(r.t), 'test_igbt_dyn_2: the output M has %d samples, the log %d', size(r.M, 1), numel(r.t));
end

function target(blk, var, expr)
%TARGET  Initial target with low priority: a first guess for the steady state.
    set_param(blk, [var '_specify'], 'on', var, expr, [var '_priority'], 'Low');
end

function component_block(blk, comp, pos, par, lib)
%COMPONENT_BLOCK  Block of the component comp with the parameters par: a Simscape Component block on
%   its source file or, with lib, a copy of its block of <package>_lib.slx.
    if lib
        add_block(lib_block(comp), blk, 'Position', pos);
    else
        src = library_block('nesl_utility', '^Simscape\s+Component$');
        add_block(src, blk, 'Position', pos);
        try
            set_param(blk, 'ComponentPath', comp);
        catch
            try
                set_param(blk, 'SourceFile', comp);
            catch ME
                error('test_igbt_dyn_2: cannot load %s (%s); put library/foundation/semiconductors on the MATLAB path', ...
                    comp, ME.message);
            end
        end
    end
    for k = 1:2:numel(par)
        set_param(blk, par{k}, par{k + 1});
    end
end

function src = lib_block(comp)
%LIB_BLOCK  Path of the block of <package>_lib.slx made from the component comp = package.name. It is
%   found by its source file, because the names of the blocks are the titles of the components.
    lib = [strtok(comp, '.') '_lib'];
    b = find_system(lib, 'SearchDepth', 1, 'Type', 'block');
    k = false(size(b));
    for j = 1:numel(b)
        for name = {'SourceFile', 'ComponentPath'}
            try
                k(j) = k(j) || strcmp(get_param(b{j}, name{1}), comp);
            catch
                % a block without that parameter
            end
        end
    end
    assert(nnz(k) == 1, 'test_igbt_dyn_2: %s.slx has %d blocks of %s, 1 expected; build it again (ssc_build %s)', ...
        lib, nnz(k), comp, strtok(comp, '.'));
    src = b{k};
end

function [hG, hC, hE, hM] = igbt_ports(blk)
%IGBT_PORTS  Port handles by side: G left, C top, E bottom, M right.
    ph = get_param(blk, 'PortHandles');
    hs = [ph.LConn(:); ph.RConn(:)];
    assert(numel(hs) == 4, 'test_igbt_dyn_2: %s has %d physical ports, 4 expected', blk, numel(hs));
    xy = zeros(4, 2);
    for k = 1:4
        xy(k, :) = get_param(hs(k), 'Position');
    end
    [~, kl] = min(xy(:, 1));
    [~, kr] = max(xy(:, 1));
    [~, kt] = min(xy(:, 2));
    [~, kb] = max(xy(:, 2));
    assert(numel(unique([kl kr kt kb])) == 4, 'test_igbt_dyn_2: the ports of %s are not one per side', blk);
    hG = hs(kl);
    hM = hs(kr);
    hC = hs(kt);
    hE = hs(kb);
end

function [hpos, hneg] = cvs_ports(cvs, mdl, hsig)
%CVS_PORTS  Electrical ports of a Controlled Voltage Source, after connecting its physical signal
%   input to hsig. The block has + on its left connection and two right connections, the signal input
%   and -: the input is the one that accepts the line from the converter.
    ph = get_param(cvs, 'PortHandles');
    hs = [ph.LConn(:); ph.RConn(:)];
    hps = [];
    for k = 1:numel(hs)
        try
            add_line(mdl, hsig, hs(k), 'autorouting', 'on');
            hps = hs(k);
            break
        catch
            % an electrical port
        end
    end
    assert(~isempty(hps), 'test_igbt_dyn_2: no signal input found on the Controlled Voltage Source');
    rest = hs(hs ~= hps);
    assert(numel(rest) == 2, 'test_igbt_dyn_2: Controlled Voltage Source with %d electrical ports', numel(rest));
    hpos = rest(1);
    hneg = rest(2);
end

function h = pconn(blk)
%PCONN  First physical port of a block (one-port blocks: Solver Configuration, Reference).
    ph = get_param(blk, 'PortHandles');
    h = [ph.LConn, ph.RConn];
    h = h(1);
end

function src = library_block(lib, name_regexp)
%LIBRARY_BLOCK  Path of the block of lib whose name matches name_regexp (names of nesl_utility have line breaks).
    load_system(lib);
    b = find_system(lib, 'Regexp', 'on', 'Name', name_regexp);
    b = b(~strcmp(b, lib));
    assert(~isempty(b), 'test_igbt_dyn_2: no block matching %s in %s', name_regexp, lib);
    src = b{1};
end

% ========================================================== definitions of the datasheet (IEC 60747-9)
function tc = cross(t, y, level, dir, after)
%CROSS  First instant after `after` at which y crosses level upwards (dir > 0) or downwards.
    if nargin < 5, after = -Inf; end
    tc = NaN;
    if isnan(after), return, end
    k0 = find(t >= after, 1);
    if isempty(k0), return, end
    s = sign(y(k0:end) - level);
    if dir > 0
        k = find(s(1:end-1) < 0 & s(2:end) >= 0, 1);
    else
        k = find(s(1:end-1) > 0 & s(2:end) <= 0, 1);
    end
    if isempty(k), return, end
    k = k + k0 - 1;
    tc = t(k) + (level - y(k))*(t(k+1) - t(k))/(y(k+1) - y(k));
end

function e = integ(t, y, t1, t2)
%INTEG  Trapezoidal integral of y between t1 and t2, with the end points interpolated.
    e = NaN;
    if ~(isfinite(t1) && isfinite(t2)), return, end
    [tu, iu] = unique(t, 'last');
    yu = y(iu);
    m = tu > t1 & tu < t2;
    tt = [t1; tu(m); t2];
    yy = [interp1(tu, yu, t1); yu(m); interp1(tu, yu, t2)];
    e = trapz(tt, yy);
end

function m = m_off(r, c)
%M_OFF  Turn-off: td(off) from 90 % of VGE to 90 % of IC, tf from 90 % to 10 % of IC, Eoff from 10 % of
%   VCE to 2 % of IC (Eoff10: to 10 % of IC). Times in us, energies in J.
    t = r.t; ic = r.ic; vce = r.vce; vge = r.vge;
    t_g90 = cross(t, vge, 0.9*c.Von, -1);
    t_i90 = cross(t, ic, 0.9*c.I0, -1, t_g90);
    t_i10 = cross(t, ic, 0.1*c.I0, -1, t_i90);
    t_i02 = cross(t, ic, 0.02*c.I0, -1, t_i10);
    t_v10 = cross(t, vce, 0.1*c.VCC, +1, t_g90);
    p = vce.*ic;
    m.td_off = (t_i90 - t_g90)*1e6;
    m.tf = (t_i10 - t_i90)*1e6;
    m.Eoff10 = integ(t, p, t_v10, t_i10);
    m.Eoff = integ(t, p, t_v10, t_i02);
    m.Vpk = max(vce);
    m.Eheat = trapz(t, r.M(:, 7));
end

function m = m_on(r, c)
%M_ON  Turn-on: td(on) from 10 % of VGE to 10 % of IC, tr from 10 % to 90 % of IC, Eon from 10 % of IC
%   to 2 % of VCE (Eon10: to 10 % of VCE). Diode: Irr, Qrr from the zero of the current to 2 % of IE
%   (Qrr10: to 10 %), trr from the zero to the line through 90 % and 50 % of Irr, Erec from 10 % of the
%   reverse voltage to 2 % of IE (Erec10: to 10 %). Times in us, energies in J, charges in uC.
    t = r.t; ic = r.ic; vce = r.vce; vge = r.vge; iD = r.iD; vD = r.vD;
    t_g10 = cross(t, vge, 0.1*c.Von, +1);
    t_i10 = cross(t, ic, 0.1*c.I0, +1, t_g10);
    t_i90 = cross(t, ic, 0.9*c.I0, +1, t_i10);
    t_v10 = cross(t, vce, 0.1*c.VCC, -1, t_i10);
    t_v02 = cross(t, vce, 0.02*c.VCC, -1, t_i10);
    p = vce.*ic;
    t0 = cross(t, iD, 0, -1, t_g10);
    [Irr, k] = max(-iD);
    t_pk = t(k);
    t_q10 = cross(t, iD, -0.1*c.I0, +1, t_pk);
    t_q02 = cross(t, iD, -0.02*c.I0, +1, t_pk);
    t90 = cross(t, iD, -0.9*Irr, +1, t_pk);
    t50 = cross(t, iD, -0.5*Irr, +1, t_pk);
    t_d10 = cross(t, -vD, 0.1*c.VCC, +1, t0);
    pd = vD.*iD;
    m.td_on = (t_i10 - t_g10)*1e6;
    m.tr = (t_i90 - t_i10)*1e6;
    m.Eon10 = integ(t, p, t_i10, t_v10);
    m.Eon = integ(t, p, t_i10, t_v02);
    m.Ipk = max(ic);
    m.Irr = Irr;
    m.Qrr10 = -integ(t, min(iD, 0), t0, t_q10)*1e6;
    m.Qrr = -integ(t, min(iD, 0), t0, t_q02)*1e6;
    m.trr = (t90 + (t50 - t90)*0.9/(0.9 - 0.5) - t0)*1e6;
    m.Erec10 = integ(t, pd, t_d10, t_q10);
    m.Erec = integ(t, pd, t_d10, t_q02);
    m.Eheat = trapz(t, r.M(:, 7));
end

% ================================================================================== checks
function f = failed(ME)
%FAILED  A case that stops with an error counts as one failed check.
    fprintf('  ERROR: %s\n', strrep(ME.message, newline, ' '));
    for k = 1:numel(ME.cause)
        fprintf('    cause: %s\n', strrep(ME.cause{k}.message, newline, ' '));
    end
    f = 1;
end

function f = chk(label, got, expected, tol)
    ok = abs(got - expected) <= tol;       % false for NaN
    if ok
        s = 'OK';
    else
        s = 'FAIL';
    end
    fprintf('  %-58s got %11.6g, expected %11.6g (+- %.3g)  %s\n', label, got, expected, tol, s);
    f = ~ok;
end
