function p = fuse_fit(In, I2t_pre, I2t_tot, E, P, t, I, Ic, how, n)
%FUSE_FIT  Parameters of the component fuse.fuse from the datasheet of a fuse.
%
%   p = fuse.fuse_fit(In, I2t_pre, I2t_tot, E, P, t, I)
%       In       rated current [A RMS]
%       I2t_pre  pre-arcing I2t [A^2*s]
%       I2t_tot  total (clearing) I2t at the working voltage E [A^2*s]: the value of the datasheet at
%                the rated voltage, times its voltage correction factor for another voltage
%       E        working voltage [V RMS]
%       P        power loss at the rated current [W]
%       t, I     points of the time-current curve: melting time [s] and current [A RMS], from 1 ms or
%                less to 100 s or more. Take five points between 1 and 10 ms, where the curve bends,
%                and two for each decade elsewhere
%   p = fuse.fuse_fit(In, I2t_pre, I2t_tot, E, P, t, I, Ic, how, n)
%       Ic       largest prospective current of the datasheet test [A RMS], default 100e3
%       how      what the melting follows, 'short' (default) or 'curve': see below
%       n        number of cells, default 7
%
%   p has the parameters of the block, In, R, a, tau and U_arc, and what tells how good the fit is:
%       err      largest relative error of the current over the points and the short circuits fitted
%       I2t_pre, I_min   pre-arcing I2t of a short pulse and smallest melting current of the cells
%       test     the test that gives I2t_tot: prospective current Ip [A], closing angle [deg], melting
%                time tm [s], current at the melting im [A], pre-arcing part of the I2t, clearing
%                time tc [s], energy of the arc [J]
%   Without an output the parameters are printed, ready for the dialog of the block. With an empty
%   I2t_tot or E only the melting is fitted and U_arc is NaN.
%
%   Cells. A constant current I melts the fuse of the block after the time t given by
%       (I/In)^2 * sum(a.*(1 - exp(-t./tau))) = 1
%   The time constants are evenly spaced on a logarithmic scale; for each choice of the first and of
%   the last one the coefficients a come from a linear least squares fit with a >= 0 (lsqnonneg), and
%   the choice with the smallest largest error is kept. The pre-arcing I2t is always the limit for a
%   very short pulse; the rest depends on the use:
%   'short'  to protect a semiconductor. The current of a short circuit starts from zero and is not
%            symmetrical, so its melting time cannot be read on the curve. The guides of the
%            manufacturers compare with the curve the RMS value of the current from the start of the
%            fault: the fuse melts when the integral of i^2 is I(t)^2*t. The cells are fitted on nine
%            short circuits melted in this way (closed at the zero of the voltage, power factor 0.15,
%            50 Hz, up to Ic) and on the points of the curve from 40 ms, two cycles, on. Below 40 ms a
%            constant current melts the block later than the curve, up to 30 % in current.
%   'curve'  to see if the fuse stands an inrush or a pulse. The cells are fitted on every point of the
%            curve. In a short circuit the block melts earlier than with the method of the guides, at
%            a current up to 20 % lower: do not use it to protect a semiconductor.
%
%   Arc voltage. The clearing test of the datasheet: source of E volts with an impedance of power
%   factor 0.15, prospective currents of 30, 40 and 50 times In and Ic, closed from 0 to 90 degrees
%   after the zero of the voltage, every 5 degrees. U_arc is the constant voltage for which the largest
%   total I2t of the test is I2t_tot.
%
%   Example, the default values of the block (Eaton Bussmann 170M7532):
%       t = [0.1 0.3 1 2 3 5 7 10 14 20 30 40 70 100 300 1e3 3e3 1e4 3e4 1e5 3e5 1e6]*1e-3;
%       I = [130 78 44.9 34.1 29.4 25.1 23.4 22.3 21.5 21 20.4 20 19.5 19.2 18 16.2 13.9 11.3 8.73 ...
%            6.36 4.82 3.73]*1e3;
%       fuse.fuse_fit(1800, 1.7e6, 11e6, 1250, 280, t, I)

    if nargin < 8 || isempty(Ic)
        Ic = 100e3;
    end
    if nargin < 9 || isempty(how)
        how = 'short';
    end
    if nargin < 10 || isempty(n)
        n = 7;
    end
    t = t(:);
    I = I(:);
    assert(any(strcmp(how, {'short', 'curve'})), 'fuse_fit: how must be short or curve');
    assert(numel(t) == numel(I) && numel(t) >= n, ...
        'fuse_fit: t and I must have the same length, at least %d points', n);
    assert(all(t > 0) && all(diff(t) > 0) && all(diff(I) < 0), ...
        'fuse_fit: the times must increase and the currents decrease');
    assert(t(1) <= 1e-3 && t(end) >= 100, 'fuse_fit: the curve must go from 1 ms or less to 100 s or more');

    % --------------------------------------------------------------------------------- melting: the cells
    s = struct('t', {}, 'q', {});
    fitted = true(size(t));
    if strcmp(how, 'short')
        s = short_circuits(t, I, I2t_pre, Ic);
        fitted = t > 0.0399;
    end
    y = (I(fitted)/In).^2;
    ty = t(fitted);
    p = struct('In', In, 'R', P/In^2, 'a', [], 'tau', [], 'U_arc', NaN, 'err', Inf);
    for t1 = logspace(-4, log10(3e-3), 20)                              % first time constant
        for tn = logspace(log10(t(end)/50), log10(t(end)/2), 16)        % last one
            tau = logspace(log10(t1), log10(tn), n);
            H = zeros(numel(s), n);                 % heating of the cells when the short circuits melt the fuse
            for k = 1:numel(s)
                H(k, :) = sum(s(k).q.*exp((s(k).t - s(k).t(end))./tau), 1)./tau;
            end
            A = [y.*(1 - exp(-ty./tau)); H/In^2; I2t_pre/In^2./tau];
            a = lsqnonneg(A, ones(size(A, 1), 1));
            err = max(abs(1./sqrt(A*a) - 1));
            if err < p.err
                p.err = err;
                p.a = a.';
                p.tau = tau;
            end
        end
    end
    p.I2t_pre = In^2/sum(p.a./p.tau);
    p.I_min = In/sqrt(sum(p.a));
    p.test = [];

    % ------------------------------------------------------------------------------- arc: the clearing test
    if ~isempty(I2t_tot) && ~isempty(E)
        c = melting_test(p, E, Ic);
        lo = E;                       % a lower arc voltage lets more I2t through
        hi = 6*E;
        for k = 1:40
            U = (lo + hi)/2;
            if clearing(c, U) > I2t_tot
                lo = U;
            else
                hi = U;
            end
        end
        assert(hi < 5.99*E, ['fuse_fit: no arc voltage gives a total I2t of %g A^2*s, ' ...
            'the pre-arcing part alone is larger'], I2t_tot);
        p.U_arc = (lo + hi)/2;
        [~, p.test] = clearing(c, p.U_arc);
    end

    if nargout == 0
        fprintf('In    = %g A\nR     = %.3g Ohm\n', p.In, p.R);
        fprintf('a     = [%s]\n', strtrim(sprintf('%.4g ', p.a)));
        fprintf('tau   = [%s] s\n', strtrim(sprintf('%.4g ', p.tau)));
        fprintf('U_arc = %.4g V\n', p.U_arc);
        fprintf('current within %.2g %%, pre-arcing I2t %.3g A^2*s, smallest melting current %.4g A\n', ...
            100*p.err, p.I2t_pre, p.I_min);
        clear p
    end
