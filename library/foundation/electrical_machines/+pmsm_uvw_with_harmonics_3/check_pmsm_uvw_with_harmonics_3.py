#!/usr/bin/env python3
"""Checks of pmsm_uvw_with_harmonics_3, the PMSM written in the phases u, v, w with harmonics in the magnet flux.

Pure Python (numpy only, no Simscape). The equations are not retyped: the .ssc file is read and its equations are
evaluated as they are written. check_syn_rm_uvw.py uses the same reader for the synchronous reluctance motor, and
../check_motors.py for the other motors.

The reference is an independent model of the machine: a dq0 inductance matrix, and the magnet flux linkage of ONE
phase as a function of the angle, the same for the other two phases 120 degrees later. Voltages are the numerical
derivative of the flux linkages along the motion, the torque is the derivative of the co-energy.

  A. structure: ports in the order of the built library, equations = variables + outputs, equations with der() =
     differentiated variables (the Simscape rule), initial targets of the states;
  B. 300 random points (currents and their derivatives, speed, angle, harmonics): voltages, torque, flux linkages,
     dq quantities, powers;
  C. runs in time: star without neutral, sinusoidal supply at constant speed: no 3rd harmonic current, 5th, 7th and
     11th harmonic currents against the closed form; energy balance of a run with free shaft; friction with both
     directions of rotation;
  D. reference values of ../+syn_rm_uvw/test_syn_rm_uvw.m (same circuit in Simscape).

Run:  python3 check_pmsm_uvw_with_harmonics_3.py      (exit code 0 if all pass)
"""
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SHIFT = np.array([0.0, -2*math.pi/3, 2*math.pi/3])          # phases u, v, w
UNITS = {'percent': 0.01, 'kW': 1e3, 'rpm': math.pi/30}     # the other units of the files are SI
PORTS_LEFT = ['uu_p', 'uv_p', 'uw_p', 'uu_n', 'uv_n', 'uw_n', 'psi_m']
PORTS_RIGHT = ['S', 'id_out', 'iq_out', 'ud_out', 'uq_out', 'ed_out', 'eq_out', 'iu_out', 'iv_out', 'iw_out',
               'psi_r_u_out', 'psi_r_v_out', 'psi_r_w_out', 'psi_r_d_out', 'psi_r_q_out', 'psi_r_alpha_out',
               'psi_r_beta_out', 'tau_out', 'omega_out', 'omega_m_out', 'theta_out', 'pin_out', 'pout_out']

STATES = ['omega', 'theta', 'iu', 'iv']                      # with an initial target; iw follows in a star
STATE = ['iu', 'iv', 'iw', 'd_iu', 'd_iv', 'd_iw', 'omega', 'd_omega', 'theta', 'psi_m']
EYE, ONE = np.eye(3).tolist(), np.ones(3)

n_checks = 0
n_failed = 0


def check(label, got, expected, tol):
    """compare numbers, arrays (largest difference) or anything else (equality); tol is absolute"""
    global n_checks, n_failed
    n_checks += 1
    if tol is None:
        ok, text = got == expected, f'got {got}, expected {expected}'
        if ok and isinstance(got, list):
            text = f'{len(got)} names in the expected order'
    else:
        err = float(np.max(np.abs(np.asarray(got, float) - np.asarray(expected, float))))
        ok = err <= tol
        text = f'got {float(got):.6g}, expected {float(expected):.6g}' if np.ndim(got) == 0 else \
            f'largest difference {err:.2g} on values up to {np.max(np.abs(expected)):.3g}'
    n_failed += not ok
    print(f'   {label:70s} {text:58s} {"OK" if ok else "FAIL"}')
    return ok


def summary():
    print(f'\n{n_checks} checks, ' + ('all passed' if n_failed == 0 else f'{n_failed} FAILED'))
    return 1 if n_failed else 0


# ------------------------------------------------------------------------------------------------ reader of the .ssc
def _python(e):
    """Simscape expression -> Python; der(x) and x.der -> d_x, node.v -> node_v"""
    e = e.replace('^', '**')
    e = re.sub(r'\bder\((\w+)\)|\b(\w+)\.der\b', lambda m: 'd_' + (m.group(1) or m.group(2)), e)
    return ' '.join(re.sub(r'\b([A-Za-z]\w*)\.(v|w|i|t)\b', r'\1_\2', e).split())


def _names(e):
    return set(re.findall(r'[A-Za-z_]\w*', e)) - {'sin', 'cos', 'sqrt', 'abs', 'mod', 'atan2', 'pi'}


