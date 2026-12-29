function nfail = test_motors(tol, h, from)
%TEST_MOTORS  Simscape check of the motor components of this folder that have no test of their own.
%
%   nfail = test_motors           (library/foundation/electrical_machines on the path)
%   nfail = test_motors(tol)      relative tolerance, default 1e-3
%   nfail = test_motors([], h)    the same with a fixed step h [s], for example 1e-5: Simscape local solver, backward
%                                 Euler, fixed cost with 3 nonlinear iterations, as in the benches of this library.
%                                 Default tolerance 3e-2: at 1e-5 s the step makes an error of 1 % on id of the PMSM, of
%                                 2 % with harmonics in the flux
%   nfail = test_motors([], h, 'library')   the same with the blocks of the built libraries *_lib.slx (h = 0: variable
%                                           step)
%
%   Three models are built in memory. Without 'library' they use Simscape Component blocks on the source files, so no
%   ssc_build is needed. The machines of a model are in parallel on the same ideal sources, those in the phases with the
%   other ends of the windings in a star that is not connected.
%
%     PMSM     70 V (peak), 100 Hz, 40 ms from the synchronous speed; the friction is the load. The same motor with
%              pmsm_uvw_with_harmonics_3 (which has its own test), pmsm_uvw, pmsm_spatial_harmonics_uvw,
%              pmsm_uvw_with_harmonics, pmsm_uvw_with_harmonics_2, pmsm_alphabeta and pmsm_dq2; then with harmonics in
%              the flux of the magnets and quadratic friction, for the components that have them. id, iq, torque and
%              speed at seven instants against check_motors.py, part E; the other outputs of the components in the phases
%              against those of pmsm_uvw_with_harmonics_3. The currents are not set: they must be zero at the start;
%     start    direct start of a motor of 3 hp, 220 V, 60 Hz, 0.6 s, with a damper on the shaft: im, im_uvw, im_uvw_2,
%              with no initial value set. Current, rotor flux, torque and speed at seven instants against
%              check_motors.py, part E; the outputs of im_uvw against those of im_uvw_2;
%     rest     all the components with their default parameters and no initial value set, 1 ms: at t = 0 no currents, no
%              speed.
%
%   One line per check is printed; the function returns the number of failed checks. check_motors.py checks that the
%   numbers written here are those it computes.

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
    % check_motors.py, part E
    %         t [ms]  id [A]     iq [A]    torque [Nm]  speed [rad/s, electrical]
    PLAIN = [  2    -7.6982    10.4955     6.5882   618.1840
               5     5.7215    18.1482    10.5151   619.3790
              10     0.9977    11.9252     7.1123   613.4662
              15    -0.3203    20.1889    12.1366   617.3075
              20    -2.0874    19.0828    11.5931   626.8657
              30     0.7636    16.2712     9.7180   641.9831
              40     3.9151    11.6375     6.8185   629.9387];
    H5_H7 = [   2    -8.0175    12.6689     7.2069   613.6110
                5     2.8609    18.2156     7.3583   610.3160
               10    -1.6144    12.8966     6.4200   602.6116
               15    -5.8525    22.7811    14.9193   610.4776
               20    -7.7399    22.8038    16.3558   628.0140
               30    -3.0144    17.6108     9.5145   652.0660
               40     1.8046    12.1772     4.8840   630.1411];
    H5_H11 = [   2    -8.8564    11.0377     6.4957   613.4269
                 5     1.5718    18.9974    10.0518   609.6352
                10    -2.6107    14.3546     7.2861   602.4196
                15    -6.4394    23.6396    13.0290   610.2996
                20    -7.4278    23.3009    13.9924   628.2368
                30    -3.9721    18.7593     9.5259   651.6943
                40     1.0362    12.7381     6.8212   629.7505];
    %         t [ms]  iu [A]   rotor flux [Vs]  torque [Nm]  speed [rad/s, electrical]
    START = [  10   -90.4983     0.4839   130.8752    11.0331
               25   -53.5277     0.4213    86.0179    25.6870
               50    66.2187     0.2987    42.4329    59.9496
              100    51.4231     0.3898    79.6871   111.0371
              200    51.3965     0.3328    59.7130   230.1911
              300    28.0491     0.4134    36.7313   320.8430
              600     8.7632     0.4520    12.0879   360.9160];

    percent_unit();
    nfail = 0;
    if h > 0
        how = sprintf('local solver, backward Euler, step %g us, 3 nonlinear iterations', 1e6*h);
    else
        how = 'daessc, RelTol 1e-6';
    end
    fprintf('\ntest_motors: %s, blocks from the %s (MATLAB %s)\n', how, from, version);

    % ======================================================================================================== PMSM
    third = 'pmsm_uvw_with_harmonics_3';
    psi_m = 0.1;                                                        % V s
    Ld = 2e-4 + 1.5*(1e-3 - 2e-4);
    Lq = 2e-4 + 1.5*(1e-3 + 2e-4);
    motor = {'number_poles', 8, 'Lmu', 2e-4, 'La', 1e-3, 'Lb', 2e-4, 'Rs', 0.2, 'J', 5e-3, 'b', 0.06, 'b_square', 0};
    fan = [motor(1:end - 1), {1e-4}];                                   % with quadratic friction
    alphabeta = {'number_poles', 8, 'psi_m', psi_m, 'Ls', (Ld + Lq)/3, 'Lb', (Lq - Ld)/3, 'Rs', 0.2, 'J', 5e-3, ...
        'b', 0.06};
    dq = {'poles', 8, 'phi_m', psi_m, 'Ld', Ld, 'Lq', Lq, 'Rs', 0.2, 'J', 4e-3, 'b', 0.06};
    turning = {'omega', 2*pi*100, 'theta', 0};
    % name, component, parameters, initial values. pmsm_dq2 takes ud and uq from the first machine; its speed cannot be
    % set in the block: the inertia on its shaft, 1e-3 kg m2, brings it
    machines = {
        'third',         third,                        [motor, {'h3', 0, 'h5', 0, 'h7', 0, 'h11', 0}],   turning
        'uvw',           'pmsm_uvw',                   motor,                                            turning
        'spatial',       'pmsm_spatial_harmonics_uvw', [motor, {'h5', 0, 'h7', 0}],                      turning
        'harmonics',     'pmsm_uvw_with_harmonics',    [motor, {'h5', 0, 'h7', 0}],                      turning
        'harmonics_2',   'pmsm_uvw_with_harmonics_2',  [motor, {'h5', 0, 'h11', 0}],                     turning
        'alphabeta',     'pmsm_alphabeta',             alphabeta,                 {'omega_m', 2*pi*100/4, 'theta', 0}
        'dq2',           'pmsm_dq2',                   dq,                                               {}
        'h57_third',     third,                        [fan, {'h3', 0, 'h5', 4, 'h7', -2, 'h11', 0}],    turning
        'h57_spatial',   'pmsm_spatial_harmonics_uvw', [fan, {'h5', 4, 'h7', 2}],                        turning
        'h57_harmonics', 'pmsm_uvw_with_harmonics',    [fan, {'h5', 4, 'h7', 2}],                        turning
        'h511_third',    third,                        [fan, {'h3', 0, 'h5', 4, 'h7', 0, 'h11', -1}],    turning
        'h511_2',        'pmsm_uvw_with_harmonics_2',  [fan, {'h5', 4, 'h11', 1}],                       turning};
    shaft = {'inertia', 1e-3, 2*pi*100/4};                              % on pmsm_dq2 only
    log = simulate(machines, [70, 100, 100], psi_m, shaft, 0.04, 2e-5, h, from);
    i0 = 0;
    for k = 1:size(machines, 1)
        m = log.(machines{k, 1});
        i0 = max(i0, max(abs(at(currents(m, machines{k, 2}), 'A', 0))));
        y = PLAIN;
        if strncmp(machines{k, 1}, 'h57', 3)
            y = H5_H7;
        elseif strncmp(machines{k, 1}, 'h511', 4)
            y = H5_H11;
        end
        nfail = nfail + chk(sprintf('PMSM, %s (%s): id, iq, torque, speed', machines{k, 2}, machines{k, 1}), ...
            pmsm_quantities(m, machines{k, 2}, 1e-3*y(:, 1)), y(:, 2:5), tol);
    end
    nfail = nfail + chk('PMSM, no value set for the currents: currents at t = 0 [A]', i0, 0, 1e-3, 1);
    outputs = {{'ud_out', 'uq_out', 'ed_out', 'eq_out'}, 'V'; {'id_out', 'iq_out', 'iu_out', 'iv_out', 'iw_out'}, 'A'
        {'psi_r_d_out', 'psi_r_q_out', 'psi_r_alpha_out', 'psi_r_beta_out'}, 'V*s'; {'tau_out'}, 'N*m'
        {'theta_out'}, 'rad'; {'omega_out', 'omega_m_out'}, 'rad/s'; {'pin_out'}, 'kW'; {'pout_out'}, 'kW'};
    pairs = {'uvw', 'third'; 'spatial', 'third'; 'harmonics', 'third'; 'harmonics_2', 'third'
        'h57_spatial', 'h57_third'; 'h57_harmonics', 'h57_third'; 'h511_2', 'h511_third'};
    for k = 1:size(pairs, 1)
        nfail = nfail + same(sprintf('PMSM, all the outputs: %s = %s', pairs{k, :}), log.(pairs{k, 1}), ...
            log.(pairs{k, 2}), outputs);
    end

    % ============================================================================ direct start of the induction motor
    w = 2*pi*60;
    motor = {'Rs', 0.435, 'Rr', 0.816, 'Lm', 26.13/w, 'Ls', 26.884/w, 'Lr', 26.884/w};
    phases = [motor, {'Jm', 0.089, 'bm', 0, 'pp', 2}];
    machines = {'im', 'im', [motor, {'J', 0.089, 'cp', 2}], {}
        'im_uvw', 'im_uvw', phases, {}
        'im_uvw_2', 'im_uvw_2', phases, {}};
    log = simulate(machines, [220*sqrt(2/3), 0, 60], [], {'damper', 0.066}, 0.6, 5e-5, h, from);
    i0 = 0;
    for k = 1:size(machines, 1)
        m = log.(machines{k, 1});
        i0 = max(i0, max(abs(at(currents(m, machines{k, 2}), 'A', 0))));
        nfail = nfail + chk(sprintf('direct start, %s: current, rotor flux, torque, speed', machines{k, 2}), ...
            im_quantities(m, machines{k, 2}, 1e-3*START(:, 1), 2, 26.13/26.884), START(:, 2:5), tol);
    end
    nfail = nfail + chk('direct start, no value set: currents at t = 0 [A]', i0, 0, 1e-3, 1);
    outputs = {{'isu_out', 'isv_out', 'isw_out', 'iru_out', 'irv_out', 'irw_out', 'isd_out', 'isq_out', 'ird_out', ...
        'irq_out'}, 'A'; {'psi_s_u_out', 'psi_s_v_out', 'psi_s_w_out', 'psi_r_u_out', 'psi_r_v_out', 'psi_r_w_out', ...
        'psi_s_d_out', 'psi_s_q_out', 'psi_r_d_out', 'psi_r_q_out'}, 'V*s'; {'tau_m_out'}, 'N*m'
        {'omega_m_out'}, 'rad/s'; {'theta_m_out'}, 'rad'};
    nfail = nfail + same('direct start, all the outputs: im_uvw = im_uvw_2', log.im_uvw, log.im_uvw_2, outputs);

    % ======================================================================================= nothing set in the blocks
    names = {third, 'pmsm_uvw', 'pmsm_spatial_harmonics_uvw', 'pmsm_uvw_with_harmonics', 'pmsm_uvw_with_harmonics_2', ...
        'pmsm_alphabeta', 'pmsm_dq2', 'im', 'im_uvw', 'im_uvw_2'};
    machines = [names', names', cell(numel(names), 2)];
    log = simulate(machines, [10, 90, 50], psi_m, {'none'}, 1e-3, 2e-5, h, from);
    for k = 1:numel(names)
        m = log.(names{k});
        nfail = nfail + chk(sprintf('nothing set, %s: currents, speed at t = 0', names{k}), ...
            [at(currents(m, names{k}), 'A', 0), at(speed(m, names{k}), 'rad/s', 0)], 0, 1e-3, 1);
    end

    if nfail == 0
        fprintf('ALL CHECKS PASSED\n');
    else
        fprintf('%d CHECK(S) FAILED\n', nfail);
    end
