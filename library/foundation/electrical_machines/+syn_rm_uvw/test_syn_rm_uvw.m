function nfail = test_syn_rm_uvw(tol, h)
%TEST_SYN_RM_UVW  Simscape check of syn_rm_uvw and of pmsm_uvw_with_harmonics_3, which has the same ports.
%
%   nfail = syn_rm_uvw.test_syn_rm_uvw        (library on the path, any folder)
%   nfail = syn_rm_uvw.test_syn_rm_uvw(tol)   relative tolerance, default 1e-3
%   nfail = syn_rm_uvw.test_syn_rm_uvw([], h) the same with a fixed step h [s], for example 1e-5: Simscape local solver,
%                                             backward Euler, fixed cost with 3 nonlinear iterations, as in the benches of
%                                             this library. Default tolerance 2e-2: at 1e-5 s the step makes an error of
%                                             1.0 % on the motor on the line and of 1.6 % on id of the PMSM
%
%   A model is built in memory with Simscape Component blocks on the source files, so no ssc_build is needed: six
%   machines, each on its own three-phase source, with the other ends of the windings in a star that is not connected.
%
%     motor    syn_rm_uvw with its default parameters (saturation) on a line of 300 V (peak, per phase), 105.8 Hz. It
%              starts at the synchronous speed in the steady state with 8 Nm; the damper on the shaft takes 14 Nm and
%              the rotor swings. id, iq, torque and speed at seven instants against check_syn_rm_uvw.py, part E, and
%              the power at the shaft against the one of the damper;
%     linear   syn_rm_uvw without saturation, constant speed;
%     twin     pmsm_uvw_with_harmonics_3 without magnets and with -Lb, same source: the same machine as linear;
%     pmsm     pmsm_uvw_with_harmonics_3 with harmonics of 6, 4, 2 and 1 % (3rd, 5th, 7th and 11th), constant speed, 12
%              periods of 10 ms. In the last period: mean value and harmonics 6 and 12 of id, iq and torque against
%              check_pmsm_uvw_with_harmonics_3.py, part D; no 3rd harmonic of the current; mean flux linkage of the
%              magnets on the d axis equal to psi_m;
%     rest, rest_pmsm   the two components with their default parameters and no initial value set in the block.
%
%   In linear, twin and pmsm only the speed and the angle are set, not the currents: like rest and rest_pmsm they must
%   start without currents, from the targets written in the components. Constant speed: inertia of 1e6 kg m2 and nothing
%   on the shaft. One line per check is printed; the function returns the number of failed checks. The two Python
%   scripts check that the numbers written here are those they compute.

    if nargin < 2 || isempty(h)
        h = 0;                                                          % 0: variable step
    end
    if nargin < 1 || isempty(tol)
        tol = 1e-3;
        if h > 0
            tol = 2e-2;
        end
    end
    % check_syn_rm_uvw.py, part E: id and iq at the start [A], angle of the voltage from the d axis [deg]
    START = [10.88379650, 7.52072869, 96.57995107];
    %        t [ms]  id [A]   iq [A]   torque [Nm]  speed [rad/s, electrical]
    SWING = [ 5     10.8855   8.1839    8.7238     660.9555
             10     10.8678  10.1847   10.8910     658.1611
             20     10.8561  16.3976   17.4732     658.5397
             30     10.8735  19.2895   20.4420     666.0569
             40     10.8889  14.7804   15.8071     672.1077
             50     10.8892   8.9243    9.5313     669.8325
             60     10.8854   7.7558    8.2570     662.3037];
    % check_pmsm_uvw_with_harmonics_3.py, part D: mean value, harmonic 6, harmonic 12 of id, iq [A] and torque [Nm]
    HARMONICS = [ 6.7256  4.2826  0.7136
                 24.1424  0.9877  0.4940
                 13.8961  0.8659  1.5494];
    f_line = 105.8;  u_line = 300;  damper = 0.0421;                    % Hz, V peak per phase, Nm s/rad
    f_pmsm = 100;  ud = -30;  uq = 70;  psi_m = 0.1;                    % Hz, V, V, V s
    periods = 12;

    percent_unit();
    mdl = 'test_syn_rm_uvw_mdl';
    if bdIsLoaded(mdl)
        close_system(mdl, 0);
    end
    new_system(mdl);
    cleanup = onCleanup(@() close_system(mdl, 0));

    synrm = 'syn_rm_uvw.syn_rm_uvw';
    pmsm = 'pmsm_uvw_with_harmonics_3.pmsm_uvw_with_harmonics_3';
    turning = @(f) {'omega', 2*pi*f, 'theta', 0};
    a = deg2rad([0 -120]);                                              % start: iu and iv, with theta = 0
    add_machine(mdl, 'motor', synrm, 40, {}, [turning(f_line), {'iu', START(1)*cos(a(1)) - START(2)*sin(a(1)), ...
        'iv', START(1)*cos(a(2)) - START(2)*sin(a(2))}], [u_line, START(3), f_line], damper, [], h);
    linear = {'Lmu', 2e-3, 'La', 20e-3, 'Lb', 10e-3, 'Rs', 0.5, 'J', 1e6, 'b', 0, 'b_square', 0, 'number_poles', 4};
    add_machine(mdl, 'linear', synrm, 640, [linear, {'en_sat', 0}], turning(f_pmsm), [100, 95, f_pmsm], 0, [], h);
    linear{6} = -linear{6};                                             % d axis of the PMSM: the smaller inductance
    add_machine(mdl, 'twin', pmsm, 1240, linear, turning(f_pmsm), [100, 95, f_pmsm], 0, 0, h);
    add_machine(mdl, 'pmsm', pmsm, 1840, {'number_poles', 8, 'Lmu', 2e-4, 'La', 1e-3, 'Lb', 2e-4, 'Rs', 0.05, ...
        'J', 1e6, 'b', 0, 'b_square', 0, 'h3', 6, 'h5', 4, 'h7', 2, 'h11', 1}, turning(f_pmsm), ...
        [hypot(ud, uq), rad2deg(atan2(uq, ud)), f_pmsm], 0, psi_m, h);
    add_machine(mdl, 'rest', synrm, 2440, {}, {}, [50, 90, 50], 0, [], h);
    add_machine(mdl, 'rest_pmsm', pmsm, 3040, {}, {}, [5, 90, 50], 0, psi_m, h);

    set_param(mdl, 'StopTime', num2str(periods/f_pmsm, 17), 'SimscapeLogType', 'all', 'SimscapeLogName', 'simlog', ...
        'SimscapeLogLimitData', 'off');
    if h > 0
        set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', num2str(h, 17));
        how = sprintf('local solver, backward Euler, step %g us, 3 nonlinear iterations', 1e6*h);
    else
        set_param(mdl, 'SolverType', 'Variable-step', 'Solver', 'daessc', 'RelTol', '1e-6', 'AbsTol', '1e-7', ...
            'MaxStep', '2e-5');
        how = 'daessc, RelTol 1e-6';
    end
    out = sim(mdl, 'ReturnWorkspaceOutputs', 'on');
    log = out.simlog;
    fprintf('\ntest_syn_rm_uvw: %s, %d ms, %d steps (MATLAB %s)\n', how, round(1e3*periods/f_pmsm), ...
        numel(log.motor.omega.series.time), version);

    nfail = 0;
    names = {'linear', 'twin', 'pmsm', 'rest', 'rest_pmsm'};
    for k = 1:numel(names)
        m = log.(names{k});
        nfail = nfail + chk(sprintf('start with no value set for the currents, %s: currents at t = 0 [A]', names{k}), ...
            [at(m.iu, 'A', 0), at(m.iv, 'A', 0), at(m.iw, 'A', 0)], 0, 1e-3);
    end
    nfail = nfail + chk('start with nothing set, rest and rest_pmsm: speed at t = 0 [rad/s]', ...
        [at(log.rest.omega, 'rad/s', 0), at(log.rest_pmsm.omega, 'rad/s', 0)], 0, 1e-3);

    t = 1e-3*SWING(:, 1);
    names = {'id', 'iq', 'tau_m', 'omega'};
    units = {'A', 'A', 'N*m', 'rad/s'};
    for k = 1:4
        y = at(logged(log.motor, names{k}), units{k}, t);
        nfail = nfail + chk(sprintf('syn_rm_uvw on the line: %s at seven instants [%s]', names{k}, units{k}), ...
            y, SWING(:, k + 1), tol*max(abs(SWING(:, k + 1))));
    end
    w = at(log.motor.omega, 'rad/s', t)/2;                              % mechanical speed, 4 poles
    nfail = nfail + chk('syn_rm_uvw on the line: power at the shaft [W]', at(log.motor.pout_out, 'W', t), ...
        damper*w.^2, tol*max(damper*w.^2));

    t = linspace(0, periods/f_pmsm, 2001)';
    names = {'iu', 'iv', 'iw', 'tau_m'};
    units = {'A', 'A', 'A', 'N*m'};
    for k = 1:4
        y = at(log.twin.(names{k}), units{k}, t);
        nfail = nfail + chk(sprintf('syn_rm_uvw without saturation = PMSM without magnets: %s [%s]', names{k}, ...
            units{k}), at(log.linear.(names{k}), units{k}, t), y, tol*max(abs(y)));
    end

    N = 480;
    t = (periods - 1)/f_pmsm + (0:N - 1)'/(N*f_pmsm);
    names = {'id', 'iq', 'tau_m'};
    units = {'A', 'A', 'N*m'};
    for k = 1:3
        y = at(logged(log.pmsm, names{k}), units{k}, t);
        nfail = nfail + chk(sprintf('PMSM with harmonics: %s, mean value, harmonics 6 and 12 [%s]', names{k}, ...
            units{k}), [mean(y), abs(harmonic(y, 6)), abs(harmonic(y, 12))], HARMONICS(k, :), tol*max(HARMONICS(k, :)));
    end
    y = at(log.pmsm.iu, 'A', t);
    nfail = nfail + chk('PMSM with harmonics: 3rd harmonic of the current [A]', abs(harmonic(y, 3)), 0, ...
        tol*abs(harmonic(y, 1)));
    nfail = nfail + chk('PMSM with harmonics: mean flux linkage d of the magnets [V s]', ...
        mean(at(log.pmsm.psi_r_d, 'V*s', t)), psi_m, tol*psi_m);
    if nfail == 0
        fprintf('ALL CHECKS PASSED\n');
    else
        fprintf('%d CHECK(S) FAILED\n', nfail);
    end
    clear cleanup