class Component:
    """Declarations and equations of a machine component, and their evaluation from the quantities in `state`"""

    state = STATE

    def __init__(self, path, **parameters):
        raw = open(path, encoding='utf8').read().replace('\r', '')
        self.sides = {n: side for n, side in re.findall(r'^\s*(\w+)\s*=[^%\n]*%[^\n]*:(left|right)\s*$', raw, re.M)}
        text = re.sub(r'\.\.\.[^\n]*\n', ' ', re.sub(r'%[^\n]*', '', raw))
        self.members, self.units, self.values, self.priority, self.lets, self.equations = {}, {}, {}, {}, [], []
        for kind, body in re.findall(r'^    (nodes|inputs|outputs|parameters|variables|intermediates|branches|equations)'
                                     r' *(?:\([^)]*\))? *\n(.*?)^    end', text, re.M | re.S):
            if kind == 'equations':
                head, body = re.search(r'\blet\b(.*?)\bin\b(.*)\bend\b', body, re.S).groups()
                self.lets += [s.split('=', 1) for s in head.split(';') if s.strip()]
                self.equations = [s.split('==') for s in body.split(';') if s.strip()]
                continue
            items = [s.strip().split('=', 1) for s in body.split(';') if s.strip()]
            if kind == 'intermediates':
                self.lets += items
                continue
            self.members.setdefault(kind, []).extend(i[0].strip() for i in items)
            for n, e in (i for i in items if len(i) == 2 and '{' in i[1]):
                value = re.search(r"\{\s*([^{}]*?)\s*,\s*'(.*?)'\s*\}", e)    # None: the value is a parameter
                if value:
                    self.values[n.strip()], self.units[n.strip()] = value.groups()
                if 'priority.' in e:
                    self.priority[n.strip()] = (re.search(r'priority\.(\w+)', e).group(1),
                                                float(value.group(1)) if value else None)
        self.lets = [(a.strip(), _python(b)) for a, b in self.lets]
        self.equations = [(_python(a), _python(b)) for a, b in self.equations]
        self.p = {n: float(eval(_python(self.values[n]))) for n in self.members['parameters']}   # units of the file
        unknown = set(parameters) - set(self.p)
        assert not unknown, unknown
        self.p.update(parameters)
        self._compile()

    def ports(self, side):
        """ports of one side in the order of the block, which is the order of the declarations"""
        return [n for n, s in self.sides.items() if s == side]

    def _compile(self):
        """put the equations in the order of calculation and turn them into Python functions"""
        si = {n: v*UNITS.get(self.units[n], 1.0) for n, v in self.p.items()}
        self.space = {'sin': math.sin, 'cos': math.cos, 'sqrt': math.sqrt, 'abs': abs, 'pi': math.pi,
                      'atan2': math.atan2, 'mod': lambda a, b: a % b, **si}
        # the voltages of the nodes and S.w are given by the circuit and by omega
        todo = [('S_w', 'omega/pp') if f'{a} == {b}' == 'omega == pp*S_w' else (a, b) for a, b in self.equations
                if not re.search(r'_[pn]_v\b', b)]
        # two flux linkages with no equation of their own: they come from the second equation of id and of iq
        self.implicit = [n for n in ('psi_s_d', 'psi_s_q') if n in self.members['variables'] and
                         n not in [a for a, _ in todo]]
        magnetic = [e for k, e in enumerate(todo) if e[0] in [a for a, _ in todo[:k]] and self.implicit and e[0] != '0']
        todo = [e for e in todo if e not in magnetic] + self.lets
        known, steps = set(si) | set(self.state) | set(self.implicit), []
        while todo:
            for a, b in todo:
                new = (_names(a) | _names(b)) - known
                if new == {a}:
                    steps.append((a, _names(b), f'{a} = {b}'))
                elif len(new) == 1:                         # linear in the one unknown quantity
                    x, = new
                    steps.append((x, (_names(a) | _names(b)) - new, f'{x} = 0.0; _r = ({a}) - ({b}); {x} = 1.0; '
                                                                     f'{x} = _r/(_r - (({a}) - ({b})))'))
                else:
                    continue
                known |= new
                todo.remove((a, b))
                break
            else:
                raise ValueError(f'equations that cannot be put in order: {todo}')
        self.all = self._function(steps, None)
        if self.state is not STATE:                         # the other motors: see ../check_motors.py
            return
        self.voltage = self._function(steps, ('uu', 'uv', 'uw'))
        self.shaft = self._function(steps, ('tau_l',))
        if self.implicit:
            steps += [(f'_{a}', _names(b), f'_{a} = {b}') for a, b in magnetic]
            self.magnetic = self._function(steps, ('_id', '_iq'))
            self.dq = self._function(steps, ('id', 'iq'))

    def _function(self, steps, wanted):
        """function of the state with the steps that `wanted` needs; it returns them, or all with wanted = None"""
        code, need = [], set(wanted or [name for name, _, _ in steps])
        for name, names, line in reversed(steps):
            if name in need:
                code.insert(0, '    ' + line)
                need |= names
        out = 'locals()' if wanted is None else f'({", ".join(wanted)},)'
        exec(f'def f({", ".join(self.state + self.implicit)}):\n' + '\n'.join(code) + f'\n    return {out}', self.space)
        return self.space['f']

    def _flux(self, *state):
        """flux linkages d and q of the magnetic characteristic, with Newton from the last solution"""
        if not self.implicit:
            return ()
        x, i = self.last, np.array(self.dq(*state, 0.0, 0.0))
        f = lambda a, b: np.array(self.magnetic(*state, a, b))
        for _ in range(50):
            r, e = f(*x) - i, 1e-7
            if np.max(np.abs(r)) < 1e-12*(1 + np.max(np.abs(i))):
                self.last = x
                return tuple(x)
            J = np.array([f(x[0] + e, x[1]) - f(x[0] - e, x[1]), f(x[0], x[1] + e) - f(x[0], x[1] - e)]).T/(2*e)
            x = x - np.linalg.solve(J, r)
        raise ArithmeticError('no solution of the magnetic characteristic')

    last = np.zeros(2)

    def evaluate(self, i, di, omega, domega, theta, psi_m=0.0):
        """all the quantities of the component (SI) from the state and its derivative"""
        s = (*i, *di, omega, domega, theta, psi_m)
        return self.all(*s, *self._flux(*s))

    def forward(self, i, omega, theta, u, tau_load=0.0, neutral=False, psi_m=0.0, fixed_speed=False):
        """derivative of the state (iu, iv, iw, omega, theta) with the voltages u on the phases and the other ends in
        a star; the star point is isolated, or on the zero of the voltages with neutral=True; load torque tau_load"""
        s = (omega, 0.0, theta, psi_m)
        flux = self._flux(*i, 0.0, 0.0, 0.0, *s)
        u0 = np.array(self.voltage(*i, 0.0, 0.0, 0.0, *s, *flux))
        L = np.array([self.voltage(*i, *e, *s, *flux) for e in EYE]).T - u0[:, None]
        a = np.linalg.solve(L, np.array([u - u0, ONE]).T)
        di = a[:, 0] if neutral else a[:, 0] - a[:, 1]*a[:, 0].sum()/a[:, 1].sum()      # sum of the currents zero
        if fixed_speed:
            return np.array([*di, 0.0, omega])
        # shaft torque that keeps the speed constant: the difference accelerates the inertia
        hold, = self.shaft(*i, 0.0, 0.0, 0.0, *s, *flux)
        return np.array([*di, self.p['number_poles']/2*(-tau_load - hold)/self.p['J'], omega])


