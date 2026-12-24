function update_pem_fuel_cell()
%UPDATE_PEM_FUEL_CELL  Build or update the library pem_fuel_cell.slx: block pem_fuel_cell, a PEM fuel cell stack in one block.
%
%   update_pem_fuel_cell
%
%   The stack is the Simscape language component pemfc_stack.pemfc_stack (../../foundation/electrochemical/+pemfc_stack,
%   compiled into pemfc_stack_lib.slx with "ssc_build pemfc_stack" from that folder); this block gives it one mask
%   parameter, the struct p, and one measurement output. Run this function (library on the path, any folder) to
%   create the library from scratch or after a change of the parameters or outputs of the component: when
%   pem_fuel_cell.slx does not exist it is built next to this file, otherwise the block is refreshed; blocks, ports
%   and lines are added only when missing, so the function can be run again. Commit pem_fuel_cell.slx.
%
%   Build order (MATLAB, library on the path):
%       cd library/foundation/electrochemical
%       ssc_build pemfc_stack                  % -> pemfc_stack_lib.slx
%       cd ../../masked_models/pem_fuel_cell
%       update_pem_fuel_cell                   % -> pem_fuel_cell.slx
%
%   Interface of pem_fuel_cell/pem_fuel_cell
%     physical  fc+, fc- (right): the terminals of the stack, current positive out of fc+; the model needs an
%               Electrical Reference and a Solver Configuration on the network of the block
%     output    m   [8x1] u [V], i [A], reversible voltage of the stack [V], activation and concentration loss [V],
%                   pH2 [bar], pO2 [bar], hydrogen consumed [g/s], heat released [W]; indices in pem_fuel_cell_m_index.m
%     mask      p   parameter struct, e.g. pem_fuel_cell_param_example() or pem_fuel_cell_fit(i, u, Ncells)
%   Inside: stack (ssc block, every parameter p.<name>), meas (PS-Simulink Converter, dimensionless).

    lib    = 'pem_fuel_cell';
    sub    = 'pem_fuel_cell';
    blk    = [lib '/' sub];
    sscpkg = 'pemfc_stack';
    ssclib = [sscpkg '_lib'];
    here   = fileparts(mfilename('fullpath'));
    assert(exist(ssclib, 'file') == 4, ['update_pem_fuel_cell: %s.slx not found on the path: build the Simscape ' ...
        'component first (cd library/foundation/electrochemical; ssc_build %s)'], ssclib, sscpkg);

    % ---- the ssc block: the only block of the package library
    load_system(ssclib);
    ssc_blocks = find_system(ssclib, 'SearchDepth', 1, 'Type', 'block');
    assert(~isempty(ssc_blocks), 'update_pem_fuel_cell: no block found in %s', ssclib);
    ssc_src = ssc_blocks{1};

    % ---- library and masked subsystem
    created = exist(lib, 'file') ~= 4;
    if created
        new_system(lib, 'Library');
    else
        load_system(lib);
        set_param(lib, 'Lock', 'off');
    end
    if isempty(find_system(lib, 'SearchDepth', 1, 'Type', 'block', 'Name', sub))     % blocks only: the library has the same name
        add_block('built-in/SubSystem', blk, 'Position', [200 150 330 260]);
    end

    % ---- stack: every parameter of the component from p
    st = add_once(blk, 'stack', ssc_src, 'Position', [120 80 260 290]);
    names = {'Ncells', 'T', 'pH2', 'pO2', 'A', 'i_0', 'i_n', 'Rohm0', 'B', 'i_lim', 'Cdlc', ...
             'Va', 'Vc', 'tau_a', 'tau_c', 'tau_pa', 'tau_pc'};
    for k = 1:numel(names)
        set_param(st, names{k}, ['p.' names{k}]);
    end
    ph_st = get_param(st, 'PortHandles');
    assert(isempty(ph_st.LConn) && numel(ph_st.RConn) == 7, ['update_pem_fuel_cell: %s has %d left and %d right ' ...
        'physical ports, 0 and 7 expected (u+, u-, pH2*, pO2*, mH2net, mO2net, M)'], st, numel(ph_st.LConn), numel(ph_st.RConn));

    % ---- converter and ports
    meas = add_once(blk, 'meas', 'nesl_utility/PS-Simulink Converter', 'Position', [340 263 370 283]);
    set_param(meas, 'Unit', '1');
    mout = add_once(blk, 'm',   'built-in/Outport', 'Port', '1', 'Position', [420 266 450 280]);
    cpp  = add_once(blk, 'fc+', 'nesl_utility/Connection Port', 'Side', 'Right', 'Port', '1', 'Orientation', 'left', ...
                    'Position', [340 88 370 102]);     % orientation left: the port of the block faces the stack
    cpn  = add_once(blk, 'fc-', 'nesl_utility/Connection Port', 'Side', 'Right', 'Port', '2', 'Orientation', 'left', ...
                    'Position', [340 118 370 132]);

    % ---- lines (added only when the destination port is free)
    ph_m = get_param(meas, 'PortHandles');
    link_once(blk, ph_st.RConn(1), conn_port(cpp));                   % u+ -> fc+
    link_once(blk, ph_st.RConn(2), conn_port(cpn));                   % u- -> fc-
    link_once(blk, ph_st.RConn(7), ph_m.LConn(1));                    % M of the stack -> PS-Simulink
    link_once(blk, ph_m.Outport(1), port1(mout, 'Inport'));           % -> output m

    % ---- mask: parameter p, Help, port labels, description
    mk = Simulink.Mask.get(blk);
    if isempty(mk)
        mk = Simulink.Mask.create(blk);
    end
    try
        pp = mk.getParameter('p');
    catch
        pp = [];
    end
    if isempty(pp)
        mk.addParameter('Type', 'edit', 'Name', 'p', 'Prompt', 'Parameter struct p', ...
            'Value', 'pem_fuel_cell_param_example()');
    end
    mk.Type = 'PEM fuel cell stack';
    mk.Help = ['web(''https://github.com/pwr-control/library/blob/main/library/masked_models/pem_fuel_cell/' ...
               'README.md'', ''-browser'')'];
    mk.Display = sprintf([ ...
        'disp(sprintf(''PEM\\nfuel cell''));\n' ...
        'port_label(''RConn'', 1, ''fc+'');\n' ...
        'port_label(''RConn'', 2, ''fc-'');\n' ...
        'port_label(''output'', 1, ''m'');']);
    mk.Description = sprintf(['PEM fuel cell stack at constant temperature, seen from its two terminals: reversible ' ...
        '(Nernst) voltage at the stack temperature and at the partial pressures of hydrogen and oxygen, activation ' ...
        'loss (Tafel law with exchange and internal current), concentration loss with a limiting current that ' ...
        'follows the oxygen pressure, double-layer capacitance across the two, ohmic resistance, and the gas ' ...
        'pressures after a change of load (lag of the supply and recovery of the pressure). Simscape language ' ...
        'component pemfc_stack.pemfc_stack (library/foundation/electrochemical/+pemfc_stack). The run starts at ' ...
        'steady state. Ports: fc+, fc- right, current positive out of fc+; m (8x1): voltage [V], current [A], ' ...
        'reversible voltage of the stack [V], activation and concentration loss [V], pH2 [bar], pO2 [bar], ' ...
        'hydrogen consumed [g/s], heat released [W] (pem_fuel_cell_m_index.m). Parameter p: struct of ' ...
        'pem_fuel_cell_param_example.m, or from a polarization curve with pem_fuel_cell_fit.m; steady-state curve ' ...
        'of the block with pem_fuel_cell_curve.m.']);

    if created
        save_system(lib, fullfile(here, [lib '.slx']));
    else
        save_system(lib);
    end
    fprintf('%s: built on %s, saved %s\n', blk, ssc_src, get_param(lib, 'FileName'));
    close_system(lib);