end

function s = short_circuits(t, I, I2t_pre, Ic)
%SHORT_CIRCUITS  Asymmetrical short circuits, 50 Hz, with the melting instant of the guides of the
%   manufacturers: the RMS value of the current from the start of the fault meets the time-current curve.
%   s(k).t goes from zero to the melting, s(k).q is i^2 times the step (trapezoidal rule).
    w0 = 2*pi*50;
    pf = 0.15;
    h = 1e-5;
    x = (0:h:0.02).';
    ph = acos(pf);
    i = sqrt(2)*(sin(w0*x - ph) + sin(ph)*exp(-w0*x*pf/sqrt(1 - pf^2)));    % 1 A, closed at the zero of the voltage
    x = x(1:find(i(2:end) < 0, 1));                                         % the first half-wave
    q = i(1:numel(x)).^2;
    W = [0; cumsum((q(2:end) + q(1:end-1))/2*h)];
    m = exp(interp1(log(t), log(I), log(max(x, t(1))))).^2.*x;              % I2t that melts the fuse at the time x
    m(x < t(1)) = I2t_pre;
    Ip = logspace(log10(0.8*exp(interp1(log(t), log(I), log(0.01)))), log10(Ic), 9);
    s = struct('t', {}, 'q', {});
    for k = 1:numel(Ip)
        j = find(Ip(k)^2*W(2:end) >= m(2:end), 1) + 1;
        if ~isempty(j)
            g = h*ones(j, 1);
            g([1 j]) = h/2;
            s(end + 1) = struct('t', x(1:j), 'q', Ip(k)^2*q(1:j).*g); %#ok<AGROW>
        end
    end
    assert(~isempty(s), 'fuse_fit: no short circuit up to %g A melts the fuse in the first half-wave', Ic);
