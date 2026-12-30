#!/usr/bin/env python3
"""Checks of propeller, the fan (or propeller) on the shaft of a motor.

Pure Python (numpy only, no Simscape). The equations are not retyped: propeller.ssc is read and its equations are
evaluated as they are written.

  A. structure: ports, equations = variables + outputs, one derivative, initial target; the built library against the
     file, when it is there;
  B. torques and power against the laws of the fans: rated point, square and cube of the speed, both directions, density
     of the air, friction with its breakaway torque, wind; the numbers given in the header of the component;
  C. against measurements: torque of a 63x22 inch propeller in still air, power coefficient of a propeller in the wind
     tunnel, for the law of the wind;
  D. runs in time: start with a constant torque and coast-down against the closed forms, breakaway, wind, energy;
  E. reference values of test_propeller.m: direct start of a motor of 22 kW, 4 poles, with the default fan. The motor is
     written here with its space vectors.

Run:  python3 check_propeller.py      (exit code 0 if all pass, a few seconds)
"""
import cmath
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RPM = math.pi/30
UNITS = {'kW': 1e3, 'rpm': RPM}                                         # the other units of the file are SI
PARAMETERS = ['P_nom', 'n_nom', 'J', 'tau_brk', 'tau_c', 'b', 'w_brk', 'rho', 'rho_nom', 'n_wind']
OUTPUTS = ['omega_m_out', 'tau_load_out', 'tau_air_out', 'tau_fric_out', 'pload_out']

n_checks = 0
n_failed = 0


def check(label, got, expected, tol=None):
    """compare numbers, arrays (largest difference) or, without tol, anything else (equality); tol is absolute"""
    global n_checks, n_failed
    n_checks += 1
    if tol is None:
        ok, text = got == expected, f'got {got}, expected {expected}'
        if ok and isinstance(got, list):
            text = f'{len(got)} in the expected order'
    else:
        err = float(np.max(np.abs(np.asarray(got, float) - np.asarray(expected, float))))
        ok = err <= tol
        text = f'got {float(got):.6g}, expected {float(expected):.6g}' if np.ndim(got) == 0 else \
            f'largest difference {err:.2g} on values up to {np.max(np.abs(expected)):.3g}'
    n_failed += not ok
    print(f'   {label:76s} {text:52s} {"OK" if ok else "FAIL"}')


# ------------------------------------------------------------------------------------------------ reader of the .ssc
def python(e):
    """Simscape expression -> Python; x.der -> d_x, node.w -> node_w"""
    e = re.sub(r'\b([A-Za-z]\w*)\.der\b', r'd_\1', e.replace('^', '**'))
    return ' '.join(re.sub(r'\b([A-Za-z]\w*)\.(w|t)\b', r'\1_\2', e).split())


class Component:
    """declarations and equations of propeller.ssc, and their evaluation"""

    def __init__(self, **parameters):
        raw = open(os.path.join(HERE, 'propeller.ssc'), encoding='utf8').read().replace('\r', '')
        self.sides = re.findall(r'^\s*(\w+)\s*=[^%\n]*%[^\n]*:(left|right)\s*$', raw, re.M)
        text = re.sub(r'\.\.\.[^\n]*\n', ' ', re.sub(r'%[^\n]*', '', raw))
        text = re.sub(r'^ *assert\(.*\n', '', text, flags=re.M)
        self.section = {kind: [s.strip() for s in body.split(';') if s.strip()] for kind, body in re.findall(
            r'^    (\w+) *(?:\([^)]*\))? *\n(.*?)^    end', text, re.M | re.S)}
        self.default = {n: re.search(r"\{\s*([^{},]+?)\s*,\s*'(.*?)'\s*\}", e).groups()
                        for n, e in (s.split(' = ', 1) for s in self.section['parameters'])}
        self.p = {n: float(v)*UNITS.get(u, 1.0) for n, (v, u) in self.default.items()}
        assert not set(parameters) - set(self.p), parameters
        self.p.update(parameters)                                       # SI
        self.equations = [tuple(python(x) for x in s.split('==')) for s in self.section['equations']]
        code = [python(s) for s in self.section['intermediates']]
        for a, b in self.equations:
            if (a, b) == ('omega_m', 'S_w'):                            # the speed is given
                continue
            if 'd_omega_m' in a + b:                                    # linear in the derivative
                a, b = 'd_omega_m', f'(lambda r: r(0.0)/(r(0.0) - r(1.0)))(lambda d_omega_m: ({a}) - ({b}))'
            code.append(f'{a} = {b}')
        space = dict(sqrt=np.sqrt, exp=np.exp, tanh=np.tanh, abs=np.abs, **self.p)
        exec('def f(omega_m, tau_l):\n    ' + '\n    '.join(code) + '\n    return locals()', space)
        self.f = space['f']

    def __call__(self, omega_m, tau_l=0.0):
        """all the quantities (SI) at the speed omega_m, with the torque tau_l from the shaft"""
        return self.f(omega_m, tau_l)

    def names(self, kind):
        return [re.match(r'\w+', s).group() for s in self.section[kind]]


