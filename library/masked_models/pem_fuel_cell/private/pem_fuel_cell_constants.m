function c = pem_fuel_cell_constants()
%PEM_FUEL_CELL_CONSTANTS  Constants of the component pemfc_stack.pemfc_stack, for the MATLAB functions of the block.
%
%   c = pem_fuel_cell_constants()
%
%   The same numbers as the private parameters of the component: change them in both places.

    c.F      = 96485.33212;     % [C/mol]     Faraday constant
    c.R      = 8.314462618;     % [J/(mol K)] gas constant
    c.p0     = 1e5;             % [Pa]        standard pressure, unit of the partial pressures
    c.DH     = 285.83e3;        % [J/mol]     enthalpy of H2 + 1/2 O2 -> H2O (liquid), 25 degC
    c.DS     = 163.30;          % [J/(mol K)] entropy lost by the same reaction
    c.DH_lhv = 241.83e3;        % [J/mol]     the same with the water as vapour (lower heating value)
    c.MH2    = 2.01588e-3;      % [kg/mol]    molar mass of hydrogen
    c.x1     = 0.98;            %             current over limiting current above which the concentration loss is a straight line
end