end

function c = melting_test(p, E, Ic)
%MELTING_TEST  The clearing test up to the melting, one column for each prospective current and closing
%   angle: the current of an R-L circuit closed on the intact fuse at the angle th is known exactly,
%   the cells are advanced with the mean of i^2 over each step (Simpson).
    w0 = 2*pi*50;
    pf = 0.15;
    h = 1e-5;
    Ip = [30 40 50]*p.In;
    [th, Ip] = meshgrid((0:5:90)*pi/180, [Ip(Ip < Ic) Ic]);
    c.th = th(:).';
    c.Ip = Ip(:).';
    Z = E./c.Ip;
    c.R = pf*Z;
    c.L = sqrt(1 - pf^2)*Z/w0;
    c.Epk = sqrt(2)*E;
    c.w0 = w0;
    c.h = h;
    i = rl_current(c, c.R + p.R, 0, 0, 0);
    m = numel(c.th);
    x = zeros(numel(p.tau), m);
    ek = exp(-h./p.tau(:));
    W = zeros(1, m);
    w = zeros(1, m);
    c.tm = nan(1, m);
    c.Wm = nan(1, m);
    for k = 0:round(0.03/h)
        q = (i(k*h).^2 + 4*i((k + 0.5)*h).^2 + i((k + 1)*h).^2)/6;
        x = x.*ek + p.a(:).*(1 - ek)*(q/p.In^2);
        w1 = sum(x, 1);
        now = isnan(c.tm) & w1 >= 1;
        f = (1 - w)./(w1 - w);                       % melting inside the step
        c.tm(now) = (k + f(now))*h;
        c.Wm(now) = W(now) + f(now).*q(now)*h;
        W = W + q*h;
        w = w1;
        if ~any(isnan(c.tm))
            break
        end
    end
    assert(~any(isnan(c.tm)), 'fuse_fit: the fuse does not melt in the clearing test at %g A', max(c.Ip));
    c.im = i(c.tm);
end

function [Wmax, d] = clearing(c, U)
%CLEARING  Largest total I2t of the test with the arc voltage U, from the melting to the zero of the current.
    Ra = 1e-4;                                       % R_arc of the block
    s = sign(c.im);
    i = rl_current(c, c.R + Ra, c.tm, c.im, s*U);
    t = (0:c.h:0.025).';
    y = max(s.*i(t), 0);
    [~, k] = max(y <= 0, [], 1);                     % first instant without current
    assert(all(k > 1), 'fuse_fit: the arc voltage %g V does not clear the test', U);
    j = sub2ind(size(y), k - 1, 1:numel(k));         % the instant before: the current goes to zero from there
    ya = y(j);
    slope = (c.Epk*sin(c.w0*(c.tm + t(k - 1).') + c.th).*s - U - (c.R + Ra).*ya)./c.L;
    dt = min(-ya./slope, c.h);
    S = [zeros(1, numel(k)); cumsum((y(2:end, :).^2 + y(1:end-1, :).^2)/2*c.h, 1)];
    Q = [zeros(1, numel(k)); cumsum((y(2:end, :) + y(1:end-1, :))/2*c.h, 1)];
    Wa = S(j) + ya.^2.*dt/3;
    [Wmax, b] = max(c.Wm + Wa);
    d = struct('Ip', c.Ip(b), 'angle', c.th(b)*180/pi, 'tm', c.tm(b), 'im', abs(c.im(b)), 'I2t_pre', c.Wm(b), ...
        'tc', c.tm(b) + t(k(b) - 1) + dt(b), 'E_arc', U*(Q(j(b)) + ya(b)*dt(b)/2) + Ra*Wa(b));
end

function f = rl_current(c, R, t0, i0, U)
%RL_CURRENT  Current of the circuit from the time t0, where it is i0, against the constant voltage U:
%   L*di/dt = Epk*sin(w0*(t0 + t) + th) - R*i - U, as a function of t.
    Z = hypot(R, c.w0*c.L);
    ph = atan2(c.w0*c.L, R);
    g = @(t) c.Epk./Z.*sin(c.w0*(t0 + t) + c.th - ph) - U./R;
    f = @(t) g(t) + (i0 - g(0)).*exp(-t.*R./c.L);
end