def structure(c):
    check('ports: S on the left, the outputs on the right', c.sides, [('S', 'left')] + [(n, 'right') for n in OUTPUTS])
    check('parameters', c.names('parameters'), PARAMETERS)
    check('equations = variables + outputs', len(c.equations), len(c.names('variables')) + len(OUTPUTS))
    check('equations with a derivative', [a for a, b in c.equations if re.search(r'\bd_', a + ' ' + b)],
          ['J*d_omega_m'])
    check('initial targets', [' '.join(s.split()) for s in c.section['variables'] if 'priority' in s],
          ["omega_m = { value = { 0, 'rad/s' }, priority = priority.high }"])


def library(c):
    """the block that ssc_build has written from the file: ports, parameters with values and units, variables"""
    path = os.path.join(os.path.dirname(HERE), 'propeller_lib.slx')
    if not os.path.exists(path):
        print('   propeller_lib.slx is not there yet: ssc_build propeller, in MATLAB, in the folder above')
        return
    with zipfile.ZipFile(path) as z:
        block = ET.fromstring(z.read('simulink/systems/system_root.xml')).find('.//Block')
    check('library: name of the block', block.get('Name'), 'propeller')
    check('library: ports', [(p.find("P[@Name='PortId']").text, {'lconn': 'left', 'rconn': 'right'}[p.get('Type')])
                             for p in block.iter('Port')], c.sides)
    mask = {m.get('Name'): m.findtext('Value') for m in block.iter('MaskParameter')}
    value = lambda n, v, u: f'{n} = {v} {u}'.replace('N*m/(rad/s)', 'N*m*s/rad')     # as ssc_build writes this unit
    check('library: parameters, values and units', [value(n, mask.get(n), mask.get(n + '_unit')) for n in c.default],
          [value(n, *vu) for n, vu in c.default.items()])
    check('library: variables', [n[:-9] for n in mask if n.endswith('_priority')], c.names('variables'))
    check('library: initial target of omega_m', (mask.get('omega_m'), mask.get('omega_m_priority')), ('0', 'High'))


# ----------------------------------------------------------------------------------------- B. laws of the fans
def friction(w, brk, coulomb, b, w_brk):
    """breakaway, Coulomb and viscous friction as in the documentation of the block Rotational Friction (Simscape)"""
    st = math.sqrt(2)*w_brk
    return math.sqrt(2*math.e)*(brk - coulomb)*np.exp(-(w/st)**2)*w/st + coulomb*np.tanh(w/(w_brk/10)) + b*w


def density(t, h=0.0):
    """density of dry air in the standard atmosphere, t in degC, h in m"""
    return 101325*(1 - 2.25577e-5*h)**5.25588/(287.05*(t + 273.15))


