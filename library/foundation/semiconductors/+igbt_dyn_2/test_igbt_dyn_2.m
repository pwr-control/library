function [nfail, res] = test_igbt_dyn_2(cases)
%TEST_IGBT_DYN_2  (work in progress) Check of igbt_dyn_2 in Simscape: double pulse test, low side and
%   high side (floating emitter between inductances), variable step and local solver.
%   [~, res] = igbt_dyn_2.test_igbt_dyn_2(cases) runs the cases of the cell array cases (structs with
%   the fields to change with respect to the base case) and returns their logs.
    fprintf('MATLAB %s\n', version);
    base = struct('VCC', 3600, 'I0', 1000, 'Ls', 150e-9, 'Von', 15, 'Voff', -15, 't_sw', 1e-6, ...
                  'Tend', 22e-6, 'h', 0, 'side', 'low', 'kind', 'off', 'Rgx', 39, 'nl', 5, 'dc', true, ...
                  'fixedcost', true, 'solver', 'daessc', 'reltol', 1e-6, 'maxstep', 2e-9, 'par', {{}}, ...
                  'filter', 0, 're', 0, 'le', 0, 'ramp', 0, 'cge', 0, 'comp', 'igbt_dyn_2.igbt_dyn_2');
    if nargin < 1
        cases = {
            struct('kind', 'off', 'Rgx', 39,  'side', 'low')
            struct('kind', 'on',  'Rgx', 4.3, 'side', 'low')
            struct('kind', 'off', 'Rgx', 39,  'side', 'high')
            struct('kind', 'on',  'Rgx', 4.3, 'side', 'high')
            };
    end
    nfail = 0;
    res = cell(numel(cases), 1);
    for k = 1:numel(cases)
        c = base;
        f = fieldnames(cases{k});
        for j = 1:numel(f)
            c.(f{j}) = cases{k}.(f{j});
        end
        fprintf('--- case %d: %s side, turn-%s, Rg %g Ohm, I0 %g A, h = %g ns, fixed cost %d, %d iterations\n', ...
            k, c.side, c.kind, c.Rgx, c.I0, c.h*1e9, c.fixedcost, c.nl);
        try
            t0 = tic;
            r = run_dpt(c);
            fprintf('    run time %.1f s, %d points, t_end %.4g us\n', toc(t0), numel(r.t), r.t(end)*1e6);
            fprintf('    start: ic %.6g A, vce %.6g V, vge %.6g V, itl %.6g A, iD %.6g A, vD %.6g V, qg %.6g uC, qc %.6g uC\n', ...
                r.ic(1), r.vce(1), r.vgi(1), r.itl(1), r.iD(1), r.vD(1), r.qg(1)*1e6, r.qc(1)*1e6);
            fprintf('    end:   ic %.6g A, vce %.6g V, vge %.6g V, itl %.6g A, iD %.6g A, vD %.6g V, qg %.6g uC, qc %.6g uC\n', ...
                r.ic(end), r.vce(end), r.vgi(end), r.itl(end), r.iD(end), r.vD(end), r.qg(end)*1e6, r.qc(end)*1e6);
            if size(r.M, 1) == numel(r.t)
                fprintf('    M - log, largest difference: %.3g\n', max(max(abs(r.M(:, 1:4) - [r.ic r.vce r.vgi r.ig]))));
            else
                fprintf('    M has %d rows, the log %d\n', size(r.M, 1), numel(r.t));
            end
            fprintf('    gate charge: integral of ig %.6g uC, change of qg %.6g uC\n', trapz(r.t, r.ig)*1e6, (r.qg(end) - r.qg(1))*1e6);
            if strcmp(c.kind, 'off')
                m = m_off(r, c);
            else
                m = m_on(r, c);
            end
            f = fieldnames(m);
            s = '';
            for j = 1:numel(f)
                s = [s sprintf('%s %.5g  ', f{j}, m.(f{j}))]; %#ok<AGROW>
            end
            fprintf('    %s\n', s);
            r.m = m;
            r.c = c;
            res{k} = r;
        catch ME
            nfail = nfail + 1;
            fprintf('    ERROR: %s\n', strrep(ME.message, newline, ' '));
            for j = 1:numel(ME.cause)
                fprintf('      cause: %s\n', strrep(ME.cause{j}.message, newline, ' '));
            end
        end
    end
    fprintf('TEST_IGBT_DYN_2 DONE\n');
end

