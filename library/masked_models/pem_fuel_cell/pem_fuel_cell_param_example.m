function p = pem_fuel_cell_param_example()
%PEM_FUEL_CELL_PARAM_EXAMPLE  Parameter struct p of pem_fuel_cell/pem_fuel_cell.
%
%   p = pem_fuel_cell_param_example()
%
%   A stack of the 100 kW class with 400 cells of about 300 cm2, hydrogen and air, 70 degC: 391 V at no load, 273 V
%   and 82 kW at 300 A (1 A/cm2), 257 V and 103 kW at 400 A, limiting current 600 A. The numbers are typical values
%   of the literature, not those of a product: for a real stack take them from its polarization curve with
%   pem_fuel_cell_fit and keep the field names. Curve of the model: pem_fuel_cell_curve(p, i).
%
%   Every field is a parameter of the Simscape component pemfc_stack.pemfc_stack with the same name and unit, but
%   i_rated, which the block does not read.

    p.Ncells  = 400;        %         cells in series
    p.T       = 343.15;     % [K]     stack temperature
    p.pH2     = 1.5;        % [bar]   partial pressure of hydrogen at the anode catalyst, held by the supply
    p.pO2     = 0.3;        % [bar]   partial pressure of oxygen at the cathode catalyst (air at about 2 bar, humid)

    p.A       = 0.03;       % [V]     Tafel slope of one cell, natural logarithm (69 mV per decade)
    p.i_0     = 2.2e-4;     % [A]     exchange current
    p.i_n     = 0.24;       % [A]     internal current (hydrogen crossover): it sets the voltage at no load, 0.98 V per cell
    p.Rohm0   = 0.08;       % [Ohm]   ohmic resistance of the stack (0.2 mOhm per cell): what the current ripple sees
    p.B       = 0.03;       % [V]     concentration loss of one cell
    p.i_lim   = 600;        % [A]     limiting current with the oxygen pressure at pO2
    p.Cdlc    = 6/400;      % [F]     double-layer capacitance of the stack: 6 F per cell, in series

    p.Va      = 5e-6;       % [m^3]   anode volume of one cell
    p.Vc      = 8e-6;       % [m^3]   cathode volume of one cell
    p.tau_a   = 0.05;       % [s]     lag of the hydrogen flow on the current
    p.tau_c   = 0.1;        % [s]     lag of the air flow on the current
    p.tau_pa  = 0.1;        % [s]     time in which the anode pressure comes back to pH2
    p.tau_pc  = 0.1;        % [s]     the same for the cathode

    p.i_rated = 400;        % [A]     rated current, a reference for scaling and plots
end