def laws():
    c = Component()
    n = np.array([-1800, -1500, -900, -300, 300, 750, 1200, 1475, 1500, 1800])*RPM
    v, r = c(n), c(1500*RPM)
    check('rated point: torque at the shaft = 22 kW/1500 rpm [Nm]', r['tau_load_out'], 22e3/(1500*RPM), 1e-9)
    check('rated point: power [W]', r['pload_out'], 22e3, 1e-6)
    air = (22e3/(1500*RPM) - 2)*(n/(1500*RPM))**2*np.sign(n)
    check('torque of the air with the square of the speed, both directions [Nm]', v['tau_air_out'], air, 1e-9)
    check('friction at these speeds: tau_c [Nm]', v['tau_fric_out'], 2*np.sign(n), 1e-9)
    check('power = torque x speed, with the cube of the speed [W]', v['pload_out'], np.abs(air*n) + 2*np.abs(n), 1e-6)
    check('speed at the output [rad/s]', v['omega_m_out'], n, 0)
    d = Component(b=0.05, tau_c=3.0, tau_brk=12.0)
    check('rated point with another friction, viscous too: power [W]', d(1500*RPM)['pload_out'], 22e3, 1e-6)
    w = np.linspace(-2, 2, 4001)
    check('friction from -2 to 2 rad/s, against the law of Rotational Friction [Nm]', d(w)['tau_fric_out'],
          friction(w, 12.0, 3.0, 0.05, 0.1), 1e-12)
    peak = c(np.linspace(0, 5, 50001))['tau_load_out']
    check('largest torque up to 5 rad/s = tau_brk [Nm]', peak.max(), 7.0, 5e-3)
    check('  at the speed w_brk [rad/s]', np.argmax(peak)*1e-4, 0.1, 2e-3)
    for t, h, value in ((20, 0, 1.20), (-10, 0, 1.34), (-10, 2000, 1.05)):
        check(f'density in the header at {t} degC and {h} m [kg/m^3]', value, density(t, h), 0.005)
    cold = Component(rho=density(-10))(n)
    check('-10 degC: torque of the air x rho/rho_nom', cold['tau_air_out'], air*density(-10)/1.2, 1e-9)
    check('  at the rated speed the power grows by 12 %', cold['pload_out'][8]/22e3, 1.12, 0.005)
    calm = Component(b=0.01, rho=1.34)(n)['tau_load_out']
    for wind in (-300, -150, 400):
        c = Component(b=0.01, rho=1.34, n_wind=wind*RPM)
        torque = (22e3/(1500*RPM) - 2 - 0.01*1500*RPM)*1.34/1.2*(wind/1500)**2 + 2 + 0.01*abs(wind)*RPM
        check(f'wind of {wind} rpm, cold air: no torque at that speed [Nm]', c(wind*RPM)['tau_load_out'], 0.0, 1e-9)
        check('  the same torque of the wind at every speed [Nm]', calm - c(n)['tau_load_out'],
              np.full(len(n), math.copysign(torque, wind)), 1e-9)
    c, half = Component(), Component()(750*RPM)
    check('header: half of the speed, torque [Nm]', half['tau_load_out'], 36.5, 0.05)
    check('header: half of the speed, power [kW]', half['pload_out']/1e3, 2.9, 0.05)
    check('header: torque of the air at the rated point [Nm]', r['tau_air_out'], 138, 0.5)
    check('header: 1475 rpm, power [kW]', c(1475*RPM)['pload_out']/1e3, 21, 0.5)
    check('header: 5 % and 40 % of the rated torque [Nm]', r['tau_load_out']*np.array([0.05, 0.4]), [7, 56], 0.05)


# ----------------------------------------------------------------------------------------------- C. measurements
# torque of a 63x22 inch propeller for a drone, no wind: propeller_data/load_data_madm50c3eee9kv_fluxerpro63x22.m in the
# model sic_inverter_for_drone of github.com/pwr-control/modelization-and-control; rpm and Nm
N_63X22 = [839, 981, 1115, 1246, 1368, 1484, 1599, 1703, 1807, 1893, 2008, 2102, 2192, 2269, 2291]
T_63X22 = [7.88, 10.96, 14.86, 17.98, 21.83, 24.95, 29.94, 34.16, 39.01, 42.63, 49.56, 54.42, 59.13, 62.02, 63.90]
# power coefficient against the advance ratio (speed of the wind over n*D), APC Sport 10x7 at 3005 rpm, wind tunnel of
# the University of Illinois: m-selig.ae.illinois.edu/props/volume-1/data/apcsp_10x7_2655rd_3005.txt
ADVANCE = [.179, .225, .284, .335, .375, .437, .477, .535, .571, .631, .676, .729, .780, .818]
POWER = [.0594, .0592, .0593, .0573, .0558, .0529, .0499, .0441, .0417, .0346, .0296, .0231, .0165, .0120]


def measurements():
    n, torque = np.array(N_63X22)*RPM, np.array(T_63X22)
    c = Component(P_nom=torque[-1]*n[-1], n_nom=n[-1], tau_c=0.0, tau_brk=0.0)      # rated point = the last measurement
    check('63x22 inch propeller, from 839 to 2291 rpm: torque within 3 % of the largest', c(n)['tau_load_out'], torque,
          0.03*torque[-1])
    check('  exponent of the measured torque', np.polyfit(np.log(n), np.log(torque), 1)[0], 2, 0.1)
    # with the wind V the block has torque ~ n^2 - n_wind^2, n_wind ~ V: a coefficient CP0*(1 - (J/J0)^2)
    advance, power = np.array(ADVANCE), np.array(POWER)
    (cp0, a), *_ = np.linalg.lstsq(np.stack([np.ones(len(power)), -advance**2], axis=1), power, rcond=None)
    j0, w = math.sqrt(cp0/a), 100.0
    got = [Component(n_wind=w*j/j0, tau_c=0.0, tau_brk=0.0)(w)['tau_load_out'] for j in advance]
    still = Component(tau_c=0.0, tau_brk=0.0)(w)['tau_load_out']
    check('propeller in the wind: torque within 6 % of the torque without wind', np.array(got)/still, power/cp0, 0.06)


