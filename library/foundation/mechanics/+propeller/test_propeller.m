function nfail = test_propeller(tol, h, from)
%TEST_PROPELLER  Simscape check of propeller, the fan on the shaft of a motor.
%
%   nfail = propeller.test_propeller          (library/foundation/mechanics and electrical_machines on the path)
%   nfail = propeller.test_propeller(tol)     relative tolerance, default 1e-3
%   nfail = propeller.test_propeller([], h)   the same with a fixed step h [s], for example 1e-5: Simscape local solver,
%                                             backward Euler, fixed cost with 3 nonlinear iterations, as in the benches
%                                             of this library. Default tolerance 3e-2, for the error of the step on the
%                                             motor
%   nfail = propeller.test_propeller([], h, 'library')   the same with the block of the built library propeller_lib.slx
%                                             (h = 0: variable step)
%
%   Two models are built in memory. Without 'library' the fan is a Simscape Component block on the source file, so no
%   ssc_build is needed. The blocks are connected by the names of their ports (simscape.addConnection, from R2025a).
%
%     fans     ten fans, each with a constant torque on its shaft, 3 s, against closed forms:
%                rated       22 kW/1500 rpm at 1500 rpm: it stays there; speed, torques and power at the outputs;
%                start       200 Nm from rest; back: -200 Nm; dense: 200 Nm in air of 1.34 kg/m^3;
%                coast       no torque, from 1500 rpm until it stops, after 2.1 s;
%                hold, go    90 % and 110 % of the breakaway torque: the first creeps, the second starts;
%                wind, calm  wind of -300 rpm on a fan at this speed; wind of -200 rpm, too weak to start the fan;
%                friction    without air, against the blocks Rotational Friction and Inertia;
%     motors   direct start of a motor of 22 kW, 4 poles (im_uvw_2) with the default fan on 400 V, 50 Hz, 2.5 s,
%              against check_propeller.py, part E; the same start with the fan already at 300 rpm, a speed that is
%              written in both blocks.
%
%   In the other fans and in the first motor no initial value is set: they must start from rest. One line per check is
%   printed; the function returns the number of failed checks. check_propeller.py checks that the numbers written here
%   are those it computes.

    if nargin < 3
        from = 'source';
    end
    if nargin < 2 || isempty(h)
        h = 0;                                                          % 0: variable step
    end
    if nargin < 1 || isempty(tol)
        tol = 1e-3;
        if h > 0
            tol = 3e-2;
        end
    end
    % check_propeller.py, part E
    %        t [ms]   iu [A]    motor [Nm]  fan [Nm]  speed [rpm]
    START = [  50   -83.1902    162.4472     2.0278     21.2965
              100    99.2439    128.3635     2.1670     52.1730
              250   -95.7799   -134.2139     2.7224    108.5048
              500   102.5201    157.9020     5.0778    223.9653
             1000   101.1755    153.5023    17.2114    497.9056
             1500   118.6592    216.4613    43.9952    827.2994
             2000   156.5080    404.0359   108.7060   1318.7348
             2500    44.9213    135.6838   135.7222   1476.2665];
    how = 'daessc, RelTol 1e-6';
    if h > 0
        how = sprintf('local solver, backward Euler, step %g us, 3 nonlinear iterations', 1e6*h);
    end
    fprintf('\ntest_propeller: %s, block from the %s (MATLAB %s)\n', how, from, version);
    nfail = 0;

    % ================================================================================================= fans
    rpm = pi/30;
    w_nom = 1500*rpm;
    T_nom = 22e3/w_nom;
    k = (T_nom - 2)/w_nom^2;                                            % torque of the air of the default fan: k*w^2
    J = 2;
    %        name        torque [Nm]  speed at t = 0 [rad/s]  parameters
    fans = {'rated',     T_nom,       w_nom,                  {}
            'start',     200,         [],                     {}
            'back',      -200,        [],                     {}
            'dense',     200,         [],                     {'rho', 1.34}
            'coast',     0,           w_nom,                  {'J', 0.25, 'tau_brk', 10, 'tau_c', 5}
            'hold',      6.3,         [],                     {}
            'go',        7.7,         [],                     {}
            'wind',      0,           -300*rpm,               {'n_wind', -300}
            'calm',      0,           [],                     {'n_wind', -200}
            'friction',  30,          [],                     {'rho', 0, 'tau_brk', 25, 'tau_c', 10, 'b', 0.05}};
    mdl = 'test_propeller_mdl';
    cleanup = new_model(mdl);
    solver = add_solver(mdl, h);
    frame = add_component(mdl, 'frame', 'foundation.mechanical.rotational.reference', [100 20 120 40]);
    wire(solver, 'port', frame, 'W');
    for n = 1:size(fans, 1)
        [name, torque, w0, values] = fans{n, :};
        blk = add_fan(mdl, name, from, values, w0, [400 100*n 500 100*n + 70]);
        source = add_torque(mdl, name, torque, frame, 100*n);
        wire(source, 'R', blk, 'S');
    end
    % the same friction and inertia as in the fan 'friction', with the blocks of the Foundation library
    friction = add_component(mdl, 'friction_block', 'foundation.mechanical.rotational.friction', [400 1200 440 1230]);
    inertia = add_component(mdl, 'inertia_block', 'foundation.mechanical.rotational.inertia', [500 1200 540 1230]);
    set_values(friction, {'brkwy_trq', 25, 'brkwy_vel', 0.1, 'Col_trq', 10, 'visc_coef', 0.05});
    set_values(inertia, {'inertia', J});
    source = add_torque(mdl, 'foundation', 30, frame, 1200);
    wire(source, 'R', friction, 'R');
    wire(friction, 'C', frame, 'W');
    wire(source, 'R', inertia, 'I');
    log = simulate(mdl, 3, 2e-3, h);
    clear cleanup

    fprintf(' fans\n');
    t = (0:0.05:3)';
    w = @(name, t) at(log.(name).omega_m, 'rad/s', t);
    start = {'start', 'back', 'dense', 'hold', 'go', 'calm', 'friction'};
    nfail = nfail + chk('nothing set in the block: speed at t = 0 [rad/s]', cellfun(@(n) w(n, 0), start), 0, 1e-3);
    nfail = nfail + chk('rated: 1500 rpm for 3 s [rpm]', at(log.rated.omega_m_out, 'rpm', t), 1500, tol*1500);
    nfail = nfail + chk('rated: torque of the load [Nm]', at(log.rated.tau_load_out, 'N*m', t), T_nom, tol*T_nom);
    nfail = nfail + chk('rated: torque of the air [Nm]', at(log.rated.tau_air_out, 'N*m', t), T_nom - 2, tol*T_nom);
    nfail = nfail + chk('rated: torque of the friction [Nm]', at(log.rated.tau_fric_out, 'N*m', t), 2, tol*2);
    nfail = nfail + chk('rated: power [kW]', at(log.rated.pload_out, 'kW', t), 22, tol*22);
    free = @(k) sqrt(198/k)*tanh(t*sqrt(198*k)/J);                      % 200 Nm less 2 Nm of friction
    w_max = max(free(k));
    nfail = nfail + chk('200 Nm from rest: speed [rad/s]', w('start', t), free(k), tol*w_max);
    nfail = nfail + chk('200 Nm from rest: load = air + friction at the outputs [Nm]', ...
        at(log.start.tau_load_out, 'N*m', t), at(log.start.tau_air_out, 'N*m', t) + ...
        at(log.start.tau_fric_out, 'N*m', t), 1e-6*T_nom);
    nfail = nfail + chk('200 Nm from rest: power = torque x speed [W]', at(log.start.pload_out, 'W', t), ...
        at(log.start.tau_load_out, 'N*m', t).*w('start', t), tol*22e3);
    nfail = nfail + chk('-200 Nm from rest: speed [rad/s]', w('back', t), -free(k), tol*w_max);
    nfail = nfail + chk('200 Nm in cold air, 1.34 kg/m^3: speed [rad/s]', w('dense', t), free(k*1.34/1.2), tol*w_max);
    kc = (T_nom - 5)/w_nom^2;
    a = sqrt(5/kc);
    tc = (0:0.05:2)';
    nfail = nfail + chk('coast-down from 1500 rpm, 2 s: speed [rad/s]', w('coast', tc), ...
        a*tan(atan(w_nom/a) - tc*sqrt(5*kc)/0.25), tol*w_nom);
    nfail = nfail + chk('coast-down: stopped after 3 s [rad/s]', w('coast', 3), 0, 1e-3);
    nfail = nfail + chk('90 % of the breakaway torque: the fan creeps, below w_brk = 0.1 rad/s', ...
        max(abs(w('hold', t))), 0, 0.1);
    nfail = nfail + chk('110 % of the breakaway torque: it starts, speed after 3 s [rad/s]', w('go', 3), 7.8, 0.2);
    nfail = nfail + chk('wind of -300 rpm: the fan stays at this speed [rpm]', ...
        at(log.wind.omega_m_out, 'rpm', t), -300, tol*300);
    nfail = nfail + chk('wind of -200 rpm: too weak to start the fan, below w_brk = 0.1 rad/s', ...
        max(abs(w('calm', t))), 0, 0.1);
    y = at(log.inertia_block.w, 'rad/s', t);
    nfail = nfail + chk('without air: speed as with Rotational Friction and Inertia [rad/s]', w('friction', t), y, ...
        tol*max(y));

    % =============================================================================================== motors
    mdl = 'test_propeller_motors_mdl';
    cleanup = new_model(mdl);
    solver = add_solver(mdl, h);
    ground = [mdl '/ground'];
    add_block('fl_lib/Electrical/Electrical Elements/Electrical Reference', ground, 'Position', [100 300 120 320]);
    wire(solver, 'port', ground, 'V');
    values = {'Rs', 0.15, 'Rr', 0.103, 'Lm', 36.2e-3, 'Ls', 37.7e-3, 'Lr', 37.7e-3, 'Jm', 0.195, 'bm', 0, 'pp', 2};
    names = {'motor', 'flying'};
    phase = 'uvw';
    for n = 1:2
        motor = add_component(mdl, names{n}, 'im_uvw_2.im_uvw_2', [400 600*n - 500 540 600*n - 20]);
        set_values(motor, values);
        w0 = [];
        if n == 2
            w0 = 300*rpm;
            start_at(motor, 'omega_m', 2*w0);                           % electrical: 2 pole pairs
        end
        fan = add_fan(mdl, [names{n} '_fan'], from, {}, w0, [640 600*n - 500 740 600*n - 430]);
        wire(motor, 'S', fan, 'S');
        for m = 1:3                                                     % cosine, phases u, v, w at 0, -120, 120 deg
            v = sprintf('%s/v%d_%d', mdl, n, m);
            add_block('fl_lib/Electrical/Electrical Sources/AC Voltage Source', v, 'Position', ...
                [180, 600*n - 500 + 80*m, 220, 600*n - 460 + 80*m], 'amp', num2str(400*sqrt(2/3), 17), ...
                'shift', num2str(90 - 120*(m - 1), 17), 'frequency', '50');
            wire(v, 'p', motor, ['u' phase(m) '_p']);
            wire(v, 'n', ground, 'V');
        end
        wire(motor, 'uu_n', motor, 'uv_n');                             % star, not connected
        wire(motor, 'uv_n', motor, 'uw_n');
    end
    log = simulate(mdl, 2.5, 5e-5, h);
    clear cleanup

    fprintf(' motors\n');
    nfail = nfail + chk('nothing set: currents [A] and speed [rad/s] at t = 0', [at(log.motor.isu, 'A', 0), ...
        at(log.motor.isv, 'A', 0), at(log.motor.isw, 'A', 0), at(log.motor_fan.omega_m, 'rad/s', 0)], 0, 1e-3);
    t = 1e-3*START(:, 1);
    got = [at(log.motor.isu, 'A', t), at(log.motor.tau_m, 'N*m', t), at(log.motor_fan.tau_load_out, 'N*m', t), ...
        at(log.motor_fan.omega_m_out, 'rpm', t)];
    names = {'current of the phase u [A]', 'torque of the motor [Nm]', 'torque of the fan [Nm]', 'speed [rpm]'};
    for n = 1:4
        nfail = nfail + chk(['direct start, eight instants: ' names{n}], got(:, n), START(:, n + 1), ...
            tol*max(abs(START(:, n + 1))));
    end
    nfail = nfail + chk('flying start: speed at t = 0 [rpm]', at(log.flying_fan.omega_m_out, 'rpm', 0), 300, 1e-3);
    nfail = nfail + chk('flying start: speed at the end, as in the other start [rpm]', ...
        at(log.flying_fan.omega_m_out, 'rpm', 2.5), START(end, 5), tol*1500);

    if nfail == 0
        fprintf('ALL CHECKS PASSED\n');
    else
        fprintf('%d CHECK(S) FAILED\n', nfail);
    end