end

% ================================================================================================ model
function log = simulate(machines, source, psi_m, shaft, t_end, max_step, h, from)
%SIMULATE  Machines in parallel on a three-phase source (amplitude [V], angle at t = 0 [deg], frequency [Hz]) and on its
%alpha, beta components; Simscape log. shaft: 'damper' and its coefficient, on all the shafts, or 'inertia', its value and
%its speed at t = 0, on pmsm_dq2, or 'none'.
    mdl = 'test_motors_mdl';
    if bdIsLoaded(mdl)
        close_system(mdl, 0);
    end
    new_system(mdl);
    cleanup = onCleanup(@() close_system(mdl, 0));
    ground = pconn(add_block('fl_lib/Electrical/Electrical Elements/Electrical Reference', [mdl '/ground'], ...
        'Position', [100 400 120 420]));
    frame = pconn(add_component(mdl, 'frame', 'foundation.mechanical.rotational.reference', [100 500 120 520]));
    sc = add_block('nesl_utility/Solver Configuration', [mdl '/solver'], 'Position', [20 400 60 430]);
    if h > 0
        set_param(sc, 'UseLocalSolver', 'on', 'LocalSolverChoice', 'NE_BACKWARD_EULER_ADVANCER', ...
            'LocalSolverSampleTime', num2str(h, 17), 'DoFixedCost', 'on', 'MaxNonlinIter', '3');
    end
    add_line(mdl, pconn(sc), ground);
    shift = [0 -120 120 0 -90];                                         % phases u, v, w, then alpha, beta
    supply = zeros(1, 5);
    for k = 1:5
        v = add_block('fl_lib/Electrical/Electrical Sources/AC Voltage Source', sprintf('%s/v%d', mdl, k), ...
            'Position', [180 60*k 220 60*k + 40], 'amp', num2str(source(1), 17), ...
            'shift', num2str(source(2) + 90 + shift(k), 17), 'frequency', num2str(source(3), 17));
        ph = get_param(v, 'PortHandles');
        supply(k) = ph.LConn(1);
        add_line(mdl, ph.RConn(1), ground);
    end
    if ~isempty(psi_m)
        flux = add_component(mdl, 'psi_m', 'foundation.signal.sources.constant', [180 500 210 520]);
        set_param(flux, 'constant', num2str(psi_m, 17), 'constant_unit', 'V*s');
        flux = pconn(flux);
    end

    for k = 1:size(machines, 1)
        [name, component, values, start] = machines{k, :};
        position = [400 600*k 540 600*k + 460];
        if strcmp(from, 'library')
            load_system([component '_lib']);
            b = find_system([component '_lib'], 'SearchDepth', 1, 'Type', 'Block');
            blk = [mdl '/' name];
            add_block(b{1}, blk, 'Position', position);
        else
            blk = add_component(mdl, name, [component '.' component], position);
        end
        for m = 1:2:numel(values)
            set_param(blk, values{m}, num2str(values{m + 1}, 17));
        end
        for m = 1:2:numel(start)
            set_param(blk, [start{m} '_specify'], 'on', start{m}, num2str(start{m + 1}, 17), ...
                [start{m} '_priority'], 'High');
        end
        ph = get_param(blk, 'PortHandles');
        L = ph.LConn;
        S = ph.RConn(1);
        switch component
            case {'im', 'pmsm_alphabeta'}                               % alpha+, alpha-, beta+, beta-
                add_line(mdl, supply(4), L(1));
                add_line(mdl, supply(5), L(3));
                add_line(mdl, L(2), ground);
                add_line(mdl, L(4), ground);
            case 'pmsm_dq2'                                             % ud, uq, case; the shaft after the outputs
                first = get_param([mdl '/' machines{1, 1}], 'PortHandles');
                add_line(mdl, first.RConn(4), L(1));
                add_line(mdl, first.RConn(5), L(2));
                add_line(mdl, L(3), frame);
                S = ph.RConn(end);
            otherwise                                                   % u+, v+, w+, u-, v-, w-, then psi_m of the PMSM
                if strcmp(component, 'pmsm_uvw')                        % u+, u-, v+, v-, w+, w-, psi_m
                    L = L([1 3 5 2 4 6 7]);
                end
                for m = 1:3
                    add_line(mdl, supply(m), L(m));
                end
                add_line(mdl, L(4), L(5));                              % star
                add_line(mdl, L(5), L(6));
                if numel(L) == 7
                    add_line(mdl, flux, L(7));
                end
        end
        position = [640 600*k 680 600*k + 30];
        if strcmp(shaft{1}, 'damper')
            d = add_component(mdl, [name '_damper'], 'foundation.mechanical.rotational.damper', position);
            set_param(d, 'D', num2str(shaft{2}, 17));
            hd = get_param(d, 'PortHandles');
            hd = [hd.LConn, hd.RConn];
            add_line(mdl, S, hd(1));
            add_line(mdl, hd(2), frame);
        elseif strcmp(shaft{1}, 'inertia') && strcmp(component, 'pmsm_dq2')
            d = add_component(mdl, [name '_inertia'], 'foundation.mechanical.rotational.inertia', position);
            set_param(d, 'inertia', num2str(shaft{2}, 17), 'w_specify', 'on', 'w', num2str(shaft{3}, 17), ...
                'w_priority', 'High');
            add_line(mdl, S, pconn(d));
        end
    end

    set_param(mdl, 'StopTime', num2str(t_end, 17), 'SimscapeLogType', 'all', 'SimscapeLogName', 'simlog', ...
        'SimscapeLogLimitData', 'off');
    if h > 0
        set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', num2str(h, 17));
    else
        set_param(mdl, 'SolverType', 'Variable-step', 'Solver', 'daessc', 'RelTol', '1e-6', 'AbsTol', '1e-7', ...
            'MaxStep', num2str(max_step, 17));
    end
    out = sim(mdl, 'ReturnWorkspaceOutputs', 'on');
    log = out.simlog;
    clear cleanup