# ------------------------------------------------------------------------------------------------- D. runs in time
def rk4(f, x, t_end, h, every):
    """Runge-Kutta 4 of dx/dt = f(t, x); rows of [t, x]"""
    rows = []
    for k in range(round(t_end/h) + 1):
        t = k*h
        if k % every == 0:
            rows.append([t, *x])
        k1 = f(t, x)
        k2 = f(t + h/2, x + h/2*k1)
        k3 = f(t + h/2, x + h/2*k2)
        x = x + h/6*(k1 + 2*k2 + 2*k3 + f(t + h, x + h*k3))
    return np.array(rows)


def run(c, torque, w0, t_end, h=5e-4):
    """speed, energy from the shaft and energy given to the air and to the friction, every 10 ms"""
    def f(_, x):
        v = c(x[0], torque)
        return np.array([v['d_omega_m'], torque*x[0], v['pload_out']])
    return rk4(f, np.array([w0, 0.0, 0.0]), t_end, h, round(0.01/h)).T


def runs():
    c = Component()
    k, w_n = (22e3/(1500*RPM) - 2)/(1500*RPM)**2, 1500*RPM
    t, w, e_in, e_out = run(c, 200.0, 0.0, 4.0)
    check('start with 200 Nm: speed against the closed form [rad/s]', w,
          math.sqrt(198/k)*np.tanh(t*math.sqrt(198*k)/2), 0.01)
    check('  energy from the shaft = air + friction + kinetic [J]', e_in, e_out + w**2, 1e-3)
    t, w, *_ = run(c, 0.0, w_n, 27.0, 1e-3)
    a = math.sqrt(2/k)
    check('coast-down from 1500 rpm: speed against the closed form [rad/s]', w,
          a*np.tan(math.atan(w_n/a) - t*math.sqrt(2*k)/2), 0.01)
    check('  header: half of the speed after J*w_nom^2/P_nom [s]', np.interp(-w_n/2, -w, t), 2*w_n**2/22e3, 0.05)
    check('  header: deceleration x inertia at 30 rpm = tau_c [Nm]', -2*np.interp(-30*RPM, -w, np.gradient(w, t)), 2,
          0.1)
    check('90 % of tau_brk on the shaft for 10 s: the fan creeps, below w_brk', bool(
        0 < run(c, 6.3, 0.0, 10.0)[1].max() < 0.1), True)
    w = run(c, 7.7, 0.0, 10.0)[1]
    check('110 % of tau_brk: the fan starts, speed after 10 s [rad/s]', w[-1],
          math.sqrt(5.7/k)*math.tanh(10*math.sqrt(5.7*k)/2), 1.0)
    check('wind of -200 rpm, 4.5 Nm: the fan does not start', bool(
        np.abs(run(Component(n_wind=-200*RPM), 0.0, 0.0, 10.0)[1]).max() < 0.1), True)
    w = run(Component(n_wind=-300*RPM), 0.0, 0.0, 60.0, 1e-3)[1]
    check('wind of -300 rpm, 7.5 Nm: it starts and arrives at -300 rpm', w[-1]/RPM, -300, 0.1)


# --------------------------------------------------------------------------------------- E. motor of 22 kW and fan
# Constants that give the rated point of a catalogue motor (ABB M3BP 180MLB 4: 22 kW, 400 V, 50 Hz, 1475 rpm, 40.9 A,
# 142 Nm, breakdown torque 3.0 times, 0.195 kg m2); the stator resistance is assumed. No skin effect in the rotor, so
# the torque of the motor at standstill is 0.7 times the rated torque and not 2.6 times as in the catalogue.
MOTOR = dict(Rs=0.15, Rr=0.103, Lm=36.2e-3, Ls=37.7e-3, Lr=37.7e-3)
J_MOTOR, U, W, PP = 0.195, 400*math.sqrt(2/3), 100*math.pi, 2
INSTANTS = (50, 100, 250, 500, 1000, 1500, 2000, 2500)                  # ms