def park(theta):
    a = theta + SHIFT
    return np.array([2/3*np.cos(a), -2/3*np.sin(a), np.full(3, 1/3)])


def inverse_park(theta):
    a = theta + SHIFT
    return np.array([np.cos(a), -np.sin(a), np.ones(3)]).T


def rk4(f, x, t, h):
    k1 = f(t, x)
    k2 = f(t + h/2, x + h/2*k1)
    k3 = f(t + h/2, x + h/2*k2)
    k4 = f(t + h, x + h*k3)
    return x + h/6*(k1 + 2*k2 + 2*k3 + k4)


def harmonic(y, n):
    """peak phasor of the harmonic n of y, sampled uniformly over one period"""
    k = np.arange(len(y))
    return 2/len(y)*np.sum(y*np.exp(-2j*math.pi*n*k/len(y)))


def matlab(text, name):
    """numbers of the matrix `name` in the text of a MATLAB file"""
    body = re.sub(r'%[^\n]*|\.\.\.', ' ', re.search(rf'\b{name} = \[(.*?)\];', text, re.S).group(1))
    return np.array(re.findall(r'[-+\d.e]+', body), float)


def targets(c, label, states, others=()):
    """Without targets on the states Simscape can start the machine with any currents that satisfy the equations; with
    priority low the machine starts well, but states of other components that have no target can start anywhere"""
    check(label, sorted((n, *p) for n, p in c.priority.items()), sorted([(n, 'high', 0.0) for n in states] + list(others)), None)


