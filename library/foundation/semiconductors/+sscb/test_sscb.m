function [nfail, res] = test_sscb(tol, h, lib)
%TEST_SSCB  Simscape check of sscb.sscb, alone and on its bench sscb.bench, against check_sscb.py.
%
%   nfail = sscb.test_sscb            (library/foundation/semiconductors on the path, any folder)
%   nfail = sscb.test_sscb(tol)       relative tolerance, default 2e-3
%   nfail = sscb.test_sscb([], h)     the same cases with a fixed step h [s], for example 1e-6: Simscape
%                                     local solver, backward Euler, fixed cost with 5 nonlinear and 2 mode
%                                     iterations, as in the benches of this library. Default tolerance
%                                     2e-2; the instants may move by three steps and the energies of a
%                                     failed opening have a further allowance of h*V*I (see below)
%   nfail = sscb.test_sscb([], h, true)  the same cases with the blocks copied from the library
%                                     sscb_lib.slx, as in a model that uses it: it checks the library
%                                     that ssc_build wrote (h empty or 0 for the variable step)
%   [nfail, res] = sscb.test_sscb(...) also returns what was read from the log of each case, for a plot
%                                     or a closer look: res.normal.t, .v, .i (breaker voltage and
%                                     current), .E, .Eov, .imov, .iov, .st, .M, on the bench .vD3, .iD2
%                                     and, where the block is there, .Ecl, .icl (clamp), .Ebk, .ibk
%                                     (backup MOV), .Efw, .ifw (MOV across the load)
%
%   For each case a model is built in memory with Simscape Component blocks on the source files, so no
%   ssc_build is needed; with the third argument the blocks are the ones of sscb_lib.slx, found by
%   their source file. The model runs with ode15s (relative tolerance 1e-6, maximum step 10 us), or
%   with the local solver when a step h is given, and the variables are read from the Simscape log.
%
%   The block alone: a DC source of 2 kV, a resistor of 2/3 Ohm and an inductor of 2 mH in series with
%   sscb.sscb; the command G comes from Simulink steps (closed at 0, opened at 20 ms, closed again at
%   26 ms) and the output M goes to the workspace.
%     alone        defaults: opening, voltage profile and energy, output M, closing again
%     alone_neg    the same with the source reversed
%     alone_fail   mov_fail on, E_max = 0: the MOV opens at the opening; the breaker goes to its own
%                  limit k_ov*Vnom and stays open when it is commanded closed again
%   The bench sscb.bench with its defaults (I1 = 3000 A, E2 = 2 kV, 2 mH, 2/3 Ohm, breaker opened at
%   t5 = 35 ms), reference and solver on N:
%     normal       healthy breaker: conduction phase with I1, opening on E2, reverse voltage on D3
%     fail_start   mov_fail on, E_max = 0: the MOV opens at the opening
%     fail_mid     mov_fail on, E_max = 5 kJ: the MOV opens in the middle of the opening
%     fail_clamp   as fail_start with sscb.clamp (4 kV, 10 mOhm) between R and N: it stands for what
%                  breaks down next to the breaker and takes the current
%     fail_backup  as fail_start with a backup MOV across the breaker: sscb.mov between L and R,
%                  5320 V at 3000 A (4 kV at 10 A), alpha = 20
%     fail_freewheel  as fail_start with a freewheeling path with a threshold across the load:
%                  sscb.mov with its series diode from N to X, 2660 V at 3000 A, alpha = 20
%     normal_prot  healthy breaker with both protections on the bench: they must stay out
%   Each value is compared with the closed form printed by check_sscb.py, part G. One line per check is
%   printed; the function returns the number of failed checks.
%
%   With a fixed step the transitions of the mode chart are taken at the ends of the steps and backward
%   Euler takes the current at the end of each step: while the current falls against a voltage V the
%   energy comes out low by about h*V*I/2, I being the current at the start. The checks of those
%   energies allow h*V*I on top of the relative tolerance (0.6 % of the energy of a failed opening at
%   1 us, 8 % at 12.5 us).
%
%   How the log is read:
%   - the instant at which a current reaches zero is the first logged instant after the last one at
%     which it is above 1 mA. With a variable step that is the event located by the solver, while the
%     last instant above the threshold is an ordinary step before it (up to 10 us); with a fixed step
%     it is the end of the step in which the current reaches zero;
%   - the reverse voltage on D3 is read at the instant of the crest of the breaker voltage and not as
%     the minimum of the run. At t6 the source E2 falls to zero as an ideal step while the reactor
%     carries the leakage current of the open breaker (2 mA): with a variable step the load side goes
%     to -2 kV for a few nanoseconds (Ltun*Goff = 2 ns), with 4 nJ behind it;
%   - the current at a failure is the one of the last logged instant before the state becomes 2: with
%     a fixed step the first instant in that state is already one step without MOV.

    if nargin < 3 || isempty(lib)
        lib = false;                  % false: Simscape Component blocks on the source files
    end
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
    % check_sscb.py, part G (SI units)
    ref.alone      = struct('I0', 2991.7325, 'vpk', 3599.1856, 'tclear', 0.002698808, 'E', 11523.639, 'i_end', 2207.4774, 'st', 0);
    ref.alone_fail = struct('vpk', 20002.992, 'Eov', 9266.3967, 'tclear', 0.00031523069, 'i_end', 0.0019999987, 'st', 2);
    ref.normal     = struct('I0', 2976.9718, 'vpk', 3597.7315, 'tclear', 0.0026853813, 'E', 11408.759, 'vD3', 1603.6855, 'st', 1);
    ref.fail_start = struct('vpk', 20002.977, 'Eov', 9174.9927, 'tclear', 0.00031366623, 'vD3', 18008.931, 'st', 2);
    ref.fail_mid   = struct('tf', 0.00056105305, 'i_f', 2070.4172, 'vpk', 20002.07, 'E', 5000, 'Eov', 4531.3926, 'st', 2);
    ref.fail_clamp = struct('vpk', 6028.7697, 'Ecl', 6720.7122, 'tclear', 0.0012051943, 'vD3', 4028.7697, 'st', 2);
    ref.fail_backup    = struct('vpk', 5315.0656, 'Ep', 10385.718, 'tclear', 0.0015742528, 'vD3', 3321.0196, 'st', 2);
    ref.fail_freewheel = struct('vpk', 4656.5328, 'Ep', 5938.8899, 'tclear', 0.0017876999, 'vD3', 2656.5328, 'st', 2);

    fail0 = {'mov_fail', 'simscape.enum.onoff.on', 'E_max', '0'};
    dt = 2e-7 + 3*h;                  % absolute tolerance on the instants [s]: 0.2 us, plus three steps
    nfail = 0;
    res = struct();
    if h > 0
        fprintf('\ntest_sscb: local solver, backward Euler, step %g us, fixed cost (MATLAB %s)\n', h*1e6, version);
    else
        fprintf('\ntest_sscb: ode15s, RelTol 1e-6 (MATLAB %s)\n', version);
    end
    if lib
        was_loaded = bdIsLoaded('sscb_lib');
        try
            load_system('sscb_lib');
        catch ME
            error(['test_sscb: cannot load sscb_lib.slx (%s); build it with ssc_build sscb in ' ...
                'library/foundation/semiconductors and put that folder on the MATLAB path'], ME.message);
        end
        if ~was_loaded
            close_lib = onCleanup(@() close_system('sscb_lib', 0)); %#ok<NASGU>
        end
        fprintf('blocks copied from the library %s\n', get_param('sscb_lib', 'FileName'));
    end

    % =========================================================================== the block alone
    Vs = 2000;
    t_open = 20e-3;
    t_close = 26e-3;
    alone = struct('Vs', Vs, 'R', 2/3, 'L', 2e-3, 'G', [0 1; t_open 0; t_close 1], 'Tend', 30e-3, 'h', h, 'lib', lib);
    alone.par = {};

    fprintf('alone: 2 kV, 2/3 Ohm, 2 mH, closed at 0, opened at 20 ms, closed again at 26 ms\n');
    try
        r = run_alone(alone);
        res.alone = r;
        x = ref.alone;
        nfail = nfail + chk('current at the opening [A]', at(r, r.i, t_open), x.I0, tol*x.I0);
        nfail = nfail + chk('crest voltage [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('crest voltage over Vnom (k_cl = 1.8)', max(r.v)/2000, 1.8, 5e-3);
        nfail = nfail + chk('clearing time [ms]', (t_end(r, r.imov > 1e-3) - t_open)*1e3, x.tclear*1e3, ...
            (tol*x.tclear + dt)*1e3);
        nfail = nfail + chk('energy absorbed by the MOV, E [J]', r.E(end), x.E, tol*x.E);
        nfail = nfail + chk('voltage once the current is zero = source [V]', at(r, r.v, 25e-3), Vs, 0.1);
        nfail = nfail + chk('state before the closing command (1 = open)', st_at(r, t_close - 1e-4), 1, 0);
        nfail = nfail + chk('closed again: current at the end [A]', r.i(end), x.i_end, tol*x.i_end);
        nfail = nfail + chk('closed again: state at the end (0 = closed)', r.st(end), x.st, 0);
        nfail = nfail + chk('energy after a failure, E_ov [J]', r.Eov(end), 0, 1e-9);
        m_end = [r.st(end) r.i(end) r.v(end) r.E(end) r.Eov(end)];
        nfail = nfail + chk('output M at the end against [st i v E E_ov]', ...
            max(abs(r.M(end, :) - m_end)./max(1, abs(m_end))), 0, 1e-6);
        nfail = nfail + chk('output M(3): crest voltage [V]', max(r.M(:, 3)), x.vpk, tol*x.vpk);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('alone_neg: source reversed\n');
    try
        r = run_alone(setf(alone, 'Vs', -Vs));
        res.alone_neg = r;
        x = ref.alone;
        nfail = nfail + chk('crest voltage [V]', min(r.v), -x.vpk, tol*x.vpk);
        nfail = nfail + chk('energy absorbed by the MOV, E [J]', r.E(end), x.E, tol*x.E);
        nfail = nfail + chk('closed again: current at the end [A]', r.i(end), -x.i_end, tol*x.i_end);
        nfail = nfail + chk('closed again: state at the end (0 = closed)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('alone_fail: mov_fail on, E_max = 0, commanded closed again at 26 ms\n');
    try
        r = run_alone(setf(alone, 'par', fail0));
        res.alone_fail = r;
        x = ref.alone_fail;
        I0 = ref.alone.I0;
        nfail = nfail + chk('state before the opening (0 = closed)', st_at(r, t_open - 1e-4), 0, 0);
        nfail = nfail + chk('failure after the opening [us]', (t_state(r, 2) - t_open)*1e6, 0, dt*1e6);
        nfail = nfail + chk('peak voltage = k_ov*Vnom + R_ov*I0 [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('energy in the breaker without MOV, E_ov [J]', r.Eov(end), x.Eov, tol*x.Eov + h*x.vpk*I0);
        nfail = nfail + chk('energy taken by the MOV before it opens, E [J]', r.E(end), 0, 1 + 2*h*ref.alone.vpk*I0);
        nfail = nfail + chk('current at zero after [ms]', (t_end(r, r.iov > 1e-3) - t_open)*1e3, x.tclear*1e3, ...
            (tol*x.tclear + dt)*1e3);
        nfail = nfail + chk('commanded closed again: current at the end, leakage [A]', r.i(end), x.i_end, 1e-5);
        nfail = nfail + chk('commanded closed again: state at the end (2 = MOV failed)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    % ================================================================================ the bench
    t5 = 35e-3;                       % defaults of sscb.bench: the breaker opens
    tm = 7e-3;                        % middle of the conduction phase (I1 on from 2 to 12 ms)
    bench = struct('Tend', 42e-3, 'clamp', false, 'backup', false, 'freewheel', false, 'h', h, 'lib', lib);
    bench.par = {};
    I0 = ref.normal.I0;

    fprintf('normal: sscb.bench with its defaults, healthy breaker\n');
    try
        r = run_bench(bench);
        res.normal = r;
        x = ref.normal;
        nfail = nfail + chk('conduction phase: current in the breaker [A]', at(r, r.i, tm), 3000, tol*3000);
        nfail = nfail + chk('conduction phase: breaker voltage Ron*I1 [V]', at(r, r.v, tm), 3, tol*3);
        nfail = nfail + chk('conduction phase: current through D2, into E2 [A]', at(r, r.iD2, tm), 0, 1e-3);
        nfail = nfail + chk('current at the opening I0 [A]', at(r, r.i, t5), x.I0, tol*x.I0);
        nfail = nfail + chk('crest of the opening [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('clearing time [ms]', (t_end(r, r.imov > 1e-3) - t5)*1e3, x.tclear*1e3, ...
            (tol*x.tclear + dt)*1e3);
        nfail = nfail + chk('energy absorbed by the MOV, E [J]', r.E(end), x.E, tol*x.E);
        nfail = nfail + chk('breaker voltage after the opening = E2 - Vfd [V]', at(r, r.v, 38.5e-3), 1999, 0.5);
        nfail = nfail + chk('reverse voltage on D3 at the crest [V]', -at_crest(r, r.vD3), x.vD3, tol*x.vD3);
        nfail = nfail + chk('state at the end (1 = open)', r.st(end), x.st, 0);
        nfail = nfail + chk('energy after a failure, E_ov [J]', r.Eov(end), 0, 1e-9);
        m_end = [r.st(end) r.i(end) r.v(end) r.E(end) r.Eov(end)];
        nfail = nfail + chk('output M at the end against [st i v E E_ov]', ...
            max(abs(r.M(end, :) - m_end)./max(1, abs(m_end))), 0, 1e-6);
        nfail = nfail + chk('output M(3): crest voltage [V]', max(r.M(:, 3)), x.vpk, tol*x.vpk);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('fail_start: mov_fail on, E_max = 0: the MOV opens at the opening\n');
    try
        r = run_bench(setf(bench, 'par', fail0));
        res.fail_start = r;
        x = ref.fail_start;
        nfail = nfail + chk('state before t0 (1 = open, MOV in service)', st_at(r, 0.5e-3), 1, 0);
        nfail = nfail + chk('state in the conduction phase (0 = closed)', st_at(r, tm), 0, 0);
        nfail = nfail + chk('failure after the opening [us]', (t_state(r, 2) - t5)*1e6, 0, dt*1e6);
        nfail = nfail + chk('peak voltage = k_ov*Vnom + R_ov*I0 [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('energy in the breaker without MOV, E_ov [J]', r.Eov(end), x.Eov, tol*x.Eov + h*x.vpk*I0);
        nfail = nfail + chk('energy taken by the MOV before it opens, E [J]', r.E(end), 0, 1 + 2*h*ref.normal.vpk*I0);
        nfail = nfail + chk('current in the MOV once it has failed, largest [A]', max(abs(r.imov(r.st == 2))), 0, 1e-9);
        nfail = nfail + chk('current at zero after [ms]', (t_end(r, r.iov > 1e-3) - t5)*1e3, x.tclear*1e3, ...
            (tol*x.tclear + dt)*1e3);
        nfail = nfail + chk('reverse voltage on D3 [V]', -at_crest(r, r.vD3), x.vD3, tol*x.vD3);
        nfail = nfail + chk('state at the end (2 = MOV failed)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('fail_mid: mov_fail on, E_max = 5 kJ: the MOV opens in the middle of the opening\n');
    try
        r = run_bench(setf(bench, 'par', {'mov_fail', 'simscape.enum.onoff.on', 'E_max', '5e3'}));
        res.fail_mid = r;
        x = ref.fail_mid;
        tf = t_state(r, 2);
        nfail = nfail + chk('failure after the opening [ms]', (tf - t5)*1e3, x.tf*1e3, (tol*x.tf + dt)*1e3);
        % read one instant before the failure; the current falls by about 1.5 A/us while the MOV conducts
        nfail = nfail + chk('current at the failure [A]', before_state(r, r.i, 2), x.i_f, tol*x.i_f + 3*h*1.5e6);
        nfail = nfail + chk('peak voltage [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('energy in the MOV, E [J]', r.E(end), x.E, tol*x.E + 2*h*ref.normal.vpk*x.i_f);
        nfail = nfail + chk('energy in the breaker without MOV, E_ov [J]', r.Eov(end), x.Eov, tol*x.Eov + h*x.vpk*x.i_f);
        nfail = nfail + chk('state at the end (2 = MOV failed)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('fail_clamp: as fail_start with sscb.clamp (4 kV, 10 mOhm) between R and N\n');
    try
        r = run_bench(setf(bench, 'par', fail0, 'clamp', true));
        res.fail_clamp = r;
        x = ref.fail_clamp;
        nfail = nfail + chk('peak breaker voltage = E2 - Vfd + clamp [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('energy in the clamp [J]', r.Ecl(end), x.Ecl, tol*x.Ecl + h*x.vD3*I0);
        nfail = nfail + chk('energy in the breaker, E_ov [J]', r.Eov(end), 0, 1e-3);
        nfail = nfail + chk('reactor current at zero after [ms]', (t_end(r, r.icl < -1e-3) - t5)*1e3, x.tclear*1e3, ...
            (tol*x.tclear + dt)*1e3);
        nfail = nfail + chk('reverse voltage on D3 = clamp [V]', -at_crest(r, r.vD3), x.vD3, tol*x.vD3);
        nfail = nfail + chk('state at the end (2 = MOV failed)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('fail_backup: as fail_start with a backup MOV across the breaker (5320 V at 3000 A, alpha 20)\n');
    try
        r = run_bench(setf(bench, 'par', fail0, 'backup', true));
        res.fail_backup = r;
        x = ref.fail_backup;
        nfail = nfail + chk('peak breaker voltage: the backup MOV at I0 [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('energy in the backup MOV [J]', r.Ebk(end), x.Ep, tol*x.Ep + h*x.vpk*I0);
        nfail = nfail + chk('energy in the breaker, E_ov [J]', r.Eov(end), 0, 1e-3);
        nfail = nfail + chk('current at zero after [ms]', (t_end(r, r.ibk > 1e-3) - t5)*1e3, x.tclear*1e3, ...
            (tol*x.tclear + dt)*1e3);
        nfail = nfail + chk('reverse voltage on D3 [V]', -at_crest(r, r.vD3), x.vD3, tol*x.vD3);
        nfail = nfail + chk('state at the end (2 = MOV failed)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('fail_freewheel: as fail_start with a MOV and its diode across the load, N to X (2660 V at 3000 A)\n');
    try
        r = run_bench(setf(bench, 'par', fail0, 'freewheel', true));
        res.fail_freewheel = r;
        x = ref.fail_freewheel;
        nfail = nfail + chk('peak breaker voltage = E2 - Vfd + MOV at I0 [V]', max(r.v), x.vpk, tol*x.vpk);
        nfail = nfail + chk('energy in the MOV across the load [J]', r.Efw(end), x.Ep, tol*x.Ep + h*x.vD3*I0);
        nfail = nfail + chk('energy in the breaker, E_ov [J]', r.Eov(end), 0, 1e-3);
        nfail = nfail + chk('reactor current at zero after [ms]', (t_end(r, r.ifw > 1e-3) - t5)*1e3, x.tclear*1e3, ...
            (tol*x.tclear + dt)*1e3);
        nfail = nfail + chk('reverse voltage on D3 = MOV - Vfd [V]', -at_crest(r, r.vD3), x.vD3, tol*x.vD3);
        nfail = nfail + chk('state at the end (2 = MOV failed)', r.st(end), x.st, 0);
    catch ME
        nfail = nfail + failed(ME);
    end

    fprintf('normal_prot: healthy breaker with the backup MOV and the MOV across the load on the bench\n');
    try
        r = run_bench(setf(bench, 'backup', true, 'freewheel', true));
        res.normal_prot = r;
        x = ref.normal;
        nfail = nfail + chk('energy absorbed by the MOV of the breaker, E [J]', r.E(end), x.E, tol*x.E);
        nfail = nfail + chk('energy in the backup MOV [J]', r.Ebk(end), 0, 1e-6);
        nfail = nfail + chk('energy in the MOV across the load [J]', r.Efw(end), 0, 1e-6);
    catch ME
        nfail = nfail + failed(ME);
    end

    if nfail == 0
        fprintf('ALL CHECKS PASSED\n');
    else
        fprintf('%d CHECK(S) FAILED\n', nfail);
    end
end

% =============================================================================================== models
function r = run_alone(c)
%RUN_ALONE  Vs+ - R - L - brk - Vs-, reference on Vs-; command G from steps; output M to the workspace.
    mdl = 'test_sscb_mdl';
    cleanup = new_model(mdl); %#ok<NASGU>
    fl = 'fl_lib/Electrical/Electrical ';
    hg = solver_and_reference(mdl, c.h);

    src = add_block([fl 'Sources/DC Voltage Source'], [mdl '/Vs'], 'Position', [100 150 140 190], ...
        'v0', num2str(c.Vs, 17));
    res = add_block([fl 'Elements/Resistor'], [mdl '/R'], 'R', num2str(c.R, 17), 'Position', [200 100 240 120]);
    ind = add_block([fl 'Elements/Inductor'], [mdl '/L'], 'l', num2str(c.L, 17), 'Position', [300 100 340 120]);
    ps = get_param(src, 'PortHandles');
    pr = get_param(res, 'PortHandles');
    pl = get_param(ind, 'PortHandles');

    brk = [mdl '/brk'];
    component_block(brk, 'sscb.sscb', [440 80 520 140], c.par, c.lib);
    [hp, hn, hG, hM] = ports_by_side(brk);

    add_line(mdl, ps.LConn(1), pr.LConn(1), 'autorouting', 'on');
    add_line(mdl, pr.RConn(1), pl.LConn(1), 'autorouting', 'on');
    add_line(mdl, pl.RConn(1), hp, 'autorouting', 'on');
    add_line(mdl, hn, hg, 'autorouting', 'on');
    add_line(mdl, ps.RConn(1), hg, 'autorouting', 'on');

    % command: the value G(1, 2) at the start, then steps at the instants G(k, 1) to the values G(k, 2)
    n = size(c.G, 1);
    add_block('simulink/Sources/Constant', [mdl '/G0'], 'Value', num2str(c.G(1, 2)), 'Position', [40 500 70 520]);
    s2p = add_block('nesl_utility/Simulink-PS Converter', [mdl '/G_ps'], 'Position', [300 500 330 520]);
    p2 = get_param(s2p, 'PortHandles');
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
    add_line(mdl, p2.RConn(1), hG, 'autorouting', 'on');
    to_workspace(mdl, hM);

    out = run_model(mdl, c);
    r = read_breaker(out.simlog.brk);
    r.M = squeeze(out.M).';           % the 5-by-1 signal M is saved as a 5-by-1-by-N array: one row per instant
end

function r = run_bench(c)
%RUN_BENCH  sscb.bench with the reference and the solver on N and the output M to the workspace. With
%   c.clamp, sscb.clamp between R (its port p) and N; with c.backup, sscb.mov between L (p) and R; with
%   c.freewheel, sscb.mov with its series diode between N (p) and X.
    mdl = 'test_sscb_mdl';
    cleanup = new_model(mdl); %#ok<NASGU>
    hg = solver_and_reference(mdl, c.h);

    bench = [mdl '/bench'];
    component_block(bench, 'sscb.bench', [240 100 400 220], c.par, c.lib);
    [hL, hR, hX, hN, hM] = bench_ports(bench);
    add_line(mdl, hN, hg, 'autorouting', 'on');
    if c.clamp
        cl = [mdl '/clamp'];
        component_block(cl, 'sscb.clamp', [500 260 560 300], {}, c.lib);
        pc = get_param(cl, 'PortHandles');
        add_line(mdl, hR, pc.LConn(1), 'autorouting', 'on');
        add_line(mdl, pc.RConn(1), hg, 'autorouting', 'on');
    end
    if c.backup
        bk = [mdl '/backup'];
        component_block(bk, 'sscb.mov', [290 20 350 60], {'Vref', '5320'}, c.lib);
        pb = get_param(bk, 'PortHandles');
        add_line(mdl, hL, pb.LConn(1), 'autorouting', 'on');
        add_line(mdl, pb.RConn(1), hR, 'autorouting', 'on');
    end
    if c.freewheel
        fw = [mdl '/freewheel'];
        component_block(fw, 'sscb.mov', [500 340 560 380], {'series_diode', 'simscape.enum.onoff.on'}, c.lib);
        pf = get_param(fw, 'PortHandles');
        add_line(mdl, pf.LConn(1), hg, 'autorouting', 'on');
        add_line(mdl, pf.RConn(1), hX, 'autorouting', 'on');
    end
    to_workspace(mdl, hM);

    out = run_model(mdl, c);
    r = read_breaker(out.simlog.bench.brk);
    r.vD3 = out.simlog.bench.D3.v.series.values('V');
    r.iD2 = out.simlog.bench.D2.i.series.values('A');
    if c.clamp
        r.Ecl = out.simlog.clamp.E.series.values('J');
        r.icl = out.simlog.clamp.i_cl.series.values('A');
    end
    if c.backup
        r.Ebk = out.simlog.backup.E.series.values('J');
        r.ibk = out.simlog.backup.i_fwd.series.values('A');
    end
    if c.freewheel
        r.Efw = out.simlog.freewheel.E.series.values('J');
        r.ifw = out.simlog.freewheel.i_fwd.series.values('A');
    end
    r.M = squeeze(out.M).';
end

function cleanup = new_model(mdl)
    if bdIsLoaded(mdl)
        close_system(mdl, 0);
    end
    new_system(mdl);
    cleanup = onCleanup(@() close_system(mdl, 0));
end

function hg = solver_and_reference(mdl, h)
%SOLVER_AND_REFERENCE  Solver Configuration and Electrical Reference; returns the port of the reference.
    sc = add_block('nesl_utility/Solver Configuration', [mdl '/solver'], 'Position', [40 300 80 330]);
    if h > 0
        % fixed step: the local solver of the benches of this library (backward Euler, fixed cost)
        set_param(sc, 'UseLocalSolver', 'on', 'LocalSolverChoice', 'NE_BACKWARD_EULER_ADVANCER', ...
            'LocalSolverSampleTime', num2str(h, 17), 'DoFixedCost', 'on', 'MaxNonlinIter', '5', ...
            'MaxModeIter', '2');
    end
    gnd = add_block('fl_lib/Electrical/Electrical Elements/Electrical Reference', [mdl '/ground'], ...
        'Position', [120 380 140 400]);
    hg = pconn(gnd);
    add_line(mdl, pconn(sc), hg, 'autorouting', 'on');
end

function component_block(blk, comp, pos, par, lib)
%COMPONENT_BLOCK  Block of the component comp with the parameters par: a Simscape Component block on
%   its source file or, with lib, a copy of its block of sscb_lib.slx.
    if lib
        add_block(sscb_lib_block(comp), blk, 'Position', pos);
    else
        src = library_block('nesl_utility', '^Simscape\s+Component$');
        add_block(src, blk, 'Position', pos);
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
    for k = 1:2:numel(par)
        set_param(blk, par{k}, par{k + 1});
    end
end

function src = sscb_lib_block(comp)
%SSCB_LIB_BLOCK  Path of the block of sscb_lib.slx made from the component comp. It is found by its
%   source file, because the names of the blocks are the titles of the components, with line breaks.
    b = find_system('sscb_lib', 'SearchDepth', 1, 'Type', 'block');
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
    assert(nnz(k) == 1, 'test_sscb: sscb_lib.slx has %d blocks of %s, 1 expected; build it again (ssc_build sscb)', ...
        nnz(k), comp);
    src = b{k};
end

function to_workspace(mdl, hM)
%TO_WORKSPACE  Output M of a block to the workspace variable M.
    p2s = add_block('nesl_utility/PS-Simulink Converter', [mdl '/M_ps'], 'Position', [600 30 630 50]);
    p3 = get_param(p2s, 'PortHandles');
    add_block('simulink/Sinks/To Workspace', [mdl '/M'], 'VariableName', 'M', 'SaveFormat', 'Array', ...
        'Position', [700 30 760 50]);
    add_line(mdl, hM, p3.LConn(1), 'autorouting', 'on');
    add_line(mdl, 'M_ps/1', 'M/1', 'autorouting', 'on');
end

function out = run_model(mdl, c)
    if c.h > 0
        set_param(mdl, 'StopTime', num2str(c.Tend, 17), 'SolverType', 'Fixed-step', ...
            'Solver', 'FixedStepDiscrete', 'FixedStep', num2str(c.h, 17));
    else
        set_param(mdl, 'StopTime', num2str(c.Tend, 17), 'Solver', 'ode15s', 'RelTol', '1e-6', 'MaxStep', '1e-5');
    end
    % the Simscape logging parameters exist only once the model has a Simscape block; the whole run is kept
    set_param(mdl, 'SimscapeLogType', 'all', 'SimscapeLogName', 'simlog', 'SimscapeLogLimitData', 'off');
    out = sim(mdl, 'ReturnWorkspaceOutputs', 'on');
end

function r = read_breaker(b)
%READ_BREAKER  Variables of an sscb.sscb from its node of the Simscape log.
    r.t    = b.v.series.time;
    r.v    = b.v.series.values('V');
    r.i    = b.i.series.values('A');
    r.E    = b.E.series.values('J');
    r.Eov  = b.E_ov.series.values('J');
    r.imov = b.i_mov.series.values('A');
    r.iov  = b.i_ov.series.values('A');
    r.st   = round(b.st.series.values('1'));
end

function [hL, hR, hX, hN, hM] = bench_ports(blk)
%BENCH_PORTS  Port handles of sscb.bench by their place: L left, R and X right (R above X), N bottom,
%   M top.
    ph = get_param(blk, 'PortHandles');
    hs = [ph.LConn(:); ph.RConn(:)];
    assert(numel(hs) == 5, 'test_sscb: %s has %d physical ports, 5 expected', blk, numel(hs));
    xy = zeros(5, 2);
    for k = 1:5
        xy(k, :) = get_param(hs(k), 'Position');
    end
    [~, kl] = min(xy(:, 1));
    [~, kt] = min(xy(:, 2));
    [~, kb] = max(xy(:, 2));
    kr = setdiff(1:5, [kl kt kb]);                  % the two ports of the right side
    assert(numel(kr) == 2 && all(xy(kr, 1) == max(xy(:, 1))), 'test_sscb: the ports of %s are not where expected', blk);
    [~, o] = sort(xy(kr, 2));
    hL = hs(kl);
    hR = hs(kr(o(1)));
    hX = hs(kr(o(2)));
    hN = hs(kb);
    hM = hs(kt);
end

function [hl, hr, hb, ht] = ports_by_side(blk)
%PORTS_BY_SIDE  Port handles of a block with one physical port per side: left, right, bottom, top
%   (sscb.sscb: p, n, G, M).
    ph = get_param(blk, 'PortHandles');
    hs = [ph.LConn(:); ph.RConn(:)];
    assert(numel(hs) == 4, 'test_sscb: %s has %d physical ports, 4 expected', blk, numel(hs));
    xy = zeros(4, 2);
    for k = 1:4
        xy(k, :) = get_param(hs(k), 'Position');
    end
    [~, kl] = min(xy(:, 1));
    [~, kr] = max(xy(:, 1));
    [~, kt] = min(xy(:, 2));
    [~, kb] = max(xy(:, 2));
    assert(numel(unique([kl kr kt kb])) == 4, 'test_sscb: the ports of %s are not one per side', blk);
    hl = hs(kl);
    hr = hs(kr);
    hb = hs(kb);
    ht = hs(kt);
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

function s = st_at(r, tq)
%ST_AT  State code at the time tq: the one of the last logged instant not after tq.
    k = find(r.t <= tq, 1, 'last');
    if isempty(k)
        s = NaN;
    else
        s = r.st(k);
    end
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

function t = t_end(r, mask)
%T_END  Instant at which mask stops being true for the last time: the first logged instant after the last
%   one at which it is true (NaN when it never is; the last instant of the run when it is still true there).
    k = find(mask, 1, 'last');
    if isempty(k)
        t = NaN;
    else
        t = r.t(min(k + 1, numel(r.t)));
    end
end

function y = at_crest(r, x)
%AT_CREST  Value of the logged variable x at the instant of the largest breaker voltage.
    [~, k] = max(abs(r.v));
    y = x(k);
end

function y = before_state(r, x, code)
%BEFORE_STATE  Value of the logged variable x at the last instant before the state becomes code for the
%   first time (NaN when it never does, or when it is code from the start).
    k = find(r.st == code, 1);
    if isempty(k) || k < 2
        y = NaN;
    else
        y = x(k - 1);
    end
end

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