end

% ================================================================================================ model
function cleanup = new_model(mdl)
    if bdIsLoaded(mdl)
        close_system(mdl, 0);
    end
    new_system(mdl);
    cleanup = onCleanup(@() close_system(mdl, 0));
end

function blk = add_solver(mdl, h)
    blk = [mdl '/solver'];
    add_block('nesl_utility/Solver Configuration', blk, 'Position', [20 20 60 50]);
    if h > 0
        set_param(blk, 'UseLocalSolver', 'on', 'LocalSolverChoice', 'NE_BACKWARD_EULER_ADVANCER', ...
            'LocalSolverSampleTime', num2str(h, 17), 'DoFixedCost', 'on', 'MaxNonlinIter', '3');
    end
end

function blk = add_fan(mdl, name, from, values, w0, position)
%ADD_FAN  Propeller with the parameters in values and, if w0 is not empty, the speed w0 [rad/s] at the start.
    if strcmp(from, 'library')
        load_system('propeller_lib');
        b = find_system('propeller_lib', 'SearchDepth', 1, 'Type', 'Block');
        blk = [mdl '/' name];
        add_block(b{1}, blk, 'Position', position);
    else
        blk = add_component(mdl, name, 'propeller.propeller', position);
    end
    set_values(blk, values);
    if ~isempty(w0)
        start_at(blk, 'omega_m', w0);
    end