function r = run_dpt(c)
%RUN_DPT  Double pulse test of the datasheet.
%   low side:  VCC+ - Ls - P ; load current I0 from P to C ; diode anode C, cathode P ; IGBT C-E, E on
%              the reference
%   high side: VCC+ - Lc - C ; IGBT C-E ; E - Le - X ; load current I0 from X to the reference ; diode
%              anode on the reference, cathode X ; Lc + Le = Ls. The driver is between G and E.
    mdl = 'test_igbt_dyn_2_mdl';
    if bdIsLoaded(mdl), close_system(mdl, 0); end
    new_system(mdl);
    cleanup = onCleanup(@() close_system(mdl, 0)); %#ok<NASGU>
    fl = 'fl_lib/Electrical/Electrical ';
    load_system('fl_lib');
    load_system('nesl_utility');
    sc = add_block('nesl_utility/Solver Configuration', [mdl '/solver'], 'Position', [40 300 80 330]);
    if c.dc
        set_param(sc, 'DoDC', 'on');
    end
    if c.h > 0
        set_param(sc, 'UseLocalSolver', 'on', 'LocalSolverChoice', 'NE_BACKWARD_EULER_ADVANCER', ...
            'LocalSolverSampleTime', num2str(c.h, 17));
        if c.fixedcost
            set_param(sc, 'DoFixedCost', 'on', 'MaxNonlinIter', num2str(c.nl));
        else
            set_param(sc, 'DoFixedCost', 'off');
        end
    end
    gnd = add_block([fl 'Elements/Electrical Reference'], [mdl '/ground'], 'Position', [120 380 140 400]);
    hg = pconn(gnd);
    add_line(mdl, pconn(sc), hg, 'autorouting', 'on');

    V = add_block([fl 'Sources/DC Voltage Source'], [mdl '/VCC'], 'v0', num2str(c.VCC, 17), 'Position', [100 150 140 190]);
    pV = get_param(V, 'PortHandles');
    I = add_block([fl 'Sources/DC Current Source'], [mdl '/Iload'], 'i0', num2str(c.I0, 17), 'Position', [300 20 340 60]);
    pI = get_param(I, 'PortHandles');
    tau = 4.250e-6;
    TM = 3.198e-6;
    component_block([mdl '/D'], 'diode_rr.diode_rr', [300 100 360 130], ...
        {'Is', num2str(2.8e-11*(tau + TM)/tau, 17), 'N', '2', 'Vt', '25.7e-3', 'tau', num2str(tau, 17), 'TM', num2str(TM, 17), ...
         'Rs', '0.79e-3', 'Rr', '1e12', 'Cj0', '40e-9', 'Vjp', '0.7', 'mg', '0.5'});
    pD = get_param([mdl '/D'], 'PortHandles');
    component_block([mdl '/Q'], c.comp, [420 180 500 260], c.par);
    [hG, hC, hE, hM] = igbt_ports([mdl '/Q']);

    % gate driver: Step -> Simulink-PS Converter -> Controlled Voltage Source -> Rgx -> G, reference on E
    if strcmp(c.kind, 'off')
        v0 = c.Von;  v1 = c.Voff;
    else
        v0 = c.Voff; v1 = c.Von;
    end
    if c.ramp > 0
        % ramp of duration c.ramp instead of the step: Ramp -> Saturation
        add_block('simulink/Sources/Ramp', [mdl '/cmd0'], 'slope', num2str((v1 - v0)/c.ramp, 17), ...
            'start', num2str(c.t_sw, 17), 'InitialOutput', num2str(v0), 'Position', [0 500 30 530]);
        add_block('simulink/Discontinuities/Saturation', [mdl '/cmd'], 'UpperLimit', num2str(max(v0, v1)), ...
            'LowerLimit', num2str(min(v0, v1)), 'Position', [40 500 70 530]);
        add_line(mdl, 'cmd0/1', 'cmd/1', 'autorouting', 'on');
    else
        add_block('simulink/Sources/Step', [mdl '/cmd'], 'Time', num2str(c.t_sw, 17), 'Before', num2str(v0), ...
            'After', num2str(v1), 'SampleTime', '0', 'Position', [40 500 70 530]);
    end
    s2p = add_block('nesl_utility/Simulink-PS Converter', [mdl '/cmd_ps'], 'Position', [120 505 150 525]);
    try
        set_param(s2p, 'Unit', 'V');
    catch ME
        fprintf('    (Simulink-PS Converter: unit not set: %s)\n', ME.message);
    end
    if c.filter > 0
        set_param(s2p, 'FilteringAndDerivatives', 'filter', 'SimscapeFilterOrder', '1', ...
            'InputFilterTimeConstant', num2str(c.filter, 17));
    end
    p2 = get_param(s2p, 'PortHandles');
    add_line(mdl, 'cmd/1', 'cmd_ps/1', 'autorouting', 'on');
    cvs = add_block([fl 'Sources/Controlled Voltage Source'], [mdl '/Vdrv'], 'Position', [200 480 240 540]);
    [hps, hpos, hneg] = cvs_ports(cvs, mdl, p2.RConn(1));
    Rg = add_block([fl 'Elements/Resistor'], [mdl '/Rgx'], 'R', num2str(c.Rgx, 17), 'Position', [300 480 340 500]);
    pR = get_param(Rg, 'PortHandles');
    add_line(mdl, hpos, pR.LConn(1), 'autorouting', 'on');
    add_line(mdl, pR.RConn(1), hG, 'autorouting', 'on');
    add_line(mdl, hneg, hE, 'autorouting', 'on');
    if c.cge > 0
        Cx = add_block([fl 'Elements/Capacitor'], [mdl '/Cgx'], 'c', num2str(c.cge, 17), 'Position', [360 520 400 540]);
        pC = get_param(Cx, 'PortHandles');
        add_line(mdl, pC.LConn(1), hG, 'autorouting', 'on');
        add_line(mdl, pC.RConn(1), hE, 'autorouting', 'on');
    end

    if strcmp(c.side, 'low')
        L = add_block([fl 'Elements/Inductor'], [mdl '/Ls'], 'l', num2str(c.Ls, 17), 'Position', [200 100 240 120]);
        pL = get_param(L, 'PortHandles');
        add_line(mdl, pV.LConn(1), pL.LConn(1), 'autorouting', 'on');     % VCC+ - Ls
        add_line(mdl, pV.RConn(1), hg, 'autorouting', 'on');              % VCC- on the reference
        % DC Current Source: the current leaves the block from its left connection
        add_line(mdl, pL.RConn(1), pI.RConn(1), 'autorouting', 'on');     % P - load
        add_line(mdl, pI.LConn(1), hC, 'autorouting', 'on');              % load - C
        add_line(mdl, pD.LConn(1), hC, 'autorouting', 'on');              % anode on C
        add_line(mdl, pD.RConn(1), pL.RConn(1), 'autorouting', 'on');     % cathode on P
        if c.re > 0
            Re = add_block([fl 'Elements/Resistor'], [mdl '/Re'], 'R', num2str(c.re, 17), 'Position', [440 300 480 320]);
            pRe = get_param(Re, 'PortHandles');
            add_line(mdl, hE, pRe.LConn(1), 'autorouting', 'on');
            add_line(mdl, pRe.RConn(1), hg, 'autorouting', 'on');
        elseif c.le > 0
            Le = add_block([fl 'Elements/Inductor'], [mdl '/Le'], 'l', num2str(c.le, 17), 'Position', [440 300 480 320]);
            pLe = get_param(Le, 'PortHandles');
            add_line(mdl, hE, pLe.LConn(1), 'autorouting', 'on');
            add_line(mdl, pLe.RConn(1), hg, 'autorouting', 'on');
        else
            add_line(mdl, hE, hg, 'autorouting', 'on');                   % E on the reference
        end
    else
        Lc = add_block([fl 'Elements/Inductor'], [mdl '/Ls'], 'l', num2str(c.Ls*2/3, 17), 'Position', [200 100 240 120]);
        pLc = get_param(Lc, 'PortHandles');
        Le = add_block([fl 'Elements/Inductor'], [mdl '/Le'], 'l', num2str(c.Ls/3, 17), 'Position', [440 300 480 320]);
        pLe = get_param(Le, 'PortHandles');
        add_line(mdl, pV.LConn(1), pLc.LConn(1), 'autorouting', 'on');    % VCC+ - Lc
        add_line(mdl, pV.RConn(1), hg, 'autorouting', 'on');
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

    % first guess of the steady state at the start (priority low)
    if strcmp(c.kind, 'off')
        target([mdl '/Q'], 'vge', num2str(c.Von), 'Low');
        target([mdl '/Q'], 'vce', '3', 'Low');
        target([mdl '/Q'], 'itl', num2str(0.073*c.I0), 'Low');
        target([mdl '/D'], 'vj', num2str(-c.VCC), 'Low');
        target([mdl '/D'], 'qE', '0', 'Low');
        target([mdl '/D'], 'qM', '0', 'Low');
    else
        target([mdl '/Q'], 'vge', num2str(c.Voff), 'Low');
        target([mdl '/Q'], 'vce', num2str(c.VCC), 'Low');
        target([mdl '/Q'], 'itl', '0', 'Low');
        target([mdl '/D'], 'vj', '0.9', 'Low');
        target([mdl '/D'], 'qE', num2str((tau + TM)*c.I0, 17), 'Low');
        target([mdl '/D'], 'qM', num2str(tau*c.I0, 17), 'Low');
    end

    if c.h > 0
        set_param(mdl, 'StopTime', num2str(c.Tend, 17), 'SolverType', 'Fixed-step', ...
            'Solver', 'FixedStepDiscrete', 'FixedStep', num2str(c.h, 17));
    else
        set_param(mdl, 'StopTime', num2str(c.Tend, 17), 'Solver', c.solver, 'RelTol', num2str(c.reltol), 'MaxStep', num2str(c.maxstep));
    end
    set_param(mdl, 'SimscapeLogType', 'all', 'SimscapeLogName', 'simlog', 'SimscapeLogLimitData', 'off');
    set_param(mdl, 'MinStepSizeMsg', 'error', 'MaxConsecutiveMinStep', '20');
    out = sim(mdl, 'ReturnWorkspaceOutputs', 'on', 'TimeOut', 600);
    q = out.simlog.Q;
    d = out.simlog.D;
    r.t   = q.vce.series.time;
    r.vce = q.vce.series.values('V');
    r.vgi = q.vge.series.values('V');
    r.ig  = q.ig.series.values('A');
    r.ic  = q.ic.series.values('A');
    r.itl = q.itl.series.values('A');
    r.qg  = q.qg.series.values('C');
    r.qc  = q.qc.series.values('C');
    r.vge = r.vgi + 1*r.ig;                 % at the terminals: Rg = 1 Ohm (default)
    r.iD  = d.i.series.values('A');
    r.vD  = d.v.series.values('V');
    r.M   = squeeze(out.M).';
    r.iLs = out.simlog.Ls.i.series.values('A');
    r.vLs = out.simlog.Ls.v.series.values('V');