def structure(c, left, right, states=STATES):
    check('ports on the left', c.ports('left'), left, None)
    check('ports on the right', c.ports('right'), right, None)
    variables, outputs = c.members['variables'], c.members['outputs']
    check('number of equations = variables + outputs', len(c.equations), len(variables) + len(outputs), None)
    differentiated = {n for a, b in c.equations for n in _names(a) | _names(b) if n.startswith('d_') and n[2:] in variables}
    with_der = [1 for a, b in c.equations if any(n in differentiated for n in _names(a) | _names(b))]
    check('equations with der() = differentiated variables', len(with_der), len(differentiated), None)
    targets(c, 'initial targets: the states, zero with high priority', states)


# --------------------------------------------------------------------------------------------- independent reference
class Reference:
    """Ld, Lq, L0 and the magnet flux linkage of one phase, as harmonics of the angle"""

    def __init__(self, p):
        self.p, self.pp = p, p['number_poles']/2
        self.L = np.diag([p['Lmu'] + 1.5*(p['La'] - p['Lb']), p['Lmu'] + 1.5*(p['La'] + p['Lb']), p['Lmu']])
        self.h = {1: 1.0, 3: p['h3']/100, 5: p['h5']/100, 7: p['h7']/100, 11: p['h11']/100}

    def magnet(self, theta, psi_m):
        one_phase = lambda x: psi_m*sum(h*math.cos(n*x) for n, h in self.h.items())
        return np.array([one_phase(theta + s) for s in SHIFT])

    def flux(self, i, theta, psi_m):
        return inverse_park(theta) @ self.L @ park(theta) @ i + self.magnet(theta, psi_m)

    def coenergy(self, i, theta, psi_m):
        return 0.5*i @ inverse_park(theta) @ self.L @ park(theta) @ i + i @ self.magnet(theta, psi_m)


def random_points(c, ref, n, seed, i_max, psi_m):
    """largest differences between the component and the reference at n random points"""
    rng = np.random.default_rng(seed)
    got, exp = {}, {}

    def put(name, a, b):
        got.setdefault(name, []).append(np.atleast_1d(a))
        exp.setdefault(name, []).append(np.atleast_1d(b))
    for _ in range(n):
        i, di = rng.uniform(-i_max, i_max, 3), rng.uniform(-1e3, 1e3, 3)*i_max
        omega, domega, theta = rng.uniform(-900, 900), rng.uniform(-500, 500), rng.uniform(-7, 7)
        v = c.evaluate(i, di, omega, domega, theta, psi_m)
        e = 1e-6                                            # numerical derivative along the motion
        psi = lambda t: ref.flux(i + di*t, theta + omega*t, psi_m)
        u = c.p['Rs']*i + (8*(psi(e) - psi(-e)) - (psi(2*e) - psi(-2*e)))/(12*e)
        d = 1e-5
        torque = ref.pp*(ref.coenergy(i, theta + d, psi_m) - ref.coenergy(i, theta - d, psi_m))/(2*d)
        w = omega/ref.pp
        friction = c.p['b']*w + c.p['b_square']*w*abs(w)
        load = c.p['J']*domega/ref.pp + friction - torque   # torque that enters from the shaft
        P, flux = park(theta), ref.flux(i, theta, psi_m)
        put('phase voltages [V]', [v['uu'], v['uv'], v['uw']], u)
        put('torque [Nm]', v['tau_out'], torque)
        put('currents and voltages dq [A, V]', [v['id_out'], v['iq_out'], v['ud_out'], v['uq_out']],
            [*(P @ i)[:2], *(P @ u)[:2]])
        put('stator flux linkages d, q, alpha, beta [Vs]',
            [v[f'psi_s_{k}'] for k in ('d', 'q', 'alpha', 'beta')], [*(P @ flux)[:2], *(park(0.0) @ flux)[:2]])
        put('speed [rad/s] and angle [rad]', [v['omega_out'], v['omega_m_out'], v['theta_out']],
            [omega, w, math.remainder(theta, 2*math.pi)])
        put('power in and power at the shaft [W]', [v['pin_out'], v['pout_out']], [u @ i, -load*w])
        yield v, i, omega, theta, put
    for name in got:
        a, b = np.concatenate(got[name]), np.concatenate(exp[name])
        check(f'{n} random points: {name}', a, b, 2e-7*max(1.0, np.max(np.abs(b))))


