function nfail = test_sscb(tol, h)
%TEST_SSCB  Simscape check of sscb.sscb against the values of check_sscb.py.
%
%   nfail = sscb.test_sscb            (library/foundation/semiconductors on the path, any folder)
%   nfail = sscb.test_sscb(tol)       relative tolerance, default 2e-3
%   nfail = sscb.test_sscb([], h)     the same cases with a fixed step h [s], for example 1e-6: Simscape
%                                     local solver, backward Euler, fixed cost with 5 nonlinear and 2 mode
%                                     iterations, as in the benches of this library. Default tolerance
%                                     2e-2, and the instants may move by three steps: it fits a step of
%                                     1 us (with 12.5 us the peak voltage of an arc is 2 to 13 % lower,
%                                     its energy 4 to 35 % lower, and 8 checks fail)
%
%   For each case a model is built in memory with a Simscape Component block on the source file, so no
%   ssc_build is needed: a DC source, a resistor and an inductor in series with the breaker, the command
%   G from Simulink steps through a Simulink-PS Converter, the output M to the workspace through a
%   PS-Simulink Converter. In the case "open_adj" a second sscb.sscb, always open and without failure,
%   is in parallel with the breaker: its clamp at 7.5 kV (50 mOhm) stands for an adjacent element that
%   avalanches. The model runs with ode15s (relative tolerance 1e-6, maximum step 10 us), or with the
%   local solver when a step h is given, and the variables of the breaker are read from the Simscape log.
%   With a fixed step the transitions of the mode chart are taken at the ends of the steps: the instants
%   are known within a step and the arc voltage moves by dvdt_arc*h per step (100 V at 1 us).
%
%   Cases (bench of the pwr-control notes: 3 kV, 0.8 Ohm, 2 mH, closed at 0 and opened at 8 ms):
%     nominal      defaults (E0 = 20 kJ): opening within the rating, crest at 2 Vnom, output M
%     start_open   command low at the start: the breaker is open at t = 0, then closes at 2 ms
%     nominal_neg  the same opening with the source reversed
%     open         E0 = 5 kJ: failure at 10 kJ, arc, open circuit (nothing next to the breaker)
%     open_adj     the same with the adjacent element at 7.5 kV, which takes the rest of the energy
%     short        failure to a short circuit (welded)
%     short_open   welded, then arc and open circuit when the Joule integral reaches 1e5 A^2 s
%     rising       clamp level rising with the overload (kV = 1.25)
%     none         no failure: the clamp absorbs the whole opening
%     source_below defaults, source raised to 4365 V: the opening takes 39.5 kJ, just under kE*E0 = 40 kJ
%     source_above defaults, source raised to 4409 V: the opening reaches 40 kJ and the breaker fails
%     trip         internal overcurrent trip on a fault (3 kV, 0.1 Ohm, 0.5 mH)
%     cooling      two openings with the cooling time constant tau_c = 20 ms
%     two_shots    two openings, adiabatic
%   Each value is compared with the one of check_sscb.py, part F: the same circuits integrated in Python
%   with the equations read from sscb.ssc, themselves checked against closed forms. One line per check
%   is printed; the function returns the number of failed checks.

    if nargin < 2 || isempty(h)
        h = 0;                        % 0: variable step
    end
    if nargin < 1 || isempty(tol)
        if h > 0
            tol = 2e-2;
        else
            tol = 2e-3;
        end
    end
    % check_sscb.py, part F (SI units)
    ref.nominal     = struct('I0', 3591.7099, 'vpk', 6003.5917, 'tclear', 0.0016789655, 'E', 16084.745, 'st', 1);
    ref.start_open  = struct('i_end', 2063.7635, 'st0', 1, 'st', 0);
    ref.nominal_neg = struct('vpk', -6003.5917, 'E', 16084.745, 'st', 1);
    ref.open        = struct('tf', 0.00059992093, 'tarc', 0.00024736082, 'vpk', 30736.198, 'E', 10000, 'Ef', 4647.4634, 'st', 4);
    ref.open_adj    = struct('tarc', 1.5990711e-05, 'vpk', 7599.0711, 'E', 10000, 'Ef', 210.29681, 'Eadj', 5316.9744, 'st', 4);
    ref.short       = struct('tf', 0.00059992093, 'i_end', 3727.4194, 'E', 10000, 'Ef', 131.76209, 'st', 5);
    ref.short_open  = struct('tw', 0.0090998492, 'tarc', 0.00039522293, 'vpk', 39522.303, 'Ef', 14411.3, 'st', 4);
    ref.rising      = struct('tf', 0.00056226178, 'tarc', 0.00023340505, 'vpk', 30840.511, 'Ef', 4511.5908, 'st', 4);
    ref.none        = struct('E', 16084.745, 'st', 1);
    ref.trip        = struct('tdet', 0.00091284755, 'ipk', 5049.8095, 'E', 11473.793, 'st', 2);
    ref.cooling     = struct('E30', 5498.1104, 'Eend', 13542.296, 'st', 1);
    ref.two_shots   = struct('Eend', 32169.491, 'st', 1);
    ref.source_below = struct('Vs', 4365.3089, 'E', 39487.991, 'st', 1);
    ref.source_above = struct('Vs', 4409.1813, 'tf', 0.0027865824, 'vpk', 16889.764, 'E', 40000, 'Ef', 266.23086, 'st', 4);

    base = struct('Vs', 3000, 'R', 0.8, 'L', 2e-3, 'G', [0 1; 8e-3 0], 'Tend', 14e-3, 'adj', false, 'h', h);
    base.par = {};
    t_open = 8e-3;
    over = {'E0', '5e3'};             % nominal energy 5 kJ: the opening of the bench (16 kJ) is an overload
    dt = 2e-4 + 3e3*h;                % absolute tolerance on the instants [ms]: 0.2 us, plus three steps
    nfail = 0;
    if h > 0
        fprintf(['\ntest_sscb: sscb.sscb on 3 kV, 0.8 Ohm, 2 mH, closed at 0 and opened at 8 ms ' ...
            '(local solver, backward Euler, step %g us, fixed cost)\n'], h*1e6);
    else
        fprintf('\ntest_sscb: sscb.sscb on 3 kV, 0.8 Ohm, 2 mH, closed at 0 and opened at 8 ms (ode15s, RelTol 1e-6)\n');
    end

    % ------------------------------------------------------------------ opening within the rating
    fprintf('nominal: defaults, E0 = 20 kJ\n');
    try
        r = run_case(base);
        x = ref.nominal;
        nfail = nfail + chk('current at the opening [A]', at(r, r.i, t_open), x.I0, tol*x.I0);
        nfail = nfail + chk('crest voltage [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('crest voltage over Vnom', max(r.v)/3000, 2, 5e-3);
        nfail = nfail + chk('clearing time [ms]', (t_last(r, r.v > 4500) - t_open)*1e3, x.tclear*1e3, tol*x.tclear*1e3 + dt);
        nfail = nfail + chk('energy absorbed by the clamp E [J]', r.E(end), x.E, tol*x.E);
        nfail = nfail + chk('state at the end (1 = open)', r.st(end), x.st, 0);
        m_end = [r.st(end) r.i(end) r.v(end) r.E(end) r.u(end) r.Ef(end)];
        nfail = nfail + chk('output M at the end against [st i v E u E_f]', ...
            max(abs(r.M(end, :) - m_end)./max(1, abs(m_end))), 0, 1e-6);
        nfail = nfail + chk('output M(3): crest voltage [V]', max(r.M(:, 3)), x.vpk, tol*x.vpk);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('start_open: command low at the start, high at 2 ms\n');
    try
        r = run_case(setf(base, 'G', [0 0; 2e-3 1], 'Tend', 4e-3));
        x = ref.start_open;
        nfail = nfail + chk('state at t = 0 (1 = open)', r.st(1), x.st0, 0);
        nfail = nfail + chk('current just before the closing [A] = Goff*Vs', at(r, r.i, 1.99e-3), 3e-3, 1e-5);
        nfail = nfail + chk('current 2 ms after the closing [A]', r.i(end), x.i_end, tol*x.i_end);
        nfail = nfail + chk('state at the end (0 = closed)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('nominal_neg: source reversed\n');
    try
        r = run_case(setf(base, 'Vs', -3000));
        x = ref.nominal_neg;
        nfail = nfail + chk('crest voltage [V]', min(r.v), x.vpk, tol*abs(x.vpk));
        nfail = nfail + chk('energy absorbed by the clamp E [J]', r.E(end), x.E, tol*x.E);
        nfail = nfail + chk('state at the end (1 = open)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    % ------------------------------------------------------------------ overload and failure
    fprintf('open: E0 = 5 kJ, failure at 10 kJ, arc at 100 V/us, then open circuit\n');
    try
        r = run_case(setf(base, 'par', over));
        x = ref.open;
        t3 = t_state(r, 3);
        t4 = t_state(r, 4);
        nfail = nfail + chk('failure: time after the opening [ms]', (t3 - t_open)*1e3, x.tf*1e3, tol*x.tf*1e3 + dt);
        nfail = nfail + chk('arc: duration [ms]', (t4 - t3)*1e3, x.tarc*1e3, tol*x.tarc*1e3 + dt);
        nfail = nfail + chk('peak voltage [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('energy in the clamp E [J]', r.E(end), x.E, tol*x.E);
        nfail = nfail + chk('energy in the arc E_f [J]', r.Ef(end), x.Ef, tol*x.Ef);
        nfail = nfail + chk('state at the end (4 = failed open)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('open_adj: the same with an adjacent element that avalanches at 7.5 kV\n');
    try
        r = run_case(setf(base, 'par', over, 'adj', true));
        x = ref.open_adj;
        t3 = t_state(r, 3);
        t4 = t_state(r, 4);
        nfail = nfail + chk('arc: duration [us]', (t4 - t3)*1e6, x.tarc*1e6, tol*x.tarc*1e6 + 1e3*dt);
        nfail = nfail + chk('peak voltage [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('energy in the clamp E [J]', r.E(end), x.E, tol*x.E);
        % the arc lasts 16 us: with a fixed step it gains or loses up to two steps at 7.6 kV and 2 kA
        nfail = nfail + chk('energy in the arc E_f [J]', r.Ef(end), x.Ef, 5*tol*x.Ef + 2*h*x.vpk*2025);
        nfail = nfail + chk('energy in the adjacent element [J]', r.Eadj(end), x.Eadj, tol*x.Eadj);
        nfail = nfail + chk('state at the end (4 = failed open)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('short: failure to a short circuit\n');
    try
        r = run_case(setf(base, 'par', [over {'fail_mode', 'sscb.failure.short_circuit'}], 'Tend', 20e-3));
        x = ref.short;
        nfail = nfail + chk('failure: time after the opening [ms]', (t_state(r, 5) - t_open)*1e3, x.tf*1e3, tol*x.tf*1e3 + dt);
        nfail = nfail + chk('current at 20 ms [A]', r.i(end), x.i_end, tol*x.i_end);
        nfail = nfail + chk('energy in the clamp E [J]', r.E(end), x.E, tol*x.E);
        nfail = nfail + chk('energy after the failure E_f [J]', r.Ef(end), x.Ef, tol*x.Ef);
        nfail = nfail + chk('state at the end (5 = failed short)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('short_open: welded, then arc and open circuit at I2t_fs = 1e5 A^2 s\n');
    try
        r = run_case(setf(base, 'par', [over {'fail_mode', 'sscb.failure.short_then_open', 'I2t_fs', '1e5'}], ...
            'Tend', 30e-3));
        x = ref.short_open;
        t5 = t_state(r, 5);
        t3 = t_state(r, 3);
        t4 = t_state(r, 4);
        nfail = nfail + chk('welded for [ms]', (t3 - t5)*1e3, x.tw*1e3, tol*x.tw*1e3 + dt);
        nfail = nfail + chk('arc: duration [ms]', (t4 - t3)*1e3, x.tarc*1e3, tol*x.tarc*1e3 + dt);
        nfail = nfail + chk('peak voltage [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('energy after the failure E_f [J]', r.Ef(end), x.Ef, tol*x.Ef);
        nfail = nfail + chk('state at the end (4 = failed open)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('rising: clamp level rising with the overload, kV = 1.25\n');
    try
        r = run_case(setf(base, 'par', [over {'kV', '1.25'}]));
        x = ref.rising;
        t3 = t_state(r, 3);
        t4 = t_state(r, 4);
        nfail = nfail + chk('failure: time after the opening [ms]', (t3 - t_open)*1e3, x.tf*1e3, tol*x.tf*1e3 + dt);
        % with a fixed step the log has no sample between two steps: the level is read one step before
        nfail = nfail + chk('clamp level just before the failure [V]', at(r, r.u, t3 - max(1e-7, h)), 7500, 10);
        nfail = nfail + chk('arc: duration [ms]', (t4 - t3)*1e3, x.tarc*1e3, tol*x.tarc*1e3 + dt);
        nfail = nfail + chk('peak voltage [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('energy in the arc E_f [J]', r.Ef(end), x.Ef, tol*x.Ef);
        nfail = nfail + chk('state at the end (4 = failed open)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('none: no failure\n');
    try
        r = run_case(setf(base, 'par', [over {'fail_mode', 'sscb.failure.none'}]));
        x = ref.none;
        nfail = nfail + chk('energy absorbed by the clamp E [J]', r.E(end), x.E, tol*x.E);
        nfail = nfail + chk('state at the end (1 = open)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    % ------------------------------------------------------------------ source raised until the failure
    fprintf('source_below: defaults, source at 4365 V, 0.5 %% under the voltage of the failure\n');
    try
        x = ref.source_below;
        r = run_case(setf(base, 'Vs', x.Vs, 'Tend', 16e-3));
        nfail = nfail + chk('energy absorbed by the clamp E [J]', r.E(end), x.E, tol*x.E);
        nfail = nfail + chk('state at the end (1 = open)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('source_above: defaults, source at 4409 V, 0.5 %% above: failure at kE*E0 = 40 kJ\n');
    try
        x = ref.source_above;
        r = run_case(setf(base, 'Vs', x.Vs, 'Tend', 16e-3));
        nfail = nfail + chk('failure: time after the opening [ms]', (t_state(r, 3) - t_open)*1e3, x.tf*1e3, tol*x.tf*1e3 + dt);
        nfail = nfail + chk('peak voltage [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('energy in the clamp E [J]', r.E(end), x.E, tol*x.E);
        % the failure comes at the end of the opening, with little current left: the arc energy is small
        % and follows the instant of the failure
        nfail = nfail + chk('energy in the arc E_f [J]', r.Ef(end), x.Ef, 5*tol*x.Ef);
        nfail = nfail + chk('state at the end (4 = failed open)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    % ------------------------------------------------------------------ trip and cooling
    fprintf('trip: internal overcurrent trip on a fault, 3 kV, 0.1 Ohm, 0.5 mH\n');
    try
        r = run_case(setf(base, 'R', 0.1, 'L', 0.5e-3, 'G', [0 1], 'Tend', 6e-3, ...
            'par', {'trip', 'simscape.enum.onoff.on'}));
        x = ref.trip;
        nfail = nfail + chk('opening: detection at 5 kA + 10 us [ms]', t_state(r, 2)*1e3, (x.tdet + 10e-6)*1e3, ...
            tol*x.tdet*1e3 + dt);
        nfail = nfail + chk('peak current [A]', max(r.i), x.ipk, tol*x.ipk);
        nfail = nfail + chk('energy absorbed by the clamp E [J]', r.E(end), x.E, tol*x.E);
        nfail = nfail + chk('state at the end (2 = open after a trip)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    G2 = [0 1; 8e-3 0; 30e-3 1; 38e-3 0];
    fprintf('cooling: two openings, tau_c = 20 ms\n');
    try
        r = run_case(setf(base, 'G', G2, 'Tend', 46e-3, 'par', {'tau_c', '20e-3'}));
        x = ref.cooling;
        nfail = nfail + chk('energy E at 30 ms [J]', at(r, r.E, 30e-3), x.E30, tol*x.E30);
        nfail = nfail + chk('energy E at the end [J]', r.E(end), x.Eend, tol*x.Eend);
        nfail = nfail + chk('state at the end (1 = open)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('two_shots: two openings, adiabatic\n');
    try
        r = run_case(setf(base, 'G', G2, 'Tend', 46e-3));
        x = ref.two_shots;
        nfail = nfail + chk('energy E at the end [J]', r.E(end), x.Eend, tol*x.Eend);
        nfail = nfail + chk('state at the end (1 = open)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    if nfail == 0
        fprintf('ALL CHECKS PASSED\n');
    else
        fprintf('%d CHECK(S) FAILED\n', nfail);
    end
end

% ================================================================================================ model
function r = run_case(c)
%RUN_CASE  Builds the circuit of the case c, runs it and returns the variables of the breaker.
    mdl = 'test_sscb_mdl';
    if bdIsLoaded(mdl)
        close_system(mdl, 0);
    end
    new_system(mdl);
    cleanup = onCleanup(@() close_system(mdl, 0));
    build_model(mdl, c);
    if c.h > 0
        set_param(mdl, 'StopTime', num2str(c.Tend, 17), 'SolverType', 'Fixed-step', ...
            'Solver', 'FixedStepDiscrete', 'FixedStep', num2str(c.h, 17));
    else
        set_param(mdl, 'StopTime', num2str(c.Tend, 17), 'Solver', 'ode15s', 'RelTol', '1e-6', 'MaxStep', '1e-5');
    end
    % the Simscape logging parameters exist only once the model has a Simscape block; the whole run is kept
    set_param(mdl, 'SimscapeLogType', 'all', 'SimscapeLogName', 'simlog', 'SimscapeLogLimitData', 'off');
    out = sim(mdl, 'ReturnWorkspaceOutputs', 'on');
    b = out.simlog.brk;
    r.t  = b.v.series.time;
    r.v  = b.v.series.values('V');
    r.i  = b.i.series.values('A');
    r.E  = b.E.series.values('J');
    r.Ef = b.E_f.series.values('J');
    r.u  = b.u.series.values('V');
    r.st = round(b.st.series.values('1'));
    if c.adj
        r.Eadj = out.simlog.adj.E.series.values('J');
    end
    r.M = squeeze(out.M).';           % the 6-by-1 signal M is saved as a 6-by-1-by-N array: one row per instant
    clear cleanup
end

function build_model(mdl, c)
%BUILD_MODEL  Vs+ - R - L - brk - Vs-, reference on Vs-; command G from steps; output M to the workspace.
    fl = 'fl_lib/Electrical/Electrical ';
    comp = library_block('nesl_utility', '^Simscape\s+Component$');
    sc = add_block('nesl_utility/Solver Configuration', [mdl '/solver'], 'Position', [40 300 80 330]);
    if c.h > 0
        % fixed step: the local solver of the benches of this library (backward Euler, fixed cost)
        set_param(sc, 'UseLocalSolver', 'on', 'LocalSolverChoice', 'NE_BACKWARD_EULER_ADVANCER', ...
            'LocalSolverSampleTime', num2str(c.h, 17), 'DoFixedCost', 'on', 'MaxNonlinIter', '5', ...
            'MaxModeIter', '2');
    end
    gnd = add_block([fl 'Elements/Electrical Reference'], [mdl '/ground'], 'Position', [120 380 140 400]);
    hg = pconn(gnd);
    add_line(mdl, pconn(sc), hg, 'autorouting', 'on');

    src = add_block([fl 'Sources/DC Voltage Source'], [mdl '/Vs'], 'Position', [100 150 140 190], ...
        'v0', num2str(c.Vs, 17));
    res = add_block([fl 'Elements/Resistor'], [mdl '/R'], 'R', num2str(c.R, 17), 'Position', [200 100 240 120]);
    ind = add_block([fl 'Elements/Inductor'], [mdl '/L'], 'l', num2str(c.L, 17), 'Position', [300 100 340 120]);
    ps = get_param(src, 'PortHandles');
    pr = get_param(res, 'PortHandles');
    pl = get_param(ind, 'PortHandles');

    brk = [mdl '/brk'];
    add_block(comp, brk, 'Position', [440 80 520 140]);
    set_component(brk, 'sscb.sscb');
    for k = 1:2:numel(c.par)
        set_param(brk, c.par{k}, c.par{k + 1});
    end
    [hp, hn, hG, hM] = sscb_ports(brk);

    add_line(mdl, ps.LConn(1), pr.LConn(1), 'autorouting', 'on');
    add_line(mdl, pr.RConn(1), pl.LConn(1), 'autorouting', 'on');
    add_line(mdl, pl.RConn(1), hp, 'autorouting', 'on');
    add_line(mdl, hn, hg, 'autorouting', 'on');
    add_line(mdl, ps.RConn(1), hg, 'autorouting', 'on');

    if c.adj
        % adjacent element: an sscb.sscb that stays open (G not connected: 0) and never fails, clamp at
        % 2 x 3750 V = 7.5 kV with 50 mOhm, leakage 0.1 uS
        adj = [mdl '/adj'];
        add_block(comp, adj, 'Position', [440 220 520 280]);
        set_component(adj, 'sscb.sscb');
        set_param(adj, 'Vnom', '3750', 'k_cl', '2', 'Rcl', '50e-3', 'Goff', '1e-7', ...
            'fail_mode', 'sscb.failure.none');
        [ap, an] = sscb_ports(adj);
        add_line(mdl, ap, hp, 'autorouting', 'on');
        add_line(mdl, an, hg, 'autorouting', 'on');
    end

    % command: the value G(1, 2) at the start, then steps at the instants G(k, 1) to the values G(k, 2)
    n = size(c.G, 1);
    add_block('simulink/Sources/Constant', [mdl '/G0'], 'Value', num2str(c.G(1, 2)), 'Position', [40 500 70 520]);
    s2p = add_block('nesl_utility/Simulink-PS Converter', [mdl '/G_ps'], 'Position', [300 500 330 520]);
    p2 = get_param(s2p, 'PortHandles');
    if n == 1
        add_line(mdl, 'G0/1', 'G_ps/1', 'autorouting', 'on');
    else
        add_block('simulink/Math Operations/Add', [mdl '/Gsum'], 'Inputs', repmat('+', 1, n), ...
            'Position', [200 490 230 490 + 30*n]);
        add_line(mdl, 'G0/1', 'Gsum/1', 'autorouting', 'on');
        for k = 2:n
            name = sprintf('Gstep%d', k - 1);
            add_block('simulink/Sources/Step', [mdl '/' name], 'Time', num2str(c.G(k, 1), 17), 'Before', '0', ...
                'After', num2str(c.G(k, 2) - c.G(k - 1, 2)), 'SampleTime', '0', ...
                'Position', [40 500 + 40*(k - 1) 70 520 + 40*(k - 1)]);
            add_line(mdl, [name '/1'], sprintf('Gsum/%d', k), 'autorouting', 'on');
        end
        add_line(mdl, 'Gsum/1', 'G_ps/1', 'autorouting', 'on');
    end
    add_line(mdl, p2.RConn(1), hG, 'autorouting', 'on');

    % output M
    p2s = add_block('nesl_utility/PS-Simulink Converter', [mdl '/M_ps'], 'Position', [600 30 630 50]);
    p3 = get_param(p2s, 'PortHandles');
    add_block('simulink/Sinks/To Workspace', [mdl '/M'], 'VariableName', 'M', 'SaveFormat', 'Array', ...
        'Position', [700 30 760 50]);
    add_line(mdl, hM, p3.LConn(1), 'autorouting', 'on');
    add_line(mdl, 'M_ps/1', 'M/1', 'autorouting', 'on');
end

function [hp, hn, hG, hM] = sscb_ports(blk)
%SSCB_PORTS  Port handles of an sscb.sscb block by their place: p left, n right, G bottom, M top.
    ph = get_param(blk, 'PortHandles');
    hs = [ph.LConn(:); ph.RConn(:)];
    assert(numel(hs) == 4, 'test_sscb: sscb.sscb has %d physical ports, 4 expected', numel(hs));
    xy = zeros(4, 2);
    for k = 1:4
        xy(k, :) = get_param(hs(k), 'Position');
    end
    [~, kp] = min(xy(:, 1));
    [~, kn] = max(xy(:, 1));
    [~, kM] = min(xy(:, 2));
    [~, kG] = max(xy(:, 2));
    assert(numel(unique([kp kn kM kG])) == 4, 'test_sscb: the ports of sscb.sscb are not one per side');
    hp = hs(kp);
    hn = hs(kn);
    hG = hs(kG);
    hM = hs(kM);
end

function set_component(blk, comp)
    try
        set_param(blk, 'ComponentPath', comp);
    catch
        try
            set_param(blk, 'SourceFile', comp);
        catch ME
            error('test_sscb: cannot load %s (%s); put library/foundation/semiconductors on the MATLAB path', ...
                comp, ME.message);
        end
    end
end

% ============================================================================================= helpers
function c = setf(c, varargin)
%SETF  Copy of the case c with the given fields replaced.
    for k = 1:2:numel(varargin)
        c.(varargin{k}) = varargin{k + 1};
    end
end

function y = at(r, x, tq)
%AT  Value of the logged variable x at the time tq (a variable-step log can repeat a time at events).
    [t, iu] = unique(r.t, 'last');
    y = interp1(t, x(iu), tq, 'linear');
end

function t = t_state(r, code)
%T_STATE  First instant at which the state M(1) is code (NaN when it never is).
    k = find(r.st == code, 1);
    if isempty(k)
        t = NaN;
    else
        t = r.t(k);
    end
end

function t = t_last(r, mask)
%T_LAST  Last instant at which mask is true (NaN when it never is).
    k = find(mask, 1, 'last');
    if isempty(k)
        t = NaN;
    else
        t = r.t(k);
    end
end

function f = failed(ME)
%FAILED  A case that stops with an error counts as one failed check.
    fprintf('  ERROR: %s\n', strrep(ME.message, newline, ' '));
    f = 1;
end

function f = chk(label, got, expected, tol)
    ok = abs(got - expected) <= tol;       % false for NaN
    if ok
        s = 'OK';
    else
        s = 'FAIL';
    end
    fprintf('  %-52s got %11.6g, expected %11.6g (+- %.3g)  %s\n', label, got, expected, tol, s);
    f = ~ok;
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
    assert(~isempty(b), 'test_sscb: no block matching %s in %s', name_regexp, lib);
    src = b{1};
end