end

function blk = add_torque(mdl, name, torque, frame, y)
%ADD_TORQUE  Constant torque [Nm] between the frame and the port R of the block returned.
    constant = add_component(mdl, [name '_torque'], 'foundation.signal.sources.constant', [200 y 230 y + 20]);
    set_param(constant, 'constant', num2str(torque, 17), 'constant_unit', 'N*m');
    blk = [mdl '/' name '_source'];
    add_block(library_block('fl_lib', '^Ideal\s+Torque\s+Source$'), blk, 'Position', [300 y 340 y + 40]);
    wire(constant, 'O', blk, 'S');
    wire(blk, 'C', frame, 'W');
end

function blk = add_component(mdl, name, component, position)
%ADD_COMPONENT  Simscape Component block on a source file of the path.
    blk = [mdl '/' name];
    add_block(library_block('nesl_utility', '^Simscape\s+Component$'), blk, 'Position', position);
    try
        try, set_param(blk, 'ComponentPath', component); catch, set_param(blk, 'SourceFile', component); end    % R2026b
    catch ME
        error(['test_propeller: cannot load %s (%s); put library/foundation/mechanics and electrical_machines on ' ...
            'the path'], component, ME.message);
    end
end

function wire(a, port_a, b, port_b)
    simscape.addConnection(a, port_a, b, port_b, 'autorouting', 'off');
