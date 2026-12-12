function first_version_dpt(outdir)
%FIRST_VERSION_DPT  The first version igbt_dyn.igbt_dyn in the double pulse test of the note igbt_dyn_2.
%
%   first_version_dpt           prints the results (library/foundation/semiconductors on the MATLAB path)
%   first_version_dpt(outdir)   also writes them to outdir/first_version_values.tex
%
%   The circuit is the one that igbt_dyn_2.test_igbt_dyn_2 builds: 3600 V, 1000 A, Ls = 150 nH, driver
%   +-15 V through RG(off) = 39 Ohm or RG(on) = 4.3 Ohm, diode_rr as the diode, start from the steady
%   state, command at 1 us, 22 us. The IGBT is, in turn,
%     igbt_dyn.igbt_dyn       the first version, with the values of the default set of igbt_dyn_2 for
%                             the parameters that the two versions share;
%     igbt_dyn_2.igbt_dyn_2   with the same values and Vk = 0, Cgen = Cge: the same device.
%   Each one is run for the turn-off and the turn-on, with the emitter on the reference (low side) and
%   with the emitter floating between two inductances (high side), in four ways:
%     variable step (daessc, RelTol 1e-6, maximum step 2 ns) with the gate command as a plain Step
%     through a Simulink-PS Converter;
%     the same with the converter set to "zero derivatives", and with its first-order filter of 10 ns;
%     local solver at 100 ns (backward Euler, fixed cost, 5 iterations), plain Step.
%   One block of lines per run: the times and energies with the definitions of the datasheet, the
%   steady state at the start, the change of the gate charge against the integral of the gate current,
%   or the error message of the run. The file has the same numbers as TeX definitions
%   \igs{fv.<way>.<side>.<kind>.<version>.<name>}: way = step, zero, filter, be100; side = low, high;
%   kind = off, on; version = v1 (igbt_dyn), v2 (igbt_dyn_2); name = ok (1: the run reached the end),
%   the times and energies, qerr (integral of the gate current less the change of the gate charge,
%   uC), or tstop (instant of the solver error, us from the start of the run; none when the model
%   does not compile). About three minutes with MATLAB R2026b.

    common = {'Vth', '7.49', 'Kp', '159', 'lam', '0', 'Cge', '140e-9', 'Cgc0', '160e-9', 'Vjc', '0.111', 'mc', '0.610', ...
              'Cce0', '59e-9', 'Vjo', '0.1', 'mo', '0.52', 'Rg', '1', 'ftail', '0.073', 'tauT', '3.32e-6', 'dsm', '0.1'};
    comps = {'igbt_dyn.igbt_dyn', common; 'igbt_dyn_2.igbt_dyn_2', [common, {'Vk', '0', 'Cgen', '140e-9'}]};
    base = struct('VCC', 3600, 'I0', 1000, 'Ls', 150e-9, 'Von', 15, 'Voff', -15, 't_sw', 1e-6, 'Tend', 22e-6, ...
                  'RGoff', 39, 'RGon', 4.3, 'nl', 5);
    ways = {0, 'step'; 0, 'zero'; 0, 'filter'; 100e-9, 'step'};     % step [s], input handling of the command
    tags = {'step', 'zero', 'filter', 'be100'};
    fid = -1;
    if nargin > 0 && ~isempty(outdir)
        if ~isfolder(outdir), mkdir(outdir); end
        fid = fopen(fullfile(outdir, 'first_version_values.tex'), 'w');
        assert(fid > 0, 'first_version_dpt: cannot write to %s', outdir);
        closer = onCleanup(@() fclose(fid)); %#ok<NASGU>
        fprintf(fid, '%% igbt_dyn and igbt_dyn_2 (Vk = 0, Cgen = Cge) in the double pulse test (MATLAB %s), written by matlab/first_version_dpt.m: do not edit\n', version);
    end
    fprintf('first_version_dpt (MATLAB %s)\n', version);
    for w = 1:size(ways, 1)
        for side = {'low', 'high'}
            for kind = {'off', 'on'}
                for n = 1:2
                    c = base;
                    c.h = ways{w, 1};
                    c.inp = ways{w, 2};
                    c.side = side{1};
                    c.kind = kind{1};
                    c.comp = comps{n, 1};
                    c.par = comps{n, 2};
                    if c.h > 0
                        how = sprintf('local solver at %g ns', c.h*1e9);
                    else
                        how = 'variable step';
                    end
                    fprintf('\n%s, %s side, turn-%s, %s, command: %s\n', c.comp, c.side, c.kind, how, c.inp);
                    key = sprintf('fv.%s.%s.%s.v%d.', tags{w}, c.side, c.kind, n);
                    try
                        r = run_dpt(c);
                        if strcmp(c.kind, 'off')
                            m = m_off(r, c);
                        else
                            m = m_on(r, c);
                        end
                        f = fieldnames(m);
                        s = '';
                        for k = 1:numel(f)
                            s = [s sprintf('%s %.6g  ', f{k}, m.(f{k}))]; %#ok<AGROW>
                        end
                        fprintf('  %s\n', s);
                        dq = (r.qg(end) - r.qg(1))*1e6;
                        if c.h > 0
                            qi = sum(r.ig(2:end))*c.h*1e6;
                        else
                            qi = trapz(r.t, r.ig)*1e6;
                        end
                        fprintf('  start: ic %.6g A, vce %.6g V; gate charge: change %.6g uC, integral of ig %.6g uC, difference %.3g uC; %d points\n', ...
                            r.ic(1), r.vce(1), dq, qi, qi - dq, numel(r.t));
                        def(fid, [key 'ok'], '1');
                        for k = 1:numel(f)
                            def(fid, [key f{k}], sprintf('%.6g', m.(f{k})));
                        end
                        def(fid, [key 'vce0'], sprintf('%.6g', r.vce(1)));
                        def(fid, [key 'dqg'], sprintf('%.6g', dq));
                        def(fid, [key 'qerr'], sprintf('%.3g', qi - dq));
                    catch ME
                        msg = strrep(ME.message, newline, ' ');
                        fprintf('  ERROR: %s\n', msg(1:min(end, 400)));
                        for k = 1:numel(ME.cause)
                            cm = strrep(ME.cause{k}.message, newline, ' ');
                            fprintf('    cause: %s\n', cm(1:min(end, 400)));
                        end
                        def(fid, [key 'ok'], '0');
                        tok = regexp(msg, 'at time ([0-9.eE+-]+\d)', 'tokens', 'once');
                        if ~isempty(tok)
                            def(fid, [key 'tstop'], sprintf('%.4g', str2double(tok{1})*1e6));
                        end
                    end
                end
            end
        end
    end