# ------------------------------------------------------------------------------------------------------------ runs
def period(c, x, supply, omega, psi_m, neutral, steps, record=False):
    """one period at constant speed from the state x: final state, and all the quantities at each step"""
    h, rows = 2*math.pi/omega/steps, []
    f = lambda t, y: c.forward(y[:3], omega, y[4], supply(y[4]), 0.0, neutral, psi_m, True)
    for k in range(steps):
        if record:
            rows.append(c.evaluate(x[:3], f(0, x)[:3], omega, 0.0, x[4], psi_m))
        x = rk4(f, x, k*h, h)
    return x, rows


def steady_state(c, supply, omega, psi_m, neutral, steps=480):
    """periodic solution at constant speed (the model is linear in the currents), and one period of it"""
    start = lambda i: np.array([*i, omega, 0.0])
    basis = np.eye(3) if neutral else np.array([[1.0, -1.0, 0.0], [0.0, 1.0, -1.0]])
    zero = period(c, start(np.zeros(3)), supply, omega, psi_m, neutral, steps)[0][:3]
    M = np.array([period(c, start(b), supply, omega, psi_m, neutral, steps)[0][:3] - zero for b in basis]).T
    i = basis.T @ np.linalg.lstsq(basis.T - M, zero, rcond=None)[0]
    return period(c, start(i), supply, omega, psi_m, neutral, steps, True)[1]


# reference case of the MATLAB test: PMSM with the four harmonics, constant speed, sinusoidal voltages, star
CASE = dict(number_poles=8, Lmu=2e-4, La=1e-3, Lb=2e-4, Rs=0.05, h3=6.0, h5=4.0, h7=2.0, h11=1.0)
CASE_PSI, CASE_OMEGA, CASE_UD, CASE_UQ = 0.1, 2*math.pi*100, -30.0, 70.0


def sinusoidal(ud, uq):
    return lambda theta: inverse_park(theta) @ np.array([ud, uq, 0.0])


def simscape_case(c, psi_m=CASE_PSI, periods=12, steps=480):
    """mean value, harmonics 6 and 12 of id, iq and torque in the last period of the run of the MATLAB test"""
    x, supply = np.array([0, 0, 0, CASE_OMEGA, 0.0]), sinusoidal(CASE_UD, CASE_UQ)
    for k in range(periods):
        x, rows = period(c, x, supply, CASE_OMEGA, psi_m, False, steps, k == periods - 1)
    y = [np.array([r[name] for r in rows]) for name in ('id_out', 'iq_out', 'tau_out')]
    return np.array([[np.mean(v), abs(harmonic(v, 6)), abs(harmonic(v, 12))] for v in y])