end

function set_values(blk, values)
    for k = 1:2:numel(values)
        set_param(blk, values{k}, num2str(values{k + 1}, 17));
    end
end

function start_at(blk, variable, value)
%START_AT  Initial target of a variable, with priority High.
    set_param(blk, [variable '_specify'], 'on', variable, num2str(value, 17), [variable '_priority'], 'High');
end

function src = library_block(lib, name_regexp)
%LIBRARY_BLOCK  Path of the block of lib whose name matches name_regexp (some names have line breaks).
    load_system(lib);
    b = find_system(lib, 'Regexp', 'on', 'Name', name_regexp);
    assert(isscalar(b), 'test_propeller: %d blocks matching %s in %s', numel(b), name_regexp, lib);
    src = b{1};
end

function log = simulate(mdl, t_end, max_step, h)
    set_param(mdl, 'StopTime', num2str(t_end, 17), 'SimscapeLogType', 'all', 'SimscapeLogName', 'simlog', ...
        'SimscapeLogLimitData', 'off');
    if h > 0
        set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', num2str(h, 17), ...
            'SimscapeLogDecimation', max(1, round(1e-4/h)));
    else
        set_param(mdl, 'SolverType', 'Variable-step', 'Solver', 'daessc', 'RelTol', '1e-6', 'AbsTol', '1e-7', ...
            'MaxStep', num2str(max_step, 17));
    end
    out = sim(mdl, 'ReturnWorkspaceOutputs', 'on');
    log = out.simlog;
end

% ============================================================================================== results
function y = at(node, unit, tt)
%AT  Logged quantity at the instants tt.
    [t, k] = unique(node.series.time, 'last');                          % a variable-step log can repeat a time
    v = node.series.values(unit);
    y = interp1(t, v(k), tt, 'pchip');
end

function f = chk(label, got, expected, tol)
%CHK  Largest difference between got and expected against tol.
    err = max(abs(got(:) - expected(:)));
    if err <= tol
        s = 'OK';
    else
        s = 'FAIL';
    end
    fprintf('  %-74s largest difference %9.3g (max %.3g)  %s\n', label, err, tol, s);
    f = ~(err <= tol);
end