end

% ------------------------------------------------------------------------------------------------------
function h = add_once(sys, name, source, varargin)
%ADD_ONCE  Handle of the block sys/name, added from source with the given parameters when missing.
    path = [sys '/' name];
    if isempty(find_system(sys, 'LookUnderMasks', 'all', 'SearchDepth', 1, 'Name', name))
        h = add_block(source, path, varargin{:});
    else
        h = get_param(path, 'Handle');
    end
end

% ------------------------------------------------------------------------------------------------------
function h = port1(blk_h, kind)
%PORT1  First port of the given kind ('Inport' or 'Outport') of a block handle.
    ph = get_param(blk_h, 'PortHandles');
    h = ph.(kind)(1);
end

% ------------------------------------------------------------------------------------------------------
function h = conn_port(blk_h)
%CONN_PORT  The single physical port of a Connection Port block.
    ph = get_param(blk_h, 'PortHandles');
    hs = [ph.LConn(:); ph.RConn(:)];
    assert(numel(hs) == 1, 'update_pem_fuel_cell: Connection Port block with %d physical ports', numel(hs));
    h = hs(1);
end

% ------------------------------------------------------------------------------------------------------
function link_once(sys, src_h, dst_h)
%LINK_ONCE  add_line(sys, src_h, dst_h) unless the destination port already has a line (signal or physical).
    if get_param(dst_h, 'Line') == -1
        add_line(sys, src_h, dst_h, 'autorouting', 'on');
    end
end