end

function def(fid, key, value)
    if fid > 0
        fprintf(fid, '\\expandafter\\def\\csname igs@%s\\endcsname{%s}\n', key, value);
    end
end

function r = run_dpt(c)
%RUN_DPT  The double pulse test of igbt_dyn_2.test_igbt_dyn_2 with the component c.comp as the IGBT.
    mdl = 'first_version_dpt_mdl';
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
            'LocalSolverSampleTime', num2str(c.h, 17), 'DoFixedCost', 'on', 'MaxNonlinIter', num2str(c.nl));
    end
    gnd = add_block([fl 'Elements/Electrical Reference'], [mdl '/ground'], 'Position', [120 380 140 400]);
    hg = pconn(gnd);
    add_line(mdl, pconn(sc), hg, 'autorouting', 'on');
    V = add_block([fl 'Sources/DC Voltage Source'], [mdl '/VCC'], 'v0', num2str(c.VCC, 17), 'Position', [100 150 140 190]);
    pV = get_param(V, 'PortHandles');             % + on the left connection
    I = add_block([fl 'Sources/DC Current Source'], [mdl '/Iload'], 'i0', num2str(c.I0, 17), 'Position', [300 20 340 60]);
    pI = get_param(I, 'PortHandles');             % the current leaves the block from its left connection
    tau = 4.250e-6;
    TM = 3.198e-6;
    component_block([mdl '/D'], 'diode_rr.diode_rr', [300 100 360 130], ...
        {'Is', num2str(2.8e-11*(tau + TM)/tau, 17), 'N', '2', 'Vt', '25.7e-3', 'tau', num2str(tau, 17), 'TM', num2str(TM, 17), ...
         'Rs', '0.79e-3', 'Rr', '1e12', 'Cj0', '40e-9', 'Vjp', '0.7', 'mg', '0.5'});
    pD = get_param([mdl '/D'], 'PortHandles');    % anode on the left connection
    component_block([mdl '/Q'], c.comp, [420 180 500 260], c.par);
    [hG, hC, hE] = igbt_ports([mdl '/Q']);
    if strcmp(c.kind, 'off')
        v0 = c.Von;  v1 = c.Voff; RG = c.RGoff;
    else
        v0 = c.Voff; v1 = c.Von;  RG = c.RGon;
    end
    add_block('simulink/Sources/Step', [mdl '/cmd'], 'Time', num2str(c.t_sw, 17), 'Before', num2str(v0), ...
        'After', num2str(v1), 'SampleTime', '0', 'Position', [40 500 70 530]);
    s2p = add_block('nesl_utility/Simulink-PS Converter', [mdl '/cmd_ps'], 'Unit', 'V', 'Position', [120 505 150 525]);
    if strcmp(c.inp, 'zero')
        set_param(s2p, 'FilteringAndDerivatives', 'zero');
    elseif strcmp(c.inp, 'filter')
        set_param(s2p, 'FilteringAndDerivatives', 'filter', 'SimscapeFilterOrder', '1', 'InputFilterTimeConstant', '10e-9');
    end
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
        set_param(mdl, 'StopTime', num2str(c.Tend, 17), 'Solver', 'daessc', 'RelTol', '1e-6', 'MaxStep', '2e-9');
    end
    set_param(mdl, 'SimscapeLogType', 'all', 'SimscapeLogName', 'simlog', 'SimscapeLogLimitData', 'off');
    set_param(mdl, 'MinStepSizeMsg', 'error', 'MaxConsecutiveMinStep', '20');
    out = sim(mdl, 'ReturnWorkspaceOutputs', 'on', 'TimeOut', 600);
    q = out.simlog.Q;
    d = out.simlog.D;
    r.t   = q.vce.series.time;
    r.vce = q.vce.series.values('V');
    r.vgi = q.vge.series.values('V');             % at the chip
    r.ig  = q.ig.series.values('A');
    if strcmp(c.comp, 'igbt_dyn.igbt_dyn')
        % current into the terminal C: channel + tail + output capacitance - Miller branch (gi -> C);
        % charge of the gate: the two capacitances on the gate
        r.ic = q.ich.series.values('A') + q.itl.series.values('A') + q.icap.series.values('A') - q.igc.series.values('A');
        r.qg = q.qge.series.values('C') + q.qgc.series.values('C');
    else
        r.ic = q.ic.series.values('A');
        r.qg = q.qg.series.values('C');
    end
    r.vge = r.vgi + 1*r.ig;                       % at the terminals, Rg = 1 Ohm
    r.iD  = d.i.series.values('A');
    r.vD  = d.v.series.values('V');
