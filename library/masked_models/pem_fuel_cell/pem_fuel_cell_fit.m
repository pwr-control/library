function [p, fit] = pem_fuel_cell_fit(i, u, Ncells, varargin)
%PEM_FUEL_CELL_FIT  Parameter struct p of pem_fuel_cell/pem_fuel_cell from a polarization curve.
%
%   p = pem_fuel_cell_fit(i, u, Ncells)                 i [A], u [V]: points of the curve of the stack
%   p = pem_fuel_cell_fit(i, u, Ncells, name, value, ...)
%   [p, fit] = pem_fuel_cell_fit(...)                   fit.u: voltage of the model at i, fit.err = fit.u - u,
%                                                       fit.rms and fit.max [V]
%
%   Options (default):
%     'T'       stack temperature [K] (343.15)
%     'pH2'     partial pressure of hydrogen at the anode [bar] (1.5)
%     'pO2'     partial pressure of oxygen at the cathode [bar] (0.3)
%     'i_lim'   limiting current [A]: a number, 'auto' (the best of a set of values above max(i)) or 'none' (no
%               concentration loss: B = 0) ('none')
%     'i_n'     internal current [A]; [] = from the point at no load, or 0.002*max(i) when the curve has none ([])
%     'Rohm0'   ohmic resistance of the stack [Ohm], when it is known from a measurement at high frequency or a
%               current step; [] = from the curve ([])
%     'C_cell'  double-layer capacitance of one cell [F] (6: 20 mF/cm2 on 300 cm2)
%
%   With the reversible voltage e fixed by T, pH2 and pO2, the cell voltage of the model
%       u/Ncells = e - A*log((i + i_n)/i_0) - (Rohm0/Ncells)*i - B*g(i/i_lim)
%   is linear in [e + A*log(i_0), A, Rohm0/Ncells, B] once i_n and i_lim are given (the asinh of the component is the
%   logarithm for any current above i_0): these four come from a least-squares problem with all of them not negative
%   (lsqnonneg), and i_n from a search in one dimension around it. The point at no load only fixes i_n. A real curve
%   is taken with pressure, humidity and air flow that change with the load, the model keeps them constant: expect
%   residuals of 1 to 2 % on such a curve, and check fit.err. On such a curve the split between activation and
%   ohmic loss is also weak (Rohm0 can come out as zero): Rohm0 is what a converter sees at its ripple frequency,
%   so give it as an option when it is known.
%   The gas volumes, the time constants of the supply and the double layer are not in a polarization curve: the
%   function fills them with the values of pem_fuel_cell_param_example scaled to max(i). Change them afterwards.

    opt = struct('T', 343.15, 'pH2', 1.5, 'pO2', 0.3, 'i_lim', 'none', 'i_n', [], 'Rohm0', [], 'C_cell', 6);
    assert(mod(numel(varargin), 2) == 0, 'pem_fuel_cell_fit: options come in name, value pairs');
    for k = 1:2:numel(varargin)
        assert(isfield(opt, varargin{k}), 'pem_fuel_cell_fit: unknown option %s', varargin{k});
        opt.(varargin{k}) = varargin{k + 1};
    end
    i = double(i(:));
    u = double(u(:));
    assert(numel(i) == numel(u) && numel(i) >= 4, 'pem_fuel_cell_fit: i and u need the same length, at least 4 points');
    assert(all(i >= 0) && Ncells >= 1, 'pem_fuel_cell_fit: currents not negative and Ncells at least 1');

    c     = pem_fuel_cell_constants();
    e     = (c.DH - opt.T*c.DS)/(2*c.F) + c.R*opt.T/(2*c.F)*log(opt.pH2*sqrt(opt.pO2));
    v     = u/Ncells;
    i_max = max(i);
    assert(all(v < e), 'pem_fuel_cell_fit: a point is above the reversible voltage %.3f V per cell: check Ncells, T and the pressures', e);

    if ischar(opt.i_lim) && strcmp(opt.i_lim, 'none')
        lims = Inf;
    elseif ischar(opt.i_lim) && strcmp(opt.i_lim, 'auto')
        lims = [Inf, i_max*[1.03 1.06 1.1 1.15 1.2 1.3 1.5 2 3]];
    else
        lims = opt.i_lim;
        assert(isscalar(lims) && lims > i_max, 'pem_fuel_cell_fit: i_lim must be above the largest current of the curve');
    end

    if isempty(opt.Rohm0)
        r_cell = NaN;
    else
        r_cell = opt.Rohm0/Ncells;
    end
    has_ocv = min(i) <= 0.005*i_max;
    best.res = Inf;
    for i_lim = lims
        if ~isempty(opt.i_n)
            [res, x] = linear_fit(i, v, opt.i_n, i_lim, r_cell, c.x1);
            i_n = opt.i_n;
        elseif has_ocv
            cost = @(z) linear_fit(i, v, 10^z, i_lim, r_cell, c.x1);
            z = fminbnd(cost, log10(1e-5*i_max), log10(0.05*i_max), optimset('TolX', 1e-6));
            i_n = 10^z;
            [res, x] = linear_fit(i, v, i_n, i_lim, r_cell, c.x1);
        else
            i_n = 0.002*i_max;
            [res, x] = linear_fit(i, v, i_n, i_lim, r_cell, c.x1);
        end
        if res < best.res*(1 - 1e-6)
            best = struct('res', res, 'x', x, 'i_n', i_n, 'i_lim', i_lim);
        end
    end
    x = best.x;
    assert(x(2) > 0, 'pem_fuel_cell_fit: no activation loss found (A = 0): the curve does not fall like a logarithm at low current');

    p.Ncells = Ncells;
    p.T      = opt.T;
    p.pH2    = opt.pH2;
    p.pO2    = opt.pO2;
    p.A      = x(2);
    p.i_0    = exp((x(1) - e)/x(2));
    p.i_n    = best.i_n;
    p.Rohm0  = x(3)*Ncells;
    p.B      = x(4);
    if isinf(best.i_lim) || p.B == 0
        p.B     = 0;
        p.i_lim = 2*i_max;
    else
        p.i_lim = best.i_lim;
    end
    d = pem_fuel_cell_param_example();
    p.Cdlc   = opt.C_cell/Ncells;
    p.Va     = d.Va*i_max/d.i_rated;
    p.Vc     = d.Vc*i_max/d.i_rated;
    p.tau_a  = d.tau_a;
    p.tau_c  = d.tau_c;
    p.tau_pa = d.tau_pa;
    p.tau_pc = d.tau_pc;
    p.i_rated = i_max;

    fit.u   = pem_fuel_cell_curve(p, i);
    fit.err = fit.u - u;
    fit.rms = sqrt(mean(fit.err.^2));
    fit.max = max(abs(fit.err));
end

% ------------------------------------------------------------------------------------------------------
function [res, x] = linear_fit(i, v, i_n, i_lim, r_cell, x1)
%LINEAR_FIT  Least squares of v = x1 - x2*log(i + i_n) - x3*i - x4*g(i/i_lim), all x not negative; x3 = r_cell
%   when r_cell is a number.
    g = zeros(size(i));
    if isfinite(i_lim)
        xl = i/i_lim;
        lo = xl <= x1;
        g(lo)  = -log(1 - xl(lo));
        g(~lo) = -log(1 - x1) + (xl(~lo) - x1)/(1 - x1);
    end
    C = [ones(size(i)), -log(i + i_n), -i, -g];
    free = [true, true, isnan(r_cell), true];
    x = [0; 0; r_cell; 0];
    d = v;
    if ~free(3)
        d = v - C(:, 3)*r_cell;
    end
    s = max(abs(C(:, free)), [], 1);
    s(s == 0) = 1;
    x(free) = lsqnonneg(C(:, free)./s, d)./s(:);
    res = norm(C*x - v);
end