end

function percent_unit()
%PERCENT_UNIT  Register the custom Simscape unit 'percent' (harmonics of the PMSM), as init_environment.m of the library:
%it lasts for the MATLAB session, and an error says so if it is already there.
    try
        pm_addunit('percent', 0.01, '1');
    catch ME
        if ~contains(ME.message, 'percent')
            rethrow(ME);
        end
    end
end

function blk = add_component(mdl, name, component, position)
%ADD_COMPONENT  Simscape Component block on a source file of the path (or of the Foundation library).
    persistent src
    if isempty(src)
        load_system('nesl_utility');
        b = find_system('nesl_utility', 'Regexp', 'on', 'Name', '^Simscape\s+Component$');
        src = b{1};                                                     % the name has a line break
    end
    blk = [mdl '/' name];
    add_block(src, blk, 'Position', position);
    try
        set_param(blk, 'ComponentPath', component);
    catch
        try
            set_param(blk, 'SourceFile', component);
        catch ME
            error('test_motors: cannot load %s (%s); put library/foundation/electrical_machines on the path', ...
                component, ME.message);
        end
    end
end

function p = pconn(blk)
%PCONN  First physical port of a block.
    ph = get_param(blk, 'PortHandles');
    p = [ph.LConn, ph.RConn];
    p = p(1);