end

function target(blk, var, expr)
    set_param(blk, [var '_specify'], 'on', var, expr, [var '_priority'], 'Low');
end

function component_block(blk, comp, pos, par)
    load_system('nesl_utility');
    b = find_system('nesl_utility', 'Regexp', 'on', 'Name', '^Simscape\s+Component$');
    b = b(~strcmp(b, 'nesl_utility'));
    add_block(b{1}, blk, 'Position', pos);
    try
        set_param(blk, 'ComponentPath', comp);
    catch
        set_param(blk, 'SourceFile', comp);
    end
    for k = 1:2:numel(par)
        set_param(blk, par{k}, par{k + 1});
    end
end

function [hG, hC, hE] = igbt_ports(blk)
%IGBT_PORTS  Port handles by side: G left, C top, E bottom (M on the right, when there is one, is left open).
    ph = get_param(blk, 'PortHandles');
    hs = [ph.LConn(:); ph.RConn(:)];
    xy = zeros(numel(hs), 2);
    for k = 1:numel(hs)
        xy(k, :) = get_param(hs(k), 'Position');
    end
    [~, kl] = min(xy(:, 1));
    [~, kt] = min(xy(:, 2));
    [~, kb] = max(xy(:, 2));
    assert(numel(unique([kl kt kb])) == 3, 'first_version_dpt: the ports of %s are not one per side', blk);
    hG = hs(kl);
    hC = hs(kt);
    hE = hs(kb);
end

function [hpos, hneg] = cvs_ports(cvs, mdl, hsig)
    ph = get_param(cvs, 'PortHandles');
    hs = [ph.LConn(:); ph.RConn(:)];
    hps = [];
    for k = 1:numel(hs)
        try
            add_line(mdl, hsig, hs(k), 'autorouting', 'on');
            hps = hs(k);
            break
        catch
        end
    end
    assert(~isempty(hps), 'first_version_dpt: no signal input found on the Controlled Voltage Source');
    rest = hs(hs ~= hps);
    hpos = rest(1);
    hneg = rest(2);
end

function h = pconn(blk)
    ph = get_param(blk, 'PortHandles');
    h = [ph.LConn, ph.RConn];
    h = h(1);
end

function tc = cross(t, y, level, dir, after)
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
end

function m = m_on(r, c)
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
    m.Qrr = -integ(t, min(iD, 0), t0, t_q02)*1e6;
    m.trr = (t90 + (t50 - t90)*0.9/(0.9 - 0.5) - t0)*1e6;
    m.Erec = integ(t, pd, t_d10, t_q02);
end