end

% ================================================================================================ model
function percent_unit()
%PERCENT_UNIT  Register the custom Simscape unit 'percent' (h3 ... h11 of the PMSM), as init_environment.m of the
%library: it lasts for the MATLAB session, and an error says so if it is already there.
    try
        pm_addunit('percent', 0.01, '1');
    catch ME
        if ~contains(ME.message, 'percent')
            rethrow(ME);
        end
    end
end

function add_machine(mdl, name, component, y0, parameters, start, source, damper, psi_m, h)
%ADD_MACHINE  Machine on a three-phase source (amplitude [V], angle at t = 0 [deg], frequency [Hz]), isolated star.
    blk = add_component(mdl, name, component, [400 y0 540 y0 + 460]);
    set_values(blk, parameters);
    for k = 1:2:numel(start)
        set_param(blk, [start{k} '_specify'], 'on', start{k}, num2str(start{k + 1}, 17), [start{k} '_priority'], 'High');
    end
    ph = get_param(blk, 'PortHandles');
    assert(numel(ph.LConn) == 6 + ~isempty(psi_m) && numel(ph.RConn) == 23, ...
        'test_syn_rm_uvw: %s has %d left and %d right ports', component, numel(ph.LConn), numel(ph.RConn));

    gnd = add_block('fl_lib/Electrical/Electrical Elements/Electrical Reference', [mdl '/' name '_ground'], ...
        'Position', [100 y0 + 300 120 y0 + 320]);
    sc = add_block('nesl_utility/Solver Configuration', [mdl '/' name '_solver'], 'Position', [20 y0 + 240 60 y0 + 270]);
    if h > 0
        set_param(sc, 'UseLocalSolver', 'on', 'LocalSolverChoice', 'NE_BACKWARD_EULER_ADVANCER', ...
            'LocalSolverSampleTime', num2str(h, 17), 'DoFixedCost', 'on', 'MaxNonlinIter', '3');
    end
    hg = pconn(gnd);
    add_line(mdl, pconn(sc), hg, 'autorouting', 'on');
    for k = 1:3                                                         % cosine, phases u, v, w at 0, -120, 120 deg
        v = add_block('fl_lib/Electrical/Electrical Sources/AC Voltage Source', sprintf('%s/%s_v%d', mdl, name, k), ...
            'Position', [180 y0 + 60*k 220 y0 + 60*k + 40], 'amp', num2str(source(1), 17), ...
            'shift', num2str(source(2) + 90 - 120*(k - 1), 17), 'frequency', num2str(source(3), 17));
        hv = get_param(v, 'PortHandles');
        add_line(mdl, hv.LConn(1), ph.LConn(k), 'autorouting', 'on');
        add_line(mdl, hv.RConn(1), hg, 'autorouting', 'on');
    end
    add_line(mdl, ph.LConn(4), ph.LConn(5), 'autorouting', 'on');       % star
    add_line(mdl, ph.LConn(5), ph.LConn(6), 'autorouting', 'on');
    if ~isempty(psi_m)
        flux = add_component(mdl, [name '_psi_m'], 'foundation.signal.sources.constant', [300 y0 + 480 330 y0 + 500]);
        set_param(flux, 'constant', num2str(psi_m, 17), 'constant_unit', 'V*s');
        add_line(mdl, pconn(flux), ph.LConn(7), 'autorouting', 'on');
    end
    if damper > 0
        d = add_component(mdl, [name '_damper'], 'foundation.mechanical.rotational.damper', [640 y0 680 y0 + 30]);
        r = add_component(mdl, [name '_frame'], 'foundation.mechanical.rotational.reference', [740 y0 760 y0 + 20]);
        set_param(d, 'D', num2str(damper, 17));
        hd = get_param(d, 'PortHandles');
        hd = [hd.LConn, hd.RConn];
        add_line(mdl, ph.RConn(1), hd(1), 'autorouting', 'on');
        add_line(mdl, hd(2), pconn(r), 'autorouting', 'on');
    end
