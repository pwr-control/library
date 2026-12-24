function [u, s] = pem_fuel_cell_curve(p, i)
%PEM_FUEL_CELL_CURVE  Steady-state voltage of pem_fuel_cell/pem_fuel_cell (component pemfc_stack.pemfc_stack).
%
%   u = pem_fuel_cell_curve(p, i)         stack voltage [V] at the stack currents i [A]
%   [u, s] = pem_fuel_cell_curve(p, i)    s: the terms of the voltage and the derived quantities, same size as i
%
%   p is the parameter struct of the block (pem_fuel_cell_param_example, pem_fuel_cell_fit). The function holds the
%   same equations as the component with the gas pressures at their set values and the double layer at rest:
%
%       e      = (DH - T*DS)/(2F) + R*T/(2F)*log(pH2*sqrt(pO2))      reversible (Nernst) voltage of one cell
%       v_act  = A*asinh((i + i_n)/(2*i_0))                          activation: Tafel law, exchange and internal current
%       v_conc = B*g(i/i_lim),  g(x) = -log(1 - x)                   concentration, limiting current i_lim
%       u      = Ncells*(e - v_act - v_conc) - Rohm0*i
%
%   g continues as a straight line with the same slope above x = 0.98, so that the model stays solvable past the
%   limiting current. Fields of s: e, v_act, v_conc (per cell), u_ohm (stack), u_cell, p_el [W], q_heat [W]
%   (higher heating value: product water liquid), m_h2 [g/s], eff_lhv (electrical power over the lower heating
%   value of the hydrogen consumed) and r_diff [Ohm], the slope -du/di.

    c  = pem_fuel_cell_constants();
    i  = double(i);
    e  = (c.DH - p.T*c.DS)/(2*c.F) + c.R*p.T/(2*c.F)*log(p.pH2*sqrt(p.pO2));
    xa = (i + p.i_n)/(2*p.i_0);
    v_act = p.A*asinh(xa);
    x  = i/p.i_lim;
    g  = zeros(size(i));
    dg = zeros(size(i));
    lo = x <= c.x1;
    g(lo)   = -log(1 - x(lo));
    dg(lo)  = 1./(1 - x(lo));
    g(~lo)  = -log(1 - c.x1) + (x(~lo) - c.x1)/(1 - c.x1);
    dg(~lo) = 1/(1 - c.x1);
    v_conc = p.B*g;
    u = p.Ncells*(e - v_act - v_conc) - p.Rohm0*i;
    if nargout > 1
        s.e       = e + zeros(size(i));
        s.v_act   = v_act;
        s.v_conc  = v_conc;
        s.u_ohm   = p.Rohm0*i;
        s.u_cell  = u/p.Ncells;
        s.p_el    = u.*i;
        s.m_h2    = p.Ncells*(i + p.i_n)/(2*c.F)*c.MH2*1e3;
        s.q_heat  = p.Ncells*c.DH/(2*c.F)*(i + p.i_n) - u.*i;
        s.eff_lhv = u.*i./(p.Ncells*c.DH_lhv/(2*c.F)*(i + p.i_n));
        s.r_diff  = p.Ncells*(p.A./(2*p.i_0*sqrt(xa.^2 + 1)) + p.B*dg/p.i_lim) + p.Rohm0;
    end
end
