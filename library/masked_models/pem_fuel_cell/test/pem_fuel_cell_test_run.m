function res = pem_fuel_cell_test_run()
%PEM_FUEL_CELL_TEST_RUN  Simulate the cases of test_pem_fuel_cell.slx and check them.
%
%   res = pem_fuel_cell_test_run()
%
%   The bench is the block pem_fuel_cell/pem_fuel_cell on a controlled current source, with the parameters of
%   pem_fuel_cell_param_example. When test_pem_fuel_cell.slx is missing the function builds it next to this file.
%   Three cases, checked against pem_fuel_cell_curve and against the closed forms of the linear parts:
%     polarization   current from 0 to 650 A in 325 s, past the limiting current of 600 A: steady state at the
%                    start; from 20 A (below, the double layer of an unloaded stack still lags a ramp of 2 A/s) the
%                    voltage is the steady-state curve within 0.1 V up to 500 A and within 1 V up to 650 A
%     step           100 A to 300 A in 20 us: steady state before; the voltage falls at once by Rohm0 times the
%                    step; the loss behind the double layer has not moved yet and has covered its change 5 ms
%                    later; the dips of the two pressures are those of the closed form; 1.5 s later voltage,
%                    pressures, hydrogen consumption and heat are at their steady-state values
%     reverse        0 to -5 A: the run goes through and the voltage settles on the curve at -5 A, well above
%                    the no-load value (the stack takes almost no reverse current)
%   Prints a table; res has one row per case with its checks (name, value, limit) and the pass flag.
%
%   Requirements on the MATLAB path: library/masked_models/pem_fuel_cell (with test/) and the compiled Simscape
%   library pemfc_stack_lib (library/foundation/electrochemical).

    mdl  = 'test_pem_fuel_cell';
    here = fileparts(mfilename('fullpath'));
    if ~isfile(fullfile(here, [mdl '.slx']))
        build_bench(mdl, here);
    end
    load_system(fullfile(here, [mdl '.slx']));
    p   = pem_fuel_cell_param_example();
    k   = pem_fuel_cell_m_index();
    c   = local_constants();
    sgn = current_sign(mdl, p, k);

    res = struct('name', {}, 'checks', {}, 'pass', {}, 't_run', {});

    % ---------------------------------------------------------------- polarization
    t_tab = [0 325]; i_tab = [0 650];
    [t, m, t_run] = run_case(mdl, p, sgn, t_tab, i_tab, 325, 0.1);
    err = abs(m(:, k.u) - pem_fuel_cell_curve(p, m(:, k.i)));
    mid = m(:, k.i) >= 20 & m(:, k.i) <= 500;
    top = m(:, k.i) >= 20;
    chk = {'current - reference [A]',               max(abs(m(:, k.i) - interp1(t_tab, i_tab, t))),  0.01
           'voltage - curve at the start [V]',      abs(m(1, k.u) - pem_fuel_cell_curve(p, 0)),      0.05
           'voltage - curve from 20 to 500 A [V]',  max(err(mid)),                                   0.1
           'voltage - curve from 20 to 650 A [V]',  max(err(top)),                                   1};
    res(end + 1) = close_case('polarization', chk, t_run);

    % ---------------------------------------------------------------- step
    t0 = 1; dt = 20e-6; i1 = 100; i2 = 300; di = i2 - i1;
    [t, m, t_run] = run_case(mdl, p, sgn, [0 t0 t0 + dt 2.5], [i1 i1 i2 i2], 2.5, dt/4);
    at = @(tx, col) interp1(t, m(:, col), tx);
    [u1, s1] = pem_fuel_cell_curve(p, i1);
    [u2, s2] = pem_fuel_cell_curve(p, i2);
    uc1 = p.Ncells*(s1.v_act + s1.v_conc);
    uc2 = p.Ncells*(s2.v_act + s2.v_conc);
    t1  = t0 + 1.5*dt;                              % the edge is over, the double layer has not moved yet
    after = t > t0;
    dip_h2 = pressure_dip(c.R*p.T/(c.p0*p.Va*2*c.F)*di, p.tau_a, p.tau_pa);
    dip_o2 = pressure_dip(c.R*p.T/(c.p0*p.Vc*4*c.F)*di, p.tau_c, p.tau_pc);
    chk = {'voltage - curve before the step [V]',                      abs(at(t0 - 1e-3, k.u) - u1),                              0.05
           'ohmic step: error on Rohm0*di [pu]',                       abs((at(t0 - 1e-4, k.u) - at(t1, k.u))/(p.Rohm0*di) - 1),  0.05
           'loss behind the double layer after the edge [pu of its change]', abs(at(t1, k.u_c) - uc1)/(uc2 - uc1),                0.05
           'the same 5 ms later: distance from the end [pu]',          abs(1 - (at(t0 + 5e-3, k.u_c) - uc1)/(uc2 - uc1)),         0.1
           'dip of pH2: error on the closed form [pu]',                abs((p.pH2 - min(m(after, k.pH2)))/dip_h2 - 1),            0.02
           'dip of pO2: error on the closed form [pu]',                abs((p.pO2 - min(m(after, k.pO2)))/dip_o2 - 1),            0.02
           'voltage - curve at the end [V]',                           abs(m(end, k.u) - u2),                                     0.05
           'pH2 - set value at the end [bar]',                         abs(m(end, k.pH2) - p.pH2),                                1e-4
           'pO2 - set value at the end [bar]',                         abs(m(end, k.pO2) - p.pO2),                                1e-4
           'hydrogen consumed at the end: error [pu]',                 abs(m(end, k.m_h2)/s2.m_h2 - 1),                           1e-3
           'heat at the end: error [pu]',                              abs(m(end, k.q_heat)/s2.q_heat - 1),                       1e-3};
    res(end + 1) = close_case('step', chk, t_run);

    % ---------------------------------------------------------------- reverse current
    [~, m, t_run] = run_case(mdl, p, sgn, [0 0.1 2], [0 -5 -5], 2, 1e-3);
    chk = {'voltage - curve at -5 A [V]',                 abs(m(end, k.u) - pem_fuel_cell_curve(p, -5)),  0.2
           '100 V - rise of the voltage from no load [V]', 100 - (m(end, k.u) - m(1, k.u)),               0};
    res(end + 1) = close_case('reverse', chk, t_run);

    close_system(mdl, 0);
    fprintf('pem_fuel_cell_test_run: %d of %d cases passed\n', sum([res.pass]), numel(res));