end

function blk = add_component(mdl, name, component, position)
%ADD_COMPONENT  Simscape Component block on a source file of the path (or of the Foundation library).
    persistent src
    if isempty(src)
        src = library_block('nesl_utility', '^Simscape\s+Component$');
    end
    blk = [mdl '/' name];
    add_block(src, blk, 'Position', position);
    try
        set_param(blk, 'ComponentPath', component);
    catch
        try
            set_param(blk, 'SourceFile', component);
        catch ME
            error('test_syn_rm_uvw: cannot load %s (%s); put library/foundation/electrical_machines on the path', ...
                component, ME.message);
        end
    end
end

function set_values(blk, values)
    for k = 1:2:numel(values)
        set_param(blk, values{k}, num2str(values{k + 1}, 17));
    end
end

function src = library_block(lib, name_regexp)
%LIBRARY_BLOCK  Path of the block of lib whose name matches name_regexp (names of nesl_utility have line breaks).
    load_system(lib);
    b = find_system(lib, 'Regexp', 'on', 'Name', name_regexp);
    b = b(~strcmp(b, lib));
    assert(~isempty(b), 'test_syn_rm_uvw: no block matching %s in %s', name_regexp, lib);
    src = b{1};
end

function h = pconn(blk)
%PCONN  First physical port of a block.
    ph = get_param(blk, 'PortHandles');
    h = [ph.LConn, ph.RConn];
    h = h(1);
end

% ============================================================================================= helpers
function node = logged(machine, name)
%LOGGED  Node of a variable in the Simscape log, where id is a reserved word: the variable id is logged as id0, and
%MATLAB says so with a warning for each machine.
    if strcmp(name, 'id')
        name = 'id0';
    end
    node = machine.(name);
end

function y = at(node, unit, tt)
%AT  Logged quantity at the instants tt.
    [t, k] = unique(node.series.time, 'last');                          % a variable-step log can repeat a time at events
    v = node.series.values(unit);
    y = interp1(t, v(k), tt, 'pchip');
end

function X = harmonic(y, n)
%HARMONIC  Peak phasor of the harmonic n of y, sampled uniformly over one period.
    N = numel(y);
    X = 2/N*sum(y(:).*exp(-2j*pi*n*(0:N - 1)'/N));
end

function f = chk(label, got, expected, tol)
%CHK  Largest difference between got and expected against tol.
    err = max(abs(got(:) - expected(:)));
    if err <= tol
        s = 'OK';
    else
        s = 'FAIL';
    end
    fprintf('  %-76s largest difference %9.3g (max %.3g)  %s\n', label, err, tol, s);
    f = ~(err <= tol);
end