def currents(psi_s, psi_r):
    m = MOTOR
    det = m['Ls']*m['Lr'] - m['Lm']**2
    return (m['Lr']*psi_s - m['Lm']*psi_r)/det, (m['Ls']*psi_r - m['Lm']*psi_s)/det


def torque_of(psi_s, i_s):
    return 1.5*PP*(psi_s.conjugate()*i_s).imag


def equivalent_circuit(slip):
    """current (rms) and torque in the steady state"""
    m = MOTOR
    zr, zm = m['Rr']/slip + 1j*W*(m['Lr'] - m['Lm']), 1j*W*m['Lm']
    i = U/(m['Rs'] + 1j*W*(m['Ls'] - m['Lm']) + zm*zr/(zm + zr))
    return abs(i)/math.sqrt(2), 1.5*abs(i*zm/(zm + zr))**2*m['Rr']/slip/W*PP


def direct_start(c, h=1e-4):
    """motor and fan from rest on 400 V, 50 Hz: rows of t [ms], iu [A], torque of the motor, load [Nm], speed [rpm]"""
    def f(t, x):
        psi_s, psi_r, w = x
        i_s, i_r = currents(psi_s, psi_r)
        return np.array([U*cmath.exp(1j*W*t) - MOTOR['Rs']*i_s, -MOTOR['Rr']*i_r + 1j*PP*w*psi_r,
                         (torque_of(psi_s, i_s) - c(w.real)['tau_load_out'])/(J_MOTOR + c.p['J'])])
    rows = []
    for t, psi_s, psi_r, w in rk4(f, np.zeros(3, complex), INSTANTS[-1]*1e-3, h, round(0.05/h)):
        i_s, _ = currents(psi_s, psi_r)
        rows.append([1e3*t.real, i_s.real, torque_of(psi_s, i_s), c(w.real)['tau_load_out'], w.real/RPM])
    return np.array([r for r in rows if round(r[0]) in INSTANTS])


def motor():
    i, t = equivalent_circuit(1 - 1475/1500)
    check('motor at 1475 rpm: torque [Nm] and current [A] of the catalogue', [t, i], [142, 40.9], 1.5)
    check('  breakdown torque/rated torque', max(equivalent_circuit(s)[1] for s in np.linspace(0.01, 0.5, 981))/142, 3,
          0.1)
    rows = direct_start(Component())
    check('integration: steps of 100 us against 200 us', rows, direct_start(Component(), 2e-4), 0.01)
    fan, low, high = Component(), 1e-4, 0.05                            # slip where motor and fan have the same torque
    for _ in range(60):
        s = (low + high)/2
        low, high = (s, high) if equivalent_circuit(s)[1] < fan((1 - s)*W/PP)['tau_load_out'] else (low, s)
    check('end of the start: speed of the steady state [rpm]', rows[-1, 4], 1500*(1 - s), 0.1)
    check('  torque of the motor = load [Nm]', rows[-1, 2], rows[-1, 3], 0.2)
    i, t = equivalent_circuit(s)
    print(f'   steady state: {1500*(1 - s):.1f} rpm, {t:.1f} Nm, {i:.1f} A, '
          f'{fan((1 - s)*W/PP)["pload_out"]/1e3:.2f} kW at the shaft')
    print('      t [ms]      iu [A]   motor [Nm]    load [Nm]  speed [rpm]')
    for r in rows:
        print('   %9.0f %11.3f %12.3f %12.3f %12.3f' % tuple(r))
    path = os.path.join(HERE, 'test_propeller.m')
    body = re.search(r'\bSTART = \[(.*?)\];', open(path, encoding='utf8').read(), re.S).group(1)
    written = np.array(re.findall(r'[-+\d.e]+', re.sub(r'%[^\n]*|\.\.\.', ' ', body)), float)
    check('values written in test_propeller.m', written.reshape(rows.shape), rows, 1e-3)


def main():
    print('A. structure')
    structure(Component())
    library(Component())
    print('B. laws of the fans')
    laws()
    print('C. measurements')
    measurements()
    print('D. runs in time')
    runs()
    print('E. direct start of a motor of 22 kW, 4 poles, with the default fan')
    motor()
    print(f'\n{n_checks} checks, ' + ('all passed' if n_failed == 0 else f'{n_failed} FAILED'))
    return 1 if n_failed else 0


if __name__ == '__main__':
    sys.exit(main())