end

function target(blk, var, expr, prio)
    try
        set_param(blk, [var '_specify'], 'on', var, expr, [var '_priority'], prio);
    catch ME
        fprintf('    (no initial target %s on %s: %s)\n', var, blk, strrep(ME.message, newline, ' '));
    end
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

function [hG, hC, hE, hM] = igbt_ports(blk)
%IGBT_PORTS  Port handles by side: G left, C top, E bottom, M right.
    ph = get_param(blk, 'PortHandles');
    hs = [ph.LConn(:); ph.RConn(:)];
    assert(numel(hs) == 4, '%s has %d physical ports, 4 expected', blk, numel(hs));
    xy = zeros(4, 2);
    for k = 1:4
        xy(k, :) = get_param(hs(k), 'Position');
    end
    [~, kl] = min(xy(:, 1));
    [~, kr] = max(xy(:, 1));
    [~, kt] = min(xy(:, 2));
    [~, kb] = max(xy(:, 2));
    assert(numel(unique([kl kr kt kb])) == 4, 'the ports of %s are not one per side', blk);
    hG = hs(kl);
    hM = hs(kr);
    hC = hs(kt);
    hE = hs(kb);
end

function [hps, hpos, hneg] = cvs_ports(cvs, mdl, hsig)
%CVS_PORTS  Ports of a Controlled Voltage Source: the physical signal input is the one that accepts the
%   line from the converter; of the other two, + is the first left connection, - the right one.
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
    assert(~isempty(hps), 'no signal input found on the Controlled Voltage Source');
    rest = hs(hs ~= hps);
    assert(numel(rest) == 2, 'Controlled Voltage Source: %d electrical ports', numel(rest));
    hpos = rest(1);
    hneg = rest(2);
end

function h = pconn(blk)
    ph = get_param(blk, 'PortHandles');
    h = [ph.LConn, ph.RConn];
    h = h(1);
end

function c = setf(c, varargin)
    for k = 1:2:numel(varargin)
        c.(varargin{k}) = varargin{k + 1};
    end
end

% ------------------------------------------------------------------ datasheet definitions (IEC 60747-9)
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
    m.Eheat = NaN;
    if size(r.M, 1) == numel(t), m.Eheat = trapz(t, r.M(:, 7)); end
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
    m.Irr = Irr;
    m.Qrr10 = -integ(t, min(iD, 0), t0, t_q10)*1e6;
    m.Qrr = -integ(t, min(iD, 0), t0, t_q02)*1e6;
    m.trr = (t90 + (t50 - t90)*0.9/(0.9 - 0.5) - t0)*1e6;
    m.Erec10 = integ(t, pd, t_d10, t_q10);
    m.Erec = integ(t, pd, t_d10, t_q02);
    m.Ipk = max(ic);
    m.Eheat = NaN;
    if size(r.M, 1) == numel(t), m.Eheat = trapz(t, r.M(:, 7)); end
end