end

% ------------------------------------------------------------------------------------------------------
function r = close_case(name, chk, t_run)
%CLOSE_CASE  Print the checks of a case (value against its upper limit) and pack them.
    ok = cellfun(@(v, lim) isfinite(v) && v <= lim, chk(:, 2), chk(:, 3));
    fprintf('%s (%.0f s)\n', name, t_run);
    for n = 1:size(chk, 1)
        tag = 'ok  ';
        if ~ok(n)
            tag = 'FAIL';
        end
        fprintf('  %s  %-72s %12.4g   (limit %g)\n', tag, chk{n, 1}, chk{n, 2}, chk{n, 3});
    end
    r = struct('name', name, 'checks', {chk}, 'pass', all(ok), 't_run', t_run);
end

% ------------------------------------------------------------------------------------------------------
function [t, m, t_run] = run_case(mdl, p, sgn, t_tab, i_tab, t_stop, max_step)
%RUN_CASE  One simulation of the bench with the stack current i_tab(t_tab): time and the measurements m of the block.
    tb = struct('t', t_tab, 'i', sgn*i_tab, 't_stop', t_stop, 'max_step', max_step);
    in = Simulink.SimulationInput(mdl);
    in = in.setVariable('p_fc', p, 'Workspace', mdl);
    in = in.setVariable('tb', tb, 'Workspace', mdl);
    tic_run = tic;
    out = sim(in);
    t_run = toc(tic_run);
    t = out.m_log.Time;
    m = squeeze(out.m_log.Data);
    if size(m, 1) ~= numel(t)
        m = m.';
    end
    [t, first] = unique(t);
    m = m(first, :);
end

% ------------------------------------------------------------------------------------------------------
function sgn = current_sign(mdl, p, k)
%CURRENT_SIGN  +1 when a positive input of the source of the bench draws current out of fc+, otherwise -1.
    [~, m] = run_case(mdl, p, 1, [0 0.01], [10 10], 0.01, 1e-3);
    sgn = sign(m(end, k.i));
    assert(abs(abs(m(end, k.i)) - 10) < 1e-3, 'pem_fuel_cell_test_run: the source of the bench gives %.3f A for 10 A', m(end, k.i));
end

% ------------------------------------------------------------------------------------------------------
function dip = pressure_dip(a, tau, tau_p)
%PRESSURE_DIP  Largest fall of a pressure after a current step; a = R*T/(p0*V*z*F)*di [1/s].
    if abs(tau - tau_p) < 1e-9*tau
        dip = a*tau/exp(1);
    else
        ts  = tau*tau_p/(tau_p - tau)*log(tau_p/tau);
        dip = a*tau*tau_p/(tau_p - tau)*(exp(-ts/tau_p) - exp(-ts/tau));
    end
end

% ------------------------------------------------------------------------------------------------------
function c = local_constants()
%LOCAL_CONSTANTS  Constants of the component used by the closed forms of this file.
    c.F  = 96485.33212;
    c.R  = 8.314462618;
    c.p0 = 1e5;