end

% ================================================================================================ results
function nodes = currents(m, component)
%CURRENTS  Nodes of the currents of a machine in the Simscape log.
    switch component
        case 'pmsm_alphabeta'
            nodes = {m.ialpha, m.ibeta};
        case 'pmsm_dq2'
            nodes = {m.id_out, m.iq_out};
        case 'im'
            nodes = {m.ia, m.ib};
        case {'im_uvw', 'im_uvw_2'}
            nodes = {m.isu, m.isv, m.isw};
        otherwise
            nodes = {m.iu, m.iv, m.iw};
    end
end

function nodes = speed(m, component)
%SPEED  Node of the speed of a machine.
    switch component
        case 'pmsm_dq2'
            nodes = {m.omega_out};
        case {'im_uvw', 'im_uvw_2'}
            nodes = {m.omega_m};
        otherwise
            nodes = {m.omega};
    end
end

function y = pmsm_quantities(m, component, t)
%PMSM_QUANTITIES  id, iq [A], torque [Nm], electrical speed [rad/s] at the instants t.
    switch component
        case 'pmsm_alphabeta'
            x = [at({m.ialpha, m.ibeta}, 'A', t), at({m.theta}, 'rad', t)];
            c = cos(x(:, 3));
            s = sin(x(:, 3));
            y = [c.*x(:, 1) + s.*x(:, 2), c.*x(:, 2) - s.*x(:, 1), at({m.torque_e_out}, 'N*m', t)];
        case 'pmsm_dq2'
            y = [at({m.id_out, m.iq_out}, 'A', t), at({m.tau_m}, 'N*m', t)];
        otherwise
            y = [at({m.id_out, m.iq_out}, 'A', t), at({m.tau_out}, 'N*m', t)];
    end
    pp = 1 + 3*strcmp(component, 'pmsm_dq2');                           % its output is the speed of the shaft
    y(:, 4) = pp*at(speed(m, component), 'rad/s', t);
