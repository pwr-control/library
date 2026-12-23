function [nfail, res] = test_fuse(tol, h, lib)
%TEST_FUSE  Simscape check of fuse.fuse against the exact solution of check_fuse.py.
%
%   nfail = fuse.test_fuse            (library/foundation/semiconductors on the path, any folder)
%   nfail = fuse.test_fuse(tol)       relative tolerance, default 2e-3
%   nfail = fuse.test_fuse([], h)     the same cases with a fixed step h [s], for example 1e-6: Simscape
%                                     local solver, backward Euler, fixed cost with 5 nonlinear and 2 mode
%                                     iterations, as in the benches of this library. Default tolerance
%                                     2e-2; the instants may move by three steps. The two slow points of
%                                     the time-current curve are left out
%   nfail = fuse.test_fuse([], h, true)  the same cases with the block copied from the library
%                                     fuse_lib.slx, as in a model that uses it (h empty or 0 for the
%                                     variable step)
%   [nfail, res] = fuse.test_fuse(...) also returns what was read from the log of each case, for a plot:
%                                     res.short.t, .v, .i, .st, .w, .i2t, .E, .M ...
%
%   For each case a model is built in memory: a source in series with a resistor, an inductor, a diode
%   where it is asked, and the fuse with its default parameters (Eaton Bussmann 170M7532). No ssc_build
%   is needed: the fuse is a Simscape Component block on the source file; with the third argument it is
%   the one of fuse_lib.slx. The model runs with ode15s (relative tolerance 1e-6), or with the local
%   solver when a step h is given; the variables are read from the Simscape log, the output M from the
%   workspace.
%     curve      constant current of 44.9, 22.3, 16.2 and 6.36 kA from a 100 V source: melting time
%     short      1250 V, 100 kA of prospective current, power factor 0.15, closed at 40 degrees: the
%                clearing test of the datasheet, which has a total I2t of 11e6 A^2*s
%     short_neg  the same closed at 220 degrees: everything with the other sign
%     hot        as short, on a fuse that carried its rated current before
%     diode      as short, with a diode in series that stands for a thyristor: one half-wave
%     slow       20.5 kA of prospective current, closed at 80 degrees: melts in the third half-wave
%     rated      rated current for 0.1 s: the fuse does not melt, M(5) counts one half-wave
%     fit        fuse.fuse_fit on the datasheet of the default fuse gives the default parameters
%   One line per check is printed; the function returns the number of failed checks.

    if nargin < 3 || isempty(lib)
        lib = false;                  % false: a Simscape Component block on the source file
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
    % check_fuse.py, part E (SI units): melting time and current, clearing time, I2t of the last pulse and
    % of the arc, energy of the arc, peak voltage
    ref.short = struct('tm', 0.0018871119, 'im', 67078.312, 'tc', 0.0061670846, 'Wpulse', 11002863, ...
        'Warc', 8375645.9, 'E_arc', 354442.48, 'vpk', 2056.7078);
    ref.hot   = struct('tm', 0.0017073295, 'im', 59949.988, 'tc', 0.0059033964, 'Wpulse', 8221312, ...
        'Warc', 6319966, 'E_arc', 304254.3, 'vpk', 2055.995);
    ref.diode = struct('tm', 0.0018925113, 'im', 66950.848, 'tc', 0.006137209, 'Wpulse', 10809600, ...
        'Warc', 8179789.9, 'E_arc', 348358.81, 'vpk', 2056.6951);
    ref.slow  = struct('tm', 0.024997067, 'im', 29173.637, 'tc', 0.027238545, 'Wpulse', 2774981.9, ...
        'Warc', 698545.92, 'E_arc', 71301.683, 'vpk', 2052.9174);
    ref.rated = struct('w', 0.0079648772, 'Wpulse', 32396.465);
    ref.curve = struct('t1', 0.0015673551, 't2', 0.022507815, 't3', 1.0132797, 't4', 101.53721);

    dt = 2e-7 + 3*h;                  % absolute tolerance on the instants [s]: 0.2 us, plus three steps
    nfail = 0;
    res = struct();
    if h > 0
        fprintf('\ntest_fuse: local solver, backward Euler, step %g us, fixed cost (MATLAB %s)\n', h*1e6, version);
    else
        fprintf('\ntest_fuse: ode15s, RelTol 1e-6 (MATLAB %s)\n', version);
    end
    if lib
        was_loaded = bdIsLoaded('fuse_lib');
        try
            load_system('fuse_lib');
        catch ME
            error(['test_fuse: cannot load fuse_lib.slx (%s); build it with ssc_build fuse in ' ...
                'library/foundation/semiconductors and put that folder on the MATLAB path'], ME.message);
        end
        if ~was_loaded
            close_lib = onCleanup(@() close_system('fuse_lib', 0)); %#ok<NASGU>
        end
        fprintf('block copied from the library %s\n', get_param('fuse_lib', 'FileName'));
    end

    % ================================================================ time-current curve, constant current
    fprintf('curve: constant current, 100 V source and a resistor\n');
    I = [44.9e3 22.3e3 16.2e3 6.36e3];
    for k = 1:numel(I)
        tm = ref.curve.(sprintf('t%d', k));
        if h > 0 && tm > 0.1
            continue
        end
        c = struct('Vdc', 100, 'R', 100/I(k) - 86.4e-6, 'L', 0, 'diode', false, 'Tend', 1.2*tm, ...
            'step', tm/1000, 'h', h, 'lib', lib, 'par', {{}});
        try
            r = run_case(c);
            res.(sprintf('curve%d', k)) = r;
            nfail = nfail + chk(sprintf('%g kA: melting time [s]', I(k)/1e3), t_state(r, 1), tm, tol*tm + dt);
            nfail = nfail + chk(sprintf('%g kA: open at the end, voltage of the source [V]', I(k)/1e3), ...
                r.v(end)*(r.st(end) == 2), 100, 0.1);
        catch ME
            nfail = nfail + failed(ME);
        end
    end

    % =================================================================================== short circuits
    Z = 1250/100e3;
    short = struct('Vac', 1250, 'angle', 40, 'R', 0.15*Z, 'L', sqrt(1 - 0.15^2)*Z/(2*pi*50), 'diode', false, ...
        'Tend', 9e-3, 'step', 1e-5, 'h', h, 'lib', lib, 'par', {{}});
    cases = {'short', short, 1, 'clearing test of the datasheet'
             'short_neg', setf(short, 'angle', 220), -1, 'closed at 220 degrees'
             'hot', setf(short, 'par', {'I0', '1800'}), 1, 'rated current before the short circuit'
             'diode', setf(short, 'diode', true), 1, 'a diode in series'
             'slow', setf(short, 'angle', 80, 'R', 0.15*1250/20.5e3, 'L', sqrt(1 - 0.15^2)*1250/20.5e3/(2*pi*50), ...
                 'Tend', 32e-3), 1, '20.5 kA, melts in the third half-wave'};
    for k = 1:size(cases, 1)
        [name, c, s, what] = cases{k, :};
        fprintf('%s: %s\n', name, what);
        if strcmp(name, 'short_neg')
            x = ref.short;
        else
            x = ref.(name);
        end
        try
            r = run_case(c);
            res.(name) = r;
            nfail = nfail + chk('melting time [ms]', t_state(r, 1)*1e3, x.tm*1e3, (tol*x.tm + dt)*1e3);
            nfail = nfail + chk('current at the melting [A]', s*at(r, r.i, t_state(r, 1)), x.im, tol*x.im);
            nfail = nfail + chk('open after [ms]', t_state(r, 2)*1e3, x.tc*1e3, (tol*x.tc + dt)*1e3);
            nfail = nfail + chk('peak voltage of the fuse [V]', max(s*r.v), x.vpk, tol*x.vpk);
            nfail = nfail + chk('I2t of the last pulse, M(5) [A^2*s]', r.M(end, 5), x.Wpulse, tol*x.Wpulse);
            nfail = nfail + chk('I2t of the arc, M(6) [A^2*s]', r.M(end, 6), x.Warc, tol*x.Warc);
            nfail = nfail + chk('energy of the arc, M(7) [J]', r.M(end, 7), x.E_arc, tol*x.E_arc);
            nfail = nfail + chk('state at the end (2 = open)', r.st(end), 2, 0);
            nfail = nfail + chk('current of the open fuse, largest [A]', max(abs(r.i(r.st == 2))), 0, ...
                2.5e-3 + 1e3*h/1e-6);
            if ~c.diode
                e = sqrt(2)*c.Vac*sin(2*pi*50*r.t(end) + c.angle*pi/180);
                nfail = nfail + chk('voltage at the end = source [V]', r.v(end), e, 1);
            end
        catch ME
            nfail = nfail + failed(ME);
        end
    end

    % ==================================================================================== rated current
    fprintf('rated: 1800 A for 0.1 s\n');
    try
        Z = 1250/1800;
        r = run_case(setf(short, 'angle', acosd(0.15), 'R', 0.15*Z, 'L', sqrt(1 - 0.15^2)*Z/(2*pi*50), 'Tend', 0.1));
        res.rated = r;
        nfail = nfail + chk('state, largest (0 = intact)', max(r.st), 0, 0);
        nfail = nfail + chk('heating at the end, M(4)', r.M(end, 4), ref.rated.w, tol*ref.rated.w);
        nfail = nfail + chk('I2t of one half-wave, M(5) at the end [A^2*s]', r.M(end, 5), ref.rated.Wpulse, ...
            tol*ref.rated.Wpulse);
        nfail = nfail + chk('I2t and energy of the arc, M(6) and M(7)', max(abs(r.M(end, 6:7))), 0, 1e-9);
        m = [r.st(end) r.i(end) r.v(end) r.w(end)];
        nfail = nfail + chk('output M(1:4) at the end against [st i v w]', max(abs(r.M(end, 1:4) - m)), 0, ...
            1e-6*max(1, abs(m(2))));
    catch ME
        nfail = nfail + failed(ME);
    end

    % =============================================================================== parameters of the block
    fprintf('fit: fuse.fuse_fit on the datasheet of the default fuse\n');
    try
        t = [0.1 0.3 1 2 3 5 7 10 14 20 30 40 70 100 300 1e3 3e3 1e4 3e4 1e5 3e5 1e6]*1e-3;
        i = [130 78 44.9 34.1 29.4 25.1 23.4 22.3 21.5 21 20.4 20 19.5 19.2 18 16.2 13.9 11.3 8.73 6.36 4.82 3.73]*1e3;
        p = fuse.fuse_fit(1800, 1.7e6, 11e6, 1250, 280, t, i);
        a = [4.644e-5 1.376e-3 6.684e-3 1.351e-3 6.075e-3 2.592e-2 0.2202];
        tau = [1e-4 1.308e-3 1.71e-2 0.2236 2.924 38.24 500];
        nfail = nfail + chk('a: largest relative difference from the default', max(abs(p.a./a - 1)), 0, 1e-3);
        nfail = nfail + chk('tau: largest relative difference from the default', max(abs(p.tau./tau - 1)), 0, 1e-3);
        nfail = nfail + chk('U_arc [V]', p.U_arc, 2050, 2);
        nfail = nfail + chk('R [uOhm]', p.R*1e6, 86.4, 0.1);
        p = fuse.fuse_fit(1800, 1.7e6, [], [], 280, t, i, [], 'curve');
        d = 1800./sqrt((1 - exp(-t(:)./p.tau))*p.a.') - i(:);
        nfail = nfail + chk('choice curve: largest error over the points [%]', max(abs(d./i(:)))*100, 0, 2);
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
function r = run_case(c)
%RUN_CASE  Source - R - L (when not zero) - diode (when asked) - fuse, reference on the return; output M to
%   the workspace. The source is c.Vdc volts, or c.Vac volts RMS at 50 Hz closed at c.angle degrees.
    mdl = 'test_fuse_mdl';
    cleanup = new_model(mdl); %#ok<NASGU>
    fl = 'fl_lib/Electrical/Electrical ';
    hg = solver_and_reference(mdl, c.h);

    if isfield(c, 'Vdc')
        src = add_block([fl 'Sources/DC Voltage Source'], [mdl '/source'], 'Position', [100 150 140 190], ...
            'v0', num2str(c.Vdc, 17));
    else
        src = add_block([fl 'Sources/AC Voltage Source'], [mdl '/source'], 'Position', [100 150 140 190], ...
            'amp', num2str(sqrt(2)*c.Vac, 17), 'shift', num2str(c.angle, 17), 'frequency', '50');
    end
    ps = get_param(src, 'PortHandles');
    add_line(mdl, ps.RConn(1), hg, 'autorouting', 'on');
    last = ps.LConn(1);
    chain = {'R', [fl 'Elements/Resistor'], {'R', num2str(c.R, 17)}};
    if c.L > 0
        chain(end + 1, :) = {'L', [fl 'Elements/Inductor'], {'l', num2str(c.L, 17)}};
    end
    if c.diode
        chain(end + 1, :) = {'diode', [fl 'Elements/Diode'], {'Vf', '1', 'Ron', '0.2e-3', 'Goff', '1e-8'}};
    end
    for k = 1:size(chain, 1)
        b = add_block(chain{k, 2}, [mdl '/' chain{k, 1}], 'Position', [100 + 100*k 100 140 + 100*k 120], ...
            chain{k, 3}{:});
        pb = get_param(b, 'PortHandles');
        add_line(mdl, last, pb.LConn(1), 'autorouting', 'on');
        last = pb.RConn(1);
    end
    blk = [mdl '/fuse'];
    component_block(blk, 'fuse.fuse', [540 80 620 140], c.par, c.lib);
    [hp, hn, hM] = fuse_ports(blk);
    add_line(mdl, last, hp, 'autorouting', 'on');
    add_line(mdl, hn, hg, 'autorouting', 'on');
    to_workspace(mdl, hM);

    out = run_model(mdl, c);
    b = out.simlog.fuse;
    r.t   = b.v.series.time;
    r.v   = b.v.series.values('V');
    r.i   = b.i.series.values('A');
    r.w   = b.w.series.values('1');
    r.st  = round(b.st.series.values('1'));
    r.i2t = b.i2t.series.values('A^2*s');
    r.E   = b.E_arc.series.values('J');
    r.M   = squeeze(out.M).';         % the 7-by-1 signal M is saved as a 7-by-1-by-N array: one row per instant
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
%   its source file or, with lib, a copy of the only block of fuse_lib.slx.
    if lib
        b = find_system('fuse_lib', 'SearchDepth', 1, 'Type', 'block');
        assert(numel(b) == 1, ...
            'test_fuse: fuse_lib.slx has %d blocks, 1 expected; build it again (ssc_build fuse)', numel(b));
        add_block(b{1}, blk, 'Position', pos);
    else
        src = library_block('nesl_utility', '^Simscape\s+Component$');
        add_block(src, blk, 'Position', pos);
        try
            set_param(blk, 'ComponentPath', comp);
        catch
            try
                set_param(blk, 'SourceFile', comp);
            catch ME
                error('test_fuse: cannot load %s (%s); put library/foundation/semiconductors on the MATLAB path', ...
                    comp, ME.message);
            end
        end
    end
    for k = 1:2:numel(par)
        set_param(blk, par{k}, par{k + 1});
    end
end

function to_workspace(mdl, hM)
%TO_WORKSPACE  Output M of the block to the workspace variable M.
    p2s = add_block('nesl_utility/PS-Simulink Converter', [mdl '/M_ps'], 'Position', [700 30 730 50]);
    p3 = get_param(p2s, 'PortHandles');
    add_block('simulink/Sinks/To Workspace', [mdl '/M'], 'VariableName', 'M', 'SaveFormat', 'Array', ...
        'Position', [800 30 860 50]);
    add_line(mdl, hM, p3.LConn(1), 'autorouting', 'on');
    add_line(mdl, 'M_ps/1', 'M/1', 'autorouting', 'on');
end

function out = run_model(mdl, c)
    if c.h > 0
        set_param(mdl, 'StopTime', num2str(c.Tend, 17), 'SolverType', 'Fixed-step', ...
            'Solver', 'FixedStepDiscrete', 'FixedStep', num2str(c.h, 17));
    else
        set_param(mdl, 'StopTime', num2str(c.Tend, 17), 'Solver', 'ode15s', 'RelTol', '1e-6', ...
            'MaxStep', num2str(c.step, 17));
    end
    % the Simscape logging parameters exist only once the model has a Simscape block; the whole run is kept
    set_param(mdl, 'SimscapeLogType', 'all', 'SimscapeLogName', 'simlog', 'SimscapeLogLimitData', 'off');
    out = sim(mdl, 'ReturnWorkspaceOutputs', 'on');
end

function [hp, hn, hM] = fuse_ports(blk)
%FUSE_PORTS  Port handles of fuse.fuse by their place: p left, n right, M top.
    ph = get_param(blk, 'PortHandles');
    hs = [ph.LConn(:); ph.RConn(:)];
    assert(numel(hs) == 3, 'test_fuse: %s has %d physical ports, 3 expected', blk, numel(hs));
    xy = zeros(3, 2);
    for k = 1:3
        xy(k, :) = get_param(hs(k), 'Position');
    end
    [~, kl] = min(xy(:, 1));
    [~, kr] = max(xy(:, 1));
    kt = setdiff(1:3, [kl kr]);
    assert(numel(kt) == 1 && xy(kt, 2) == min(xy(:, 2)), 'test_fuse: the ports of %s are not where expected', blk);
    hp = hs(kl);
    hn = hs(kr);
    hM = hs(kt);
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
%T_STATE  First instant at which the state M(1) is code or a later one (NaN when it never is): an arc that
%   lasts no time leaves no instant with the state 1.
    k = find(r.st >= code, 1);
    if isempty(k)
        t = NaN;
    else
        t = r.t(k);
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
    assert(~isempty(b), 'test_fuse: no block matching %s in %s', name_regexp, lib);
    src = b{1};
end