def main():
    path = os.path.join(HERE, 'pmsm_uvw_with_harmonics_3.ssc')
    print('A. structure')
    structure(Component(path), PORTS_LEFT, PORTS_RIGHT)

    print('B. equations at random points, against flux linkages and co-energy')
    for h in (dict(), dict(h3=6.0, h5=4.0, h7=2.0, h11=1.0)):
        c = Component(path, **{**CASE, 'h3': 0.0, 'h5': 0.0, 'h7': 0.0, 'h11': 0.0, **h})
        ref = Reference(c.p)
        print('  ', 'harmonics 3, 5, 7, 11 of 6, 4, 2, 1 %' if h else 'no harmonics')
        for v, i, omega, theta, put in random_points(c, ref, 300, 1, 300.0, CASE_PSI):
            m, e = ref.magnet(theta, CASE_PSI), 1e-6
            emf = omega*(ref.magnet(theta + e, CASE_PSI) - ref.magnet(theta - e, CASE_PSI))/(2*e)
            put('magnet flux linkages u, v, w, d, q [Vs]', [v[f'psi_r_{k}_out'] for k in 'uvwdq'],
                [*m, *(park(theta) @ m)[:2]])
            put('back-emf d and q [V]', [v['ed_out'], v['eq_out']], (park(theta) @ emf)[:2])

    print('C. runs in time')
    # no saliency: each harmonic of the back-emf drives its current through Rs and the inductance
    c = Component(path, **{**CASE, 'Lb': 0.0})
    rows = steady_state(c, sinusoidal(CASE_UD, CASE_UQ), CASE_OMEGA, CASE_PSI, False)
    iu = np.array([r['iu'] for r in rows])
    Z = lambda n: abs(complex(c.p['Rs'], n*CASE_OMEGA*(c.p['Lmu'] + 1.5*c.p['La'])))
    check('star without neutral: 3rd harmonic current [A]', abs(harmonic(iu, 3)), 0.0, 1e-9)
    for n in (5, 7, 11):
        expected = n*c.p[f'h{n}']/100*CASE_OMEGA*CASE_PSI/Z(n)
        check(f'star without neutral: harmonic {n} of the current [A]', abs(harmonic(iu, n)), expected, 1e-5*expected)
    rows = steady_state(c, sinusoidal(CASE_UD, CASE_UQ), CASE_OMEGA, CASE_PSI, True)
    i3 = 3*c.p['h3']/100*CASE_OMEGA*CASE_PSI/abs(complex(c.p['Rs'], 3*CASE_OMEGA*c.p['Lmu']))
    check('star with neutral: 3rd harmonic current [A]', abs(harmonic(np.array([r['iu'] for r in rows]), 3)), i3, 1e-5*i3)
    mean = lambda name: np.mean([r[name] for r in rows])
    losses = c.p['Rs']*np.mean([r['iu']**2 + r['iv']**2 + r['iw']**2 for r in rows])
    check('mean power in - copper losses = mean torque x speed [W]', mean('pin_out') - losses,
          mean('tau_out')*CASE_OMEGA/4, 1e-6*abs(mean('pin_out')))

    # free shaft: energy balance of a run with saliency, harmonics and friction, started in the negative direction
    c = Component(path, **{**CASE, 'J': 2e-3, 'b': 1e-3, 'b_square': 2e-5})
    ref, h, load = Reference(c.p), 1e-5, 2.0
    x, energy = np.array([0, 0, 0, -400.0, 0.3]), np.zeros(4)
    stored = lambda y: 0.5*y[:3] @ inverse_park(y[4]) @ ref.L @ park(y[4]) @ y[:3] + 0.5*c.p['J']*(y[3]/ref.pp)**2
    supply = lambda t: np.cos(200*math.pi*t + 0.5 + SHIFT)*25.0
    start = stored(x)

    def f(t, y):
        d = c.forward(y[:3], y[3], y[4], supply(t), load, False, CASE_PSI)
        w = y[3]/ref.pp
        v = c.evaluate(y[:3], d[:3], y[3], d[3], y[4], CASE_PSI)
        friction = (c.p['b'] + c.p['b_square']*abs(w))*w**2
        return np.array([*d, v['pin_out'], c.p['Rs']*y[:3] @ y[:3], friction, v['pout_out']])
    y = np.append(x, energy)
    for k in range(4000):
        y = rk4(f, y, k*h, h)
    e_in, e_cu, e_fr, e_out = y[5:]
    check('free shaft, 40 ms: energy in = copper + friction + shaft + stored [J]', e_in,
          e_cu + e_fr + e_out + stored(y) - start, 1e-5*(abs(e_in) + abs(e_out)))
    for w0 in (300.0, -300.0):                              # no supply, no magnets, no load: the friction stops the rotor
        c = Component(path, **{**CASE, 'J': 2e-3, 'b': 0.0, 'b_square': 2e-5})
        x = np.array([0, 0, 0, w0, 0.0])
        g = lambda t, y: c.forward(y[:3], y[3], y[4], np.zeros(3))
        for k in range(1000):
            x = rk4(g, x, k*1e-3, 1e-3)
        check(f'quadratic friction alone, 1 s from {w0:.0f} rad/s [rad/s]', x[3], w0/(1 + 2e-5/2e-3*abs(w0)/4), 1e-6)

    print('D. reference values of the Simscape test: PMSM with harmonics from zero currents, last of 12 periods')
    table = simscape_case(Component(path, **CASE))
    print('                    mean   harmonic 6   harmonic 12')
    for name, row in zip(('id [A]', 'iq [A]', 'torque [Nm]'), table):
        print(f'   {name:12s} {row[0]:9.4f} {row[1]:12.4f} {row[2]:13.4f}')
    text = open(os.path.join(os.path.dirname(HERE), '+syn_rm_uvw', 'test_syn_rm_uvw.m'), encoding='utf8').read()
    check('values written in test_syn_rm_uvw.m', matlab(text, 'HARMONICS').reshape(3, 3), table, 1e-4)
    return summary()


if __name__ == '__main__':
    sys.exit(main())
