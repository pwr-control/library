function idx = pem_fuel_cell_m_index()
%PEM_FUEL_CELL_M_INDEX  Indices of the output m [8x1] of pem_fuel_cell/pem_fuel_cell (M of pemfc_stack.pemfc_stack).
%
%   idx = pem_fuel_cell_m_index()
%
%   Example, with m logged as a timeseries "m_fc":
%       idx = pem_fuel_cell_m_index();
%       plot(m_fc.Time, m_fc.Data(:, [idx.u idx.u_rev]))

    idx.u      = 1;    % [V]    stack voltage
    idx.i      = 2;    % [A]    stack current, positive out of fc+
    idx.u_rev  = 3;    % [V]    reversible (Nernst) voltage of the stack at the present pressures
    idx.u_c    = 4;    % [V]    activation and concentration loss of the stack (voltage across the double layer)
    idx.pH2    = 5;    % [bar]  hydrogen partial pressure at the anode
    idx.pO2    = 6;    % [bar]  oxygen partial pressure at the cathode
    idx.m_h2   = 7;    % [g/s]  hydrogen consumed by the stack
    idx.q_heat = 8;    % [W]    heat released in the stack (product water liquid)
    idx.n      = 8;
end