end

function y = im_quantities(m, component, t, pp, ratio)
%IM_QUANTITIES  Current u [A], amplitude of the rotor flux [Vs], torque [Nm], electrical speed [rad/s]; ratio: Lm/Lr.
    if strcmp(component, 'im')
        i = at({m.ia, m.ib}, 'A', t);
        psi = at({m.psi_a, m.psi_b}, 'V*s', t);
        torque = 3/2*pp*ratio*(psi(:, 1).*i(:, 2) - psi(:, 2).*i(:, 1));
    else
        i = at({m.isu}, 'A', t);
        psi = at({m.psi_r_d, m.psi_r_q}, 'V*s', t);
        torque = at({m.tau_m}, 'N*m', t);
    end
    y = [i(:, 1), hypot(psi(:, 1), psi(:, 2)), torque, at(speed(m, component), 'rad/s', t)];
end

function y = at(nodes, unit, tt)
%AT  Logged quantities at the instants tt, one column for each node.
    y = zeros(numel(tt), numel(nodes));
    for k = 1:numel(nodes)
        [t, n] = unique(nodes{k}.series.time, 'last');                  % a variable-step log can repeat a time at events
        v = nodes{k}.series.values(unit);
        y(:, k) = interp1(t, v(n), tt(:), 'pchip');
    end