end

% ------------------------------------------------------------------------------------------------------
function build_bench(mdl, here)
%BUILD_BENCH  The bench: block under test on a controlled current source driven by a table of the time.
    if bdIsLoaded(mdl)
        close_system(mdl, 0);
    end
    new_system(mdl);
    fc   = add_block('pem_fuel_cell/pem_fuel_cell', [mdl '/fc'], 'Position', [120 90 250 200]);
    set_param(fc, 'p', 'p_fc');
    src  = add_block('fl_lib/Electrical/Electrical Sources/Controlled Current Source', [mdl '/load'], 'Position', [420 110 460 170]);
    gnd  = add_block('fl_lib/Electrical/Electrical Elements/Electrical Reference', [mdl '/reference'], 'Position', [330 220 350 240]);
    slv  = add_block('nesl_utility/Solver Configuration', [mdl '/solver'], 'Position', [250 235 290 265]);
    conv = add_block('nesl_utility/Simulink-PS Converter', [mdl '/i_set'], 'Position', [520 280 550 300], 'Orientation', 'left');
    set_param(conv, 'Unit', 'A');
    clk  = add_block('built-in/Clock', [mdl '/time'], 'Position', [700 280 720 300], 'Orientation', 'left');
    tab  = add_block('simulink/Lookup Tables/1-D Lookup Table', [mdl '/i_of_t'], 'Position', [600 270 650 310], 'Orientation', 'left');
    set_param(tab, 'BreakpointsForDimension1', 'tb.t', 'Table', 'tb.i', 'ExtrapMethod', 'Clip');
    logm = add_block('built-in/ToWorkspace', [mdl '/m_log'], 'Position', [330 60 400 90]);
    set_param(logm, 'VariableName', 'm_log', 'SaveFormat', 'Timeseries', 'MaxDataPoints', 'inf');   % not only the last 1000 points

    ph_fc  = get_param(fc,   'PortHandles');
    ph_src = get_param(src,  'PortHandles');
    ph_gnd = get_param(gnd,  'PortHandles');
    ph_slv = get_param(slv,  'PortHandles');
    ph_cv  = get_param(conv, 'PortHandles');
    add_line(mdl, port1(clk, 'Outport'), port1(tab, 'Inport'));
    add_line(mdl, port1(tab, 'Outport'), ph_cv.Inport(1));
    add_line(mdl, ph_fc.Outport(1), port1(logm, 'Inport'), 'autorouting', 'on');

    % the physical-signal input of the source is the port that accepts the line of the converter; the other two
    % are its terminals (their order only sets the sign of the current: current_sign finds it)
    ps_out = [ph_cv.LConn(:); ph_cv.RConn(:)];
    cand   = [ph_src.LConn(:); ph_src.RConn(:)];
    assert(numel(ps_out) == 1 && numel(cand) == 3, 'pem_fuel_cell_test_run: unexpected ports on the converter or on the source');
    ctrl = [];
    for n = 1:3
        try
            add_line(mdl, ps_out, cand(n), 'autorouting', 'on');
            ctrl = n;
            break
        catch
        end
    end
    assert(~isempty(ctrl), 'pem_fuel_cell_test_run: no input port found on the controlled current source');
    term = cand(setdiff(1:3, ctrl));
    add_line(mdl, ph_fc.RConn(1), term(1), 'autorouting', 'on');
    add_line(mdl, ph_fc.RConn(2), term(2), 'autorouting', 'on');
    ref_port = [ph_gnd.LConn(:); ph_gnd.RConn(:)];
    slv_port = [ph_slv.LConn(:); ph_slv.RConn(:)];
    add_line(mdl, ph_fc.RConn(2), ref_port(1), 'autorouting', 'on');
    add_line(mdl, ph_fc.RConn(2), slv_port(1), 'autorouting', 'on');

    set_param(mdl, 'Solver', 'ode23t', 'RelTol', '1e-5', 'AbsTol', '1e-6', 'StopTime', 'tb.t_stop', 'MaxStep', 'tb.max_step');
    mw = get_param(mdl, 'ModelWorkspace');
    assignin(mw, 'p_fc', pem_fuel_cell_param_example());
    assignin(mw, 'tb', struct('t', [0 1], 'i', [100 100], 't_stop', 1, 'max_step', 1e-3));
    save_system(mdl, fullfile(here, [mdl '.slx']));
    close_system(mdl, 0);
end

% ------------------------------------------------------------------------------------------------------
function h = port1(blk_h, kind)
%PORT1  First port of the given kind ('Inport' or 'Outport') of a block handle.
    ph = get_param(blk_h, 'PortHandles');
    h = ph.(kind)(1);
end
