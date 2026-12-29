#!/usr/bin/env python3
"""Checks of syn_rm_uvw, the synchronous reluctance motor written in the phases u, v, w.

Pure Python (numpy only, no Simscape). The equations are not retyped: syn_rm_uvw.ssc is read, with the reader of
../+pmsm_uvw_with_harmonics_3/check_pmsm_uvw_with_harmonics_3.py, and its equations are evaluated as they are written.

The reference is an independent model: the saturation characteristic in the form of the literature,
    i_d = (a_d0 + a_dd |psi_d|^S + a_dq/2 |psi_d| psi_q^2) psi_d
    i_q = (a_q0 + a_qq |psi_q|^T + a_dq/3 |psi_d|^3) psi_q,
the voltages as numerical derivative of the flux linkages along the motion, the torque as derivative of the co-energy.
Motor of the default parameters: 6.7 kW, 370 V, 15.5 A, 105.8 Hz, 4 poles, 20.1 Nm (Qu, Tuovinen, Hinkkanen, ICEM 2012,
doi 10.1109/ICElMach.2012.6349997), coefficients published with the simulator motulator (Aalto University).

  A. structure: the ports are those of the PMSM without the input psi_m, equations = variables + outputs, equations
     with der() = differentiated variables (the Simscape rule), initial targets of the states;
  B. 300 random points, currents up to twice the rated value: voltages, torque, flux linkages, incremental inductances,
     powers, with and without saturation; without saturation the motor is the PMSM without magnets, with -Lb;
  C. rated point: default parameters against the published coefficients and the name plate;
  D. runs in time: constant speed against the equations in dq; free shaft, energy balance;
  E. reference values of test_syn_rm_uvw.m (same circuit in Simscape).

Run:  python3 check_syn_rm_uvw.py      (exit code 0 if all pass)
"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PMSM = os.path.join(os.path.dirname(HERE), '+pmsm_uvw_with_harmonics_3')
sys.path.insert(0, PMSM)
import check_pmsm_uvw_with_harmonics_3 as pm   # noqa: E402

PUBLISHED = dict(a_d0=17.4, a_dd=373.0, S=5, a_q0=52.1, a_qq=658.0, T=1, a_dq=1120.0)
R_S, F_N, I_N, U_N, T_N = 0.54, 105.8, 15.5, 370.0, 20.1            # ohm, Hz, A rms, V rms line to line, Nm: name plate
OMEGA_N = 2*math.pi*F_N


class Reference:
    """flux linkages, energy and co-energy from the coefficients of the characteristic"""
    pp = 2

    def __init__(self, a, L0):
        self.a, self.L0 = a, L0

    def current(self, psi):
        a, (d, q) = self.a, psi
        return np.array([(a['a_d0'] + a['a_dd']*abs(d)**a['S'] + a['a_dq']/2*abs(d)*q**2)*d,
                         (a['a_q0'] + a['a_qq']*abs(q)**a['T'] + a['a_dq']/3*abs(d)**3)*q])

    def flux_dq(self, i):
        """inversion with Newton, from the flux linkages without saturation: they are above the solution"""
        i, e = np.asarray(i, float), 1e-6
        psi = i/[self.a['a_d0'], self.a['a_q0']]
        for _ in range(60):
            r = self.current(psi) - i
            if np.max(np.abs(r)) < 1e-12*(1 + np.max(np.abs(i))):
                return psi
            J = np.array([self.current(psi + d) - self.current(psi - d) for d in np.eye(2)*e]).T/(2*e)
            psi = psi - np.linalg.solve(J, r)
        raise ArithmeticError(f'no flux linkages for the currents {i}')

    def energy(self, psi):
        """field energy of the d and q flux linkages: integral of 3/2 i dpsi, in closed form"""
        a, (d, q) = self.a, np.abs(psi)
        return 1.5*(a['a_d0']*d**2/2 + a['a_dd']*d**(a['S'] + 2)/(a['S'] + 2) + a['a_q0']*q**2/2
                    + a['a_qq']*q**(a['T'] + 2)/(a['T'] + 2) + a['a_dq']*d**3*q**2/6)

    def flux(self, i, theta, psi_m=0.0):
        d, q, zero = pm.park(theta) @ i
        return pm.inverse_park(theta) @ np.array([*self.flux_dq([d, q]), self.L0*zero])

    def coenergy(self, i, theta, psi_m=0.0):
        d, q, zero = pm.park(theta) @ i
        psi = self.flux_dq([d, q])
        return 1.5*(psi @ [d, q]) - self.energy(psi) + 1.5*self.L0*zero**2

    def stored(self, i, theta):
        d, q, zero = pm.park(theta) @ i
        return self.energy(self.flux_dq([d, q])) + 1.5*self.L0*zero**2


def coefficients(p):
    """coefficients of the literature from the parameters of the block"""
    ld, lq = p['Lmu'] + 1.5*(p['La'] + p['Lb']), p['Lmu'] + 1.5*(p['La'] - p['Lb'])
    on = p['en_sat']
    return dict(a_d0=1/ld, a_dd=on/ld/p['psi_d_sat']**p['n_d'], S=p['n_d'], a_q0=1/lq,
                a_qq=on/lq/p['psi_q_sat']**p['n_q'], T=p['n_q'], a_dq=on*p['a_dq'])


def rated_point(ref):
    """rated current at the angle of maximum torque: currents, flux linkages, torque, line voltage, power factor"""
    amplitude = math.sqrt(2)*I_N

    def torque(angle):
        i = amplitude*np.array([math.cos(angle), math.sin(angle)])
        psi = ref.flux_dq(i)
        return 1.5*ref.pp*(psi[0]*i[1] - psi[1]*i[0])
    g = np.radians(np.arange(50.0, 70.0, 0.5))
    t = [torque(x) for x in g]
    k = int(np.argmax(t))
    best = np.roots(np.polyder(np.polyfit(g[k - 1:k + 2], t[k - 1:k + 2], 2)))[0]
    i = amplitude*np.array([math.cos(best), math.sin(best)])
    psi = ref.flux_dq(i)
    u = R_S*i + OMEGA_N*np.array([-psi[1], psi[0]])
    return dict(angle=math.degrees(best), i=i, u=u, T=torque(best), U=math.sqrt(1.5)*np.hypot(*u),
                PF=u @ i/np.hypot(*u)/amplitude)


# case of the MATLAB test: default motor on a stiff three-phase line, star without neutral, free shaft. It turns at the
# synchronous speed in the steady state with 8 Nm, but the damper on the shaft takes 14 Nm: the rotor swings.
LINE_U, LOAD_0, DAMPER = 300.0, 8.0, 0.0421                          # V peak per phase, Nm, Nm s/rad
INSTANTS = (0.005, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06)


def on_the_line(ref, load):
    """steady state on the line: currents d and q, and angle of the voltage from the d axis"""
    def f(x):
        i = ref.current(x[:2])
        u = LINE_U*np.array([math.cos(x[2]), math.sin(x[2])])
        return np.array([*(u - R_S*i + OMEGA_N*np.array([x[1], -x[0]])), 1.5*ref.pp*(x[0]*i[1] - x[1]*i[0]) - load])
    x = np.array([LINE_U/OMEGA_N, 0.05, math.radians(100.0)])
    for _ in range(50):
        J = np.array([f(x + d) - f(x - d) for d in np.eye(3)*1e-6]).T/2e-6
        x = x - np.linalg.solve(J, f(x))
    assert np.max(np.abs(f(x))) < 1e-9
    return ref.current(x[:2]), x[2]


def line(phase):
    return lambda t: LINE_U*np.cos(OMEGA_N*t + phase + pm.SHIFT)


def simscape_case(c, i_dq, phase, instants, h=2e-5):
    """id, iq, torque and speed (rad/s, electrical) at the instants"""
    u = line(phase)
    f = lambda t, y: c.forward(y[:3], y[3], y[4], u(t), DAMPER*y[3]/2)
    x, out = np.array([*(pm.inverse_park(0.0)[:, :2] @ i_dq), OMEGA_N, 0.0]), []
    steps = [round(t/h) for t in instants]
    for k in range(steps[-1] + 1):
        if k in steps:
            v = c.evaluate(x[:3], np.zeros(3), x[3], 0.0, x[4])
            out.append([v['id_out'], v['iq_out'], v['tau_out'], x[3]])
        x = pm.rk4(f, x, k*h, h)
    return np.array(out)


def main():
    path, twin = os.path.join(HERE, 'syn_rm_uvw.ssc'), os.path.join(PMSM, 'pmsm_uvw_with_harmonics_3.ssc')
    check = pm.check

    print('A. structure')
    pm.structure(pm.Component(path), pm.PORTS_LEFT[:-1], [n.replace('psi_r', 'psi_s') for n in pm.PORTS_RIGHT])

    print('B. equations at random points, against flux linkages and co-energy')
    extra = dict(b=1e-3, b_square=2e-5)
    for on in (1, 0):
        c = pm.Component(path, en_sat=on, **extra)
        ref = Reference(coefficients(c.p), c.p['Lmu'])
        print('  ', 'with saturation' if on else 'without saturation')
        for v, i, omega, theta, put in pm.random_points(c, ref, 300, 2, 2*math.sqrt(2)*I_N, 0.0):
            P = pm.park(theta)
            dq, flux, e = (P @ i)[:2], ref.flux(i, theta), 1e-3
            put('outputs of the flux linkages [Vs]', [v[f'psi_s_{k}_out'] for k in
                ('u', 'v', 'w', 'd', 'q', 'alpha', 'beta')], [*flux, *(P @ flux)[:2], *(pm.park(0.0) @ flux)[:2]])
            put('voltages of the rotation ed, eq [V]', [v['ed_out'], v['eq_out']],
                omega*np.array([-(P @ flux)[1], (P @ flux)[0]]))
            J = np.array([8*(ref.flux_dq(dq + s) - ref.flux_dq(dq - s)) - ref.flux_dq(dq + 2*s) + ref.flux_dq(dq - 2*s)
                          for s in np.eye(2)*e]).T/(12*e)
            put('incremental inductances [mH]', [1e3*v['Ld_inc'], 1e3*v['Ldq_inc'], 1e3*v['Lq_inc']],
                [1e3*J[0, 0], 1e3*J[0, 1], 1e3*J[1, 1]])
    c = pm.Component(path, en_sat=0, **extra)
    same = {n: c.p[n] for n in ('number_poles', 'Lmu', 'La', 'Rs', 'J', 'b', 'b_square')}
    magnetless = pm.Component(twin, Lb=-c.p['Lb'], **same)
    rng, a, b = np.random.default_rng(3), [], []
    for _ in range(300):
        s = (rng.uniform(-40, 40, 3), rng.uniform(-4e4, 4e4, 3), rng.uniform(-900, 900), rng.uniform(-500, 500),
             rng.uniform(-7, 7))
        x, y = c.evaluate(*s), magnetless.evaluate(*s)
        names = [n for n in c.members['outputs'] if 'psi' not in n and n not in ('ed_out', 'eq_out')]
        a.append([x[n] for n in names])
        b.append([y[n] for n in names])
    check('without saturation = PMSM without magnets and with -Lb, 13 outputs', a, b, 1e-9*np.max(np.abs(b)))

    print('C. rated point: rated current at the angle of maximum torque, 105.8 Hz')
    c = pm.Component(path)
    ref, published = Reference(coefficients(c.p), c.p['Lmu']), Reference(PUBLISHED, c.p['Lmu'])
    r, q = rated_point(ref), rated_point(published)
    for name, unit, tol in (('T', 'Nm', 0.01), ('U', 'V', 0.2), ('PF', '-', 1e-3), ('angle', 'deg', 0.05)):
        check(f'default parameters against the published coefficients: {name} [{unit}]', r[name], q[name], tol)
    check('torque against the name plate, 20.1 Nm', r['T'], T_N, 0.02*T_N)
    check('line voltage against the name plate, 370 V', r['U'], U_N, 0.03*U_N)
    v = c.evaluate(pm.inverse_park(0.7)[:, :2] @ r['i'], np.zeros(3), OMEGA_N, 0.0, 0.7)
    check('the block at the rated point: torque [Nm]', v['tau_out'], r['T'], 1e-6)
    v = c.evaluate(np.zeros(3), np.zeros(3), OMEGA_N, 0.0, 0.7)
    check('no current: voltage at the terminals of the turning motor [V]', [v['uu'], v['uv'], v['uw']], np.zeros(3), 1e-12)

    print('D. runs in time')
    h, u_dq = 2e-5, 0.4*r['u']
    supply = pm.sinusoidal(*u_dq)
    f = lambda t, y: c.forward(y[:3], OMEGA_N, y[4], supply(y[4]), fixed_speed=True)
    g = lambda t, y: u_dq - R_S*ref.current(y) + OMEGA_N*np.array([y[1], -y[0]])         # the motor in dq, flux linkages
    x, y, a, b = np.array([0, 0, 0, OMEGA_N, 0.0]), np.zeros(2), [], []
    for k in range(5000):
        x, y = pm.rk4(f, x, k*h, h), pm.rk4(g, y, k*h, h)
        if k % 100 == 99:
            a.append((pm.park(x[4]) @ x[:3])[:2])
            b.append(ref.current(y))
    check('constant speed, 100 ms from zero currents: id and iq against dq [A]', a, b, 1e-3)
    c = pm.Component(path, b=1e-3, b_square=2e-5)
    i_dq, phase = on_the_line(ref, LOAD_0)
    u, kinetic = line(phase), lambda w: 0.5*c.p['J']*(w/2)**2

    def balance(t, y):
        d = c.forward(y[:3], y[3], y[4], u(t), DAMPER*y[3]/2)
        v = c.evaluate(y[:3], d[:3], y[3], d[3], y[4])
        w = y[3]/2
        return np.array([*d, v['pin_out'], R_S*y[:3] @ y[:3], (c.p['b'] + c.p['b_square']*abs(w))*w**2, v['pout_out']])
    i0 = pm.inverse_park(0.0)[:, :2] @ i_dq
    y = np.array([*i0, OMEGA_N, 0.0, 0, 0, 0, 0])
    for k in range(2500):
        y = pm.rk4(balance, y, k*h, h)
    e_in, e_cu, e_fr, e_out = y[5:]
    stored = ref.stored(y[:3], y[4]) - ref.stored(i0, 0.0) + kinetic(y[3]) - kinetic(OMEGA_N)
    check('free shaft, 50 ms: energy in = copper + friction + shaft + stored [J]', e_in, e_cu + e_fr + e_out + stored,
          1e-6*(abs(e_in) + abs(e_out)))

    print('E. reference values of the Simscape test: default motor on the line, swing after a step of the load')
    c = pm.Component(path)
    table = simscape_case(c, i_dq, phase, INSTANTS)
    check('step of the integration: 20 us against 10 us', table[:3], simscape_case(c, i_dq, phase, INSTANTS[:3], 1e-5), 1e-5)
    print(f'   start: id {i_dq[0]:.6f} A, iq {i_dq[1]:.6f} A, angle of the voltage {math.degrees(phase):.6f} deg')
    print('      t [ms]      id [A]      iq [A]  torque [Nm]   speed [rad/s]')
    for t, row in zip(INSTANTS, table):
        print(f'   {1e3*t:9.0f} {row[0]:11.4f} {row[1]:11.4f} {row[2]:12.4f} {row[3]:15.4f}')
    text = open(os.path.join(HERE, 'test_syn_rm_uvw.m'), encoding='utf8').read()
    written = pm.matlab(text, 'START'), pm.matlab(text, 'SWING').reshape(-1, 5)
    check('values written in test_syn_rm_uvw.m: start', written[0], [*i_dq, math.degrees(phase)], 1e-6)
    check('values written in test_syn_rm_uvw.m: swing', written[1], np.column_stack([1e3*np.array(INSTANTS), table]), 1e-4)
    return pm.summary()


if __name__ == '__main__':
    sys.exit(main())