end

function f = same(label, a, b, outputs)
%SAME  Outputs of two machines of the same model at all the instants: largest difference, as a fraction of the largest
%value among the outputs of the same kind.
    err = 0;
    for k = 1:size(outputs, 1)
        scale = 0;
        d = 0;
        for n = 1:numel(outputs{k, 1})
            x = a.(outputs{k, 1}{n}).series.values(outputs{k, 2});
            y = b.(outputs{k, 1}{n}).series.values(outputs{k, 2});
            if strcmp(outputs{k, 2}, 'rad')                             % an angle: the jump of 2 pi is not a difference
                d = max(d, max(abs(angle(exp(1i*(x - y))))));
            else
                d = max(d, max(abs(x - y)));
            end
            scale = max(scale, max(abs(y)));
        end
        err = max(err, d/scale);
    end
    f = chk(label, err, 0, 1e-3, 1);
end

function f = chk(label, got, expected, tol, scale)
%CHK  Largest difference between got and expected against tol, as a fraction of the largest value of each column (or of
%scale).
    if nargin < 5
        scale = max(abs(expected), [], 1);
    end
    err = max(max(abs(got - expected)./scale));
    if err <= tol
        s = 'OK';
    else
        s = 'FAIL';
    end
    fprintf('  %-90s largest difference %9.3g (max %.3g)  %s\n', label, err, tol, s);
    f = ~(err <= tol);
end
