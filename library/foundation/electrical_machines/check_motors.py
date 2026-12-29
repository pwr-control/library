#!/usr/bin/env python3
"""Checks of the motor components of this folder that do not have a check of their own:

  PMSM in the phases u, v, w    pmsm_uvw, pmsm_spatial_harmonics_uvw, pmsm_uvw_with_harmonics, pmsm_uvw_with_harmonics_2
  PMSM in two axes              pmsm_alphabeta, pmsm_dq2
  induction motor               im, im_uvw, im_uvw_2

Pure Python (numpy only, no Simscape). The equations are not retyped: the .ssc files are read and their equations are
evaluated as they are written, with the reader of +pmsm_uvw_with_harmonics_3/check_pmsm_uvw_with_harmonics_3.py.

  A. structure: equations = variables + outputs, equations with der() = differentiated variables (the Simscape rule),
     initial targets of the states; ports, parameters and variables of the built library = those of the .ssc; what the
     two blocks of masked_models that use these components set in them;
  B. random points, PMSM: the components in the phases against the flux linkages of one phase and the derivative of the
     co-energy, the two in two axes against the equations in dq; all the outputs;
  C. random points, induction motors: against flux linkages, voltages and torque written in the axes of the rotor;
  D. runs in time: the components of the same motor on the same supply give the same currents, torque and speed. PMSM
     with a load, from the synchronous speed; induction motor of 3 hp of Krause (Analysis of Electric Machinery), direct
     start, then steady state against the equivalent circuit;
  E. reference values of test_motors.m (the same runs in Simscape).

Run:  python3 check_motors.py      (exit code 0 if all pass, about 15 s)
"""
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '+pmsm_uvw_with_harmonics_3'))
import check_pmsm_uvw_with_harmonics_3 as pm   # noqa: E402
from check_pmsm_uvw_with_harmonics_3 import check, inverse_park, park   # noqa: E402

PHASES = ['isu', 'isv', 'isw', 'psi_r_u', 'psi_r_v', 'psi_r_w', 'uu', 'uv', 'uw', 'omega_m', 'd_omega_m', 'theta_m']
# quantities from which each component is evaluated, and states with an initial target
KNOWN = {'pmsm_alphabeta': ['ialpha', 'ibeta', 'd_ialpha', 'd_ibeta', 'omega_m', 'd_omega_m', 'theta'],
         'pmsm_dq2': ['id', 'iq', 'd_id', 'd_iq', 'phi_d', 'phi_q', 'D_w', 'C_w', 'd_omega_shaft'],
         'im': ['ia', 'ib', 'psi_a', 'psi_b', 'd_ia', 'd_ib', 'omega', 'd_omega'], 'im_uvw': PHASES, 'im_uvw_2': PHASES}
TARGETS = {'pmsm_alphabeta': ['omega_m', 'theta', 'ialpha', 'ibeta'], 'pmsm_dq2': ['id', 'iq', 'phi_q'],
           'im': ['omega', 'ia', 'ib', 'psi_a', 'psi_b'],
           **dict.fromkeys(['im_uvw', 'im_uvw_2'], ['omega_m', 'theta_m', 'isu', 'isv', 'psi_r_u', 'psi_r_v', 'psi_r_w'])}
# harmonics of the magnet flux linkage: order, parameter, sign
HARMONICS = {'pmsm_uvw': [], 'pmsm_spatial_harmonics_uvw': [(5, 'h5', 1), (7, 'h7', -1)],
             'pmsm_uvw_with_harmonics': [(5, 'h5', 1), (7, 'h7', -1)],
             'pmsm_uvw_with_harmonics_2': [(5, 'h5', 1), (11, 'h11', -1)]}


def component(name, **parameters):
    kind = type(name, (pm.Component,), {'state': KNOWN[name]}) if name in KNOWN else pm.Component
    return kind(os.path.join(HERE, '+' + name, name + '.ssc'), **parameters)


def solve(c, known, unknown, given):
    """values of the names in `unknown` for which the component gives the values in `given` (linear)"""
    f = lambda x: (lambda v: np.array([v[n] for n in given]))(c.all(**known, **dict(zip(unknown, x))))
    f0 = f(np.zeros(len(unknown)))
    a = np.array([f(e) - f0 for e in np.eye(len(unknown))]).T
    return dict(zip(unknown, np.linalg.solve(a, np.array(list(given.values())) - f0)))


# ------------------------------------------------------------------------------------------------------ A. structure
def built_library(name):
    """ports on the left and on the right, names of the parameters and of the variables of the block in the built library"""
    with zipfile.ZipFile(os.path.join(HERE, name + '_lib.slx')) as z:
        block = ET.fromstring(z.read('simulink/systems/system_root.xml')).find('.//Block')
    ports = [[p.find("P[@Name='PortId']").text for p in block.iter('Port') if p.get('Type') == side]
             for side in ('lconn', 'rconn')]
    names = [m.get('Name') for m in block.iter('MaskParameter')]
    variables = [n[:-8] for n in names if n.endswith('_specify') and not n.endswith('_nominal_specify')]
    return *ports, names, variables


def structure(name):
    c = component(name)
    variables, outputs = c.members['variables'], c.members['outputs']
    check(f'{name}: equations = variables + outputs', len(c.equations), len(variables) + len(outputs), None)
    differentiated = {n for a, b in c.equations for n in pm._names(a) | pm._names(b)
                      if n.startswith('d_') and n[2:] in variables}
    check(f'{name}: equations with der() = derivatives',
          sum(1 for a, b in c.equations if differentiated & (pm._names(a) | pm._names(b))), len(differentiated), None)
    pm.targets(c, f'{name}: initial targets, zero with high priority', TARGETS.get(name, pm.STATES),
               [('phi_d', 'high', None)] if name == 'pmsm_dq2' else [])            # None: the value is a parameter
    left, right, names, built = built_library(name)
    check(f'{name}: ports of the library, left', left, c.ports('left'), None)
    check(f'{name}: ports of the library, right', right, c.ports('right'), None)
    public = re.findall(r'^    (parameters|variables) *\n(.*?)^    end', re.sub(r'%[^\n]*', '', open(
        os.path.join(HERE, '+' + name, name + '.ssc'), encoding='utf8').read()), re.M | re.S)
    declared = {kind: {n for n in c.members[kind] if re.search(rf'^\s*{n} *=', body, re.M)} for kind, body in public}
    check(f'{name}: names of the parameters and variables',
          (sorted(declared['parameters'] - set(names)), sorted(declared.get('variables', set()) ^ set(built))),
          ([], []), None)


def masked_block(file, name, targets):
    """block of library/masked_models that wraps the component: initial values that it sets, parameters"""
    path = os.path.join(HERE, '..', '..', 'masked_models', 'electrical_machines', file + '.slx')
    with zipfile.ZipFile(path) as z:
        blocks = [{p.get('Name'): p.text for p in b.iter('P')} for n in z.namelist()
                  if re.fullmatch(r'simulink/systems/system_\w+\.xml', n) for b in ET.fromstring(z.read(n)).iter('Block')]
    data, = [b for b in blocks if b.get('ComponentPath') == f'{name}.{name}']
    check(f'{file}: initial values', [n[:-8] for n, v in data.items() if n.endswith('_specify') and v == 'on'], targets, None)
    check(f'{file}: parameters not set', [n for n in component(name).members['parameters'] if n not in data], [], None)


# -------------------------------------------------------------------------------------------- B. PMSM, random points
MOTOR = dict(number_poles=8, Lmu=2e-4, La=1e-3, Lb=2e-4, Rs=0.05)
PSI = 0.1


def reference(c, name):
    p = {**c.p, 'h3': 0.0, 'h5': 0.0, 'h7': 0.0, 'h11': 0.0}
    for order, parameter, sign in HARMONICS[name]:
        p[f'h{order}'] = sign*c.p[parameter]
    return pm.Reference(p)


def pmsm_in_the_phases(name):
    c = component(name, **MOTOR)
    ref = reference(c, name)
    print('  ', name, ', '.join(f'{h} = {c.p[h]:g} %' for _, h, _ in HARMONICS[name]) or '(sinusoidal)')
    for v, i, omega, theta, put in pm.random_points(c, ref, 200, 1, 300.0, PSI):
        m, e = ref.magnet(theta, PSI), 1e-6
        emf = omega*(ref.magnet(theta + e, PSI) - ref.magnet(theta - e, PSI))/(2*e)
        put('magnet flux linkages in all the axes [Vs]', [v[f'psi_r_{k}'] for k in 'uvw'] + [
            v[f'psi_r_{k}_out'] for k in ('d', 'q', 'alpha', 'beta')], [*m, *(park(theta) @ m)[:2], *(park(0.0) @ m)[:2]])
        put('back-emf d and q [V]', [v['ed_out'], v['eq_out']], (park(theta) @ emf)[:2])
        put('currents at the outputs [A]', [v[n] for n in (
            'iu_out', 'iv_out', 'iw_out', 'ialpha_out', 'ibeta_out') if n in v],
            [*i, *(park(0.0) @ i)[:2 if 'ialpha_out' in v else 0]])


def compare(name, n, point):
    """largest differences of n random points; point(rng) returns {label: (values, expected)}"""
    rng, rows = np.random.default_rng(1), [None]*n
    for k in range(n):
        rows[k] = point(rng)
    for label in rows[0]:
        a, b = (np.concatenate([np.atleast_1d(r[label][j]) for r in rows]) for j in (0, 1))
        check(f'{name}: {label}', a, b, 1e-9*max(1.0, np.max(np.abs(b))))


def dq_reference(Ld, Lq, R, psi_m, pp, i, di, omega):
    """voltages and torque of the PMSM in dq"""
    psi = np.array([Ld*i[0] + psi_m, Lq*i[1]])
    u = R*i + np.array([Ld, Lq])*di + omega*np.array([-psi[1], psi[0]])
    return u, 1.5*pp*(psi[0]*i[1] - psi[1]*i[0]), psi


def alphabeta_point(rng):
    c = component_alphabeta
    i, di, w, dw, theta = rng.uniform(-300, 300, 2), rng.uniform(-3e5, 3e5, 2), *rng.uniform(-200, 200, 2), rng.uniform(-7, 7)
    v = c.all(*i, *di, w, dw, theta)
    pp = c.p['number_poles']/2
    turn = np.array([[math.cos(theta), math.sin(theta)], [-math.sin(theta), math.cos(theta)]])      # alpha, beta -> d, q
    idq = turn @ i
    didq = turn @ di + pp*w*np.array([idq[1], -idq[0]])
    u, torque, _ = dq_reference(1.5*(c.p['Ls'] - c.p['Lb']), 1.5*(c.p['Ls'] + c.p['Lb']), c.p['Rs'], c.p['psi_m'], pp, idq,
                                didq, pp*w)
    magnet = c.p['psi_m']*np.array([math.cos(theta), math.sin(theta)])
    return {'voltages [V]': ([v['ualpha'], v['ubeta']], turn.T @ u), 'torque [Nm]': (v['torque_e_out'], torque),
            'torque at the shaft [Nm]': (v['tau_load'], c.p['J']*dw + c.p['b']*w - torque),
            'currents, speeds, magnet flux linkage, back-emf': (
                [v[n + '_out'] for n in ('i_alpha', 'i_beta', 'omega_elec', 'omega_mech', 'psi_alpha', 'psi_beta', 'e_alpha',
                                         'e_beta')], [*i, pp*w, w, *magnet, -pp*w*magnet[1], pp*w*magnet[0]])}


def dq2_point(rng):
    c = component_dq2
    i, di, wd, wc, dw = rng.uniform(-900, 900, 2), rng.uniform(-9e5, 9e5, 2), *rng.uniform(-200, 200, 3)
    v = c.all(*i, *di, c.p['phi_m'], 0.0, wd, wc, dw)
    pp, w = c.p['poles']/2, wd - wc
    u, torque, psi = dq_reference(c.p['Ld'], c.p['Lq'], c.p['Rs'], c.p['phi_m'], pp, i, di, pp*w)
    rms = lambda x: math.hypot(*x)/math.sqrt(2)
    return {'voltages [V]': ([v['ud'], v['uq']], u), 'torque [Nm]': (v['tau_m'], torque),
            'torque at the shaft and at the case [Nm]': (
                [v['tau_load'], v['tau_case']], [c.p['J']*dw + c.p['b']*w - torque, torque - c.p['b']*w]),
            'other outputs': ([v[n + '_out'] for n in ('omega', 'ig', 'id', 'iq', 'psi_d', 'psi_q', 'ed', 'eq', 'vg', 'ud',
                                                       'uq', 'pin')],
                              [w, rms(i), *i, *psi, 0.0, pp*w*c.p['phi_m'], rms(u), *u, 1.5*u @ i])}


# -------------------------------------------------------------------------------- C. induction motors, random points
def im_point(rng):
    """the voltages from the derivative of the stator flux linkages, without alpha, beta, gamma, sigma of the component"""
    c = component_im
    p, z = c.p, lambda s: complex(*rng.uniform(-s, s, 2))
    i, psi, di, w, dw = z(900), z(2), z(9e4), *rng.uniform(-400, 400, 2)
    v = c.all(i.real, i.imag, psi.real, psi.imag, di.real, di.imag, w, dw)
    ir = (psi - p['Lm']*i)/p['Lr']
    dpsi = -p['Rr']*ir + 1j*w*psi
    u = p['Rs']*i + p['Ls']*di + p['Lm']*(dpsi - p['Lm']*di)/p['Lr']
    torque = 1.5*p['cp']*((p['Ls']*i + p['Lm']*ir).conjugate()*i).imag
    two = lambda x: [x.real, x.imag]
    return {'voltages [V]': ([v['ua'], v['ub']], two(u)),
            'derivative of the rotor flux linkages [V]': ([v['d_psi_a'], v['d_psi_b']], two(dpsi)),
            'torque at the shaft [Nm]': (v['tau'], p['J']*dw/p['cp'] - torque),
            'outputs': ([v[n] for n in ('is_alpha', 'is_beta', 'ir_alpha', 'ir_beta', 'psi_alpha', 'psi_beta')],
                        two(i) + two(ir) + two(psi))}


def im_phases_point(rng, c):
    """flux linkages, currents and torque in the axes d, q, 0 of the rotor; its phases are already in them"""
    p, i, psi_r, u = c.p, rng.uniform(-900, 900, 3), rng.uniform(-2, 2, 3), rng.uniform(-600, 600, 3)
    w, dw, theta = *rng.uniform(-400, 400, 2), rng.uniform(-7, 7)
    v = c.all(*i, *psi_r, *u, w, dw, theta)
    idq, fr = park(theta) @ i, park(0.0) @ psi_r
    ir = np.array([(fr[0] - p['Lm']*idq[0])/p['Lr'], (fr[1] - p['Lm']*idq[1])/p['Lr'], fr[2]/(p['Lr'] - p['Lm'])])
    fs = np.array([p['Ls']*idq[0] + p['Lm']*ir[0], p['Ls']*idq[1] + p['Lm']*ir[1], (p['Ls'] - p['Lm'])*idq[2]])
    torque = 1.5*p['pp']*(fs[0]*idq[1] - fs[1]*idq[0])
    ir_uvw, fs_uvw = inverse_park(0.0) @ ir, inverse_park(theta) @ fs
    wm = w/p['pp']
    get = lambda *names: [v[n + '_out'] for n in names]
    angle = lambda x: math.remainder(x, 2*math.pi)
    out = {'derivative of the flux linkages [V]': ([v[f'd_psi_{a}_{k}'] for a in 'sr' for k in 'uvw'],
                                                   [*(u - p['Rs']*i), *(-p['Rr']*ir_uvw)]),
           'torque, and torque at the shaft [Nm]': ([v['tau_m_out'], v['tau_l']],
                                                    [torque, p['Jm']*dw/p['pp'] + p['bm']*wm - torque]),
           'currents u, v, w, d, q [A]': (get('isu', 'isv', 'isw', 'iru', 'irv', 'irw', 'isd', 'isq', 'ird', 'irq'),
                                          [*i, *ir_uvw, *idq[:2], *ir[:2]]),
           'flux linkages u, v, w, d, q [Vs]': (
               get('psi_s_u', 'psi_s_v', 'psi_s_w', 'psi_r_u', 'psi_r_v', 'psi_r_w', 'psi_s_d', 'psi_s_q', 'psi_r_d',
                   'psi_r_q'), [*fs_uvw, *psi_r, *fs[:2], *fr[:2]]),
           'speed and angle': (get('omega_m', 'theta_m'), [w, angle(theta)])}
    if 'isx_out' in v:
        slip = math.atan2(fr[1], fr[0])
        space = [complex(*x[:2]) for x in (idq, ir, fs, fr)]                    # rotor axes
        two = lambda a: [y for x in space for y in ((x*np.exp(1j*a)).real, (x*np.exp(1j*a)).imag)]
        order = ('is', 'ir', 'psi_s', 'psi_r')
        out['axes of the rotor flux x, y'] = (get(*(n + k if n[0] == 'i' else f'{n}_{k}' for n in order for k in 'xy')),
                                              two(-slip))
        out['axes of the stator alpha, beta'] = (get(*(f'{n}_{k}' for n in order for k in ('alpha', 'beta'))), two(theta))
        out['angle of the rotor flux'] = (get('theta_slip', 'theta_s'), [slip, angle(theta + slip)])
    return out


# ------------------------------------------------------------------------------------------------- D. runs in time
def run(f, x, t_end, h, every=1):
    """Runge-Kutta 4; f(t, x) returns the derivative and the quantities to keep; rows of [t, quantities]"""
    rows = []
    for k in range(int(round(t_end/h)) + 1):
        k1, y = f(k*h, x)
        if k % every == 0:
            rows.append([k*h, *y])
        k2 = f(k*h + h/2, x + h/2*k1)[0]
        k3 = f(k*h + h/2, x + h/2*k2)[0]
        k4 = f(k*h + h, x + h*k3)[0]
        x = x + h/6*(k1 + 2*k2 + 2*k3 + k4)
    return np.array(rows)


# PMSM on a sinusoidal supply: amplitude [V], angle at t = 0 from the d axis [deg], frequency [Hz], magnets [Vs]
SUPPLY = dict(U=70.0, angle=100.0, f=100.0)
SHAFT = dict(J=5e-3, b=0.06)                                # kg m2, Nm s/rad: the friction is the load
PMSM = dict(number_poles=8, Lmu=2e-4, La=1e-3, Lb=2e-4, Rs=0.2)
INSTANTS = [2, 5, 10, 15, 20, 30, 40]                       # ms


def supply(t):
    return SUPPLY['U']*np.cos(2*math.pi*SUPPLY['f']*t + math.radians(SUPPLY['angle']) + pm.SHIFT)


def pmsm_run(name, **parameters):
    """id, iq, torque and electrical speed from the synchronous speed, without currents, star not connected"""
    c = component(name, **parameters)
    omega0, h, t_end = 2*math.pi*SUPPLY['f'], 5e-5, 0.04

    def phases(t, x):
        d = c.forward(x[:3], x[3], x[4], supply(t), 0.0, False, PSI)
        v = c.evaluate(x[:3], d[:3], x[3], d[3], x[4], PSI)
        return d, [v['id_out'], v['iq_out'], v['tau_out'], x[3]]

    def alphabeta(t, x):
        u = park(0.0)[:2] @ supply(t)
        k = dict(ialpha=x[0], ibeta=x[1], omega_m=x[2], theta=x[3])
        d = solve(c, k, ['d_ialpha', 'd_ibeta', 'd_omega_m'], dict(ualpha=u[0], ubeta=u[1], tau_load=0.0))
        v = c.all(**k, **d)
        co, si = math.cos(x[3]), math.sin(x[3])
        return np.array([*d.values(), v['omega']]), [co*x[0] + si*x[1], co*x[1] - si*x[0], v['torque_e_out'], v['omega']]

    def dq2(t, x):
        pp = c.p['poles']/2                                 # x[3] is the angle of the rotor, which this component does not have
        u = park(x[3])[:2] @ supply(t)
        k = dict(id=x[0], iq=x[1], phi_d=c.p['phi_m'], phi_q=0.0, D_w=x[2], C_w=0.0)
        d = solve(c, k, ['d_id', 'd_iq', 'd_omega_shaft'], dict(ud=u[0], uq=u[1], tau_load=0.0))
        v = c.all(**k, **d)
        return np.array([*d.values(), pp*x[2]]), [x[0], x[1], v['tau_m'], pp*x[2]]
    if name == 'pmsm_alphabeta':
        return run(alphabeta, np.array([0, 0, omega0/c.p['number_poles']*2, 0.0]), t_end, h, 20)
    if name == 'pmsm_dq2':
        return run(dq2, np.array([0, 0, omega0/c.p['poles']*2, 0.0]), t_end, h, 20)
    return run(phases, np.array([0, 0, 0, omega0, 0.0]), t_end, h, 20)


# induction motor of 3 hp, 220 V, 60 Hz, 4 poles, 1710 rpm of Krause; no friction (im has none)
KRAUSE = dict(Rs=0.435, Rr=0.816, Lm=26.13/(120*math.pi), Ls=(26.13 + 0.754)/(120*math.pi), Lr=(26.13 + 0.754)/(120*math.pi))
IM_U, IM_F, IM_J, IM_PP = 220*math.sqrt(2/3), 60.0, 0.089, 2
IM_DAMPER = 0.066                                           # Nm s/rad on the shaft, about the rated torque
IM_INSTANTS = [10, 25, 50, 100, 200, 300, 600]              # ms


def im_run(name, t_end=0.6, h=1e-4, U=IM_U):
    """current of the phase u, amplitude of the rotor flux, torque, electrical speed, amplitude of the current; direct start"""
    p = dict(KRAUSE, J=IM_J, cp=IM_PP) if name == 'im' else dict(KRAUSE, Jm=IM_J, bm=0.0, pp=IM_PP)
    c, we = component(name, **p), 2*math.pi*IM_F

    def axes(t, x):
        k = dict(zip(('ia', 'ib', 'psi_a', 'psi_b', 'omega'), x))
        d = solve(c, k, ['d_ia', 'd_ib', 'd_omega'], dict(ua=U*math.cos(we*t), ub=U*math.sin(we*t),
                                                          tau=-IM_DAMPER*x[4]/IM_PP))
        v = c.all(**k, **d)
        torque = 1.5*IM_PP*p['Lm']/p['Lr']*(x[2]*x[1] - x[3]*x[0])
        return np.array([d['d_ia'], d['d_ib'], v['d_psi_a'], v['d_psi_b'], d['d_omega']]), [
            x[0], math.hypot(x[2], x[3]), torque, x[4], math.hypot(x[0], x[1])]

    def phases(t, x):                                       # x: stator and rotor flux linkages, speed, angle
        k = dict(zip(('psi_r_u', 'psi_r_v', 'psi_r_w', 'omega_m', 'theta_m'), x[3:]),
                 **dict(zip(('uu', 'uv', 'uw'), U*np.cos(we*t + pm.SHIFT))))
        k.update(solve(c, dict(k, d_omega_m=0.0), ['isu', 'isv', 'isw'], dict(zip(('psi_s_u', 'psi_s_v', 'psi_s_w'), x[:3]))))
        k.update(solve(c, k, ['d_omega_m'], dict(tau_l=-IM_DAMPER*x[6]/IM_PP)))
        v = c.all(**k)
        return np.array([v[f'd_psi_{a}_{b}'] for a in 'sr' for b in 'uvw'] + [k['d_omega_m'], x[6]]), [
            v['isu_out'], math.hypot(v['psi_r_d_out'], v['psi_r_q_out']), v['tau_m_out'], x[6],
            math.hypot(v['isd_out'], v['isq_out'])]
    return run(axes, np.zeros(5), t_end, h, 10) if name == 'im' else run(phases, np.zeros(8), t_end, h, 10)


def equivalent_circuit(slip, U=IM_U):
    """stator current (peak), rotor flux (peak) and torque in the steady state"""
    p, w = KRAUSE, 2*math.pi*IM_F
    zr = p['Rr']/slip + 1j*w*(p['Lr'] - p['Lm'])
    zm = 1j*w*p['Lm']
    i = U/(p['Rs'] + 1j*w*(p['Ls'] - p['Lm']) + zm*zr/(zm + zr))
    ir = -i*zm/(zm + zr)
    return abs(i), abs(p['Lr']*ir + p['Lm']*i), 1.5*abs(ir)**2*p['Rr']/slip/w*IM_PP


def same(label, runs, reference, tol):
    """largest difference between the runs, in all the quantities, as a fraction of the largest value of each"""
    print('  ', label)
    for name, rows in runs.items():
        scale = np.max(np.abs(reference[:, 1:]), axis=0)
        check(f'   {name}: largest relative difference', np.max(np.abs(rows[:, 1:] - reference[:, 1:])/scale), 0.0, tol)


def table(rows, instants):
    return np.array([rows[int(round(t*1e-3/(rows[1, 0] - rows[0, 0]))), :5] for t in instants])*[1e3, 1, 1, 1, 1]


def main():
    print('A. structure')
    for name in [*HARMONICS, *KNOWN]:
        structure(name)
    masked_block('permanent_magnet_synchronous_machine', 'pmsm_uvw_with_harmonics', ['omega', 'theta'])
    masked_block('induction_machine', 'im_uvw_2', [])

    print('B. PMSM at 200 random points')
    for name in HARMONICS:
        pmsm_in_the_phases(name)
    compare('pmsm_alphabeta', 200, alphabeta_point)
    compare('pmsm_dq2', 200, dq2_point)

    print('C. induction motors at 200 random points')
    compare('im', 200, im_point)
    for name in ('im_uvw', 'im_uvw_2'):
        c = component(name)
        compare(name, 200, lambda rng: im_phases_point(rng, c))

    print('D. runs in time')
    p3 = 'pmsm_uvw_with_harmonics_3'
    phases = dict(PMSM, **SHAFT, b_square=0.0)
    Ld, Lq = PMSM['Lmu'] + 1.5*(PMSM['La'] - PMSM['Lb']), PMSM['Lmu'] + 1.5*(PMSM['La'] + PMSM['Lb'])
    zero = lambda *names: {n: 0.0 for n in names}
    plain = pmsm_run(p3, **phases)
    same(f'PMSM without harmonics, against {p3}', {
        'pmsm_uvw': pmsm_run('pmsm_uvw', **phases),
        'pmsm_spatial_harmonics_uvw': pmsm_run('pmsm_spatial_harmonics_uvw', **phases, **zero('h5', 'h7')),
        'pmsm_uvw_with_harmonics': pmsm_run('pmsm_uvw_with_harmonics', **phases, **zero('h5', 'h7')),
        'pmsm_uvw_with_harmonics_2': pmsm_run('pmsm_uvw_with_harmonics_2', **phases, **zero('h5', 'h11')),
        'pmsm_alphabeta': pmsm_run('pmsm_alphabeta', number_poles=8, psi_m=PSI, Ls=(Ld + Lq)/3, Lb=(Lq - Ld)/3,
                                   Rs=PMSM['Rs'], **SHAFT),
        'pmsm_dq2': pmsm_run('pmsm_dq2', poles=8, phi_m=PSI, Ld=Ld, Lq=Lq, Rs=PMSM['Rs'], **SHAFT)}, plain, 1e-6)
    phases['b_square'] = 1e-4
    h57 = pmsm_run(p3, **phases, h5=4.0, h7=-2.0)
    h511 = pmsm_run(p3, **phases, h5=4.0, h11=-1.0)
    same(f'5th harmonic 4 %, 7th 2 %, quadratic friction, against {p3} with h7 = -2 %', {
        n: pmsm_run(n, **phases, h5=4.0, h7=2.0) for n in ('pmsm_spatial_harmonics_uvw', 'pmsm_uvw_with_harmonics')}, h57, 1e-6)
    same(f'5th harmonic 4 %, 11th 1 %, quadratic friction, against {p3} with h11 = -1 %', {
        'pmsm_uvw_with_harmonics_2': pmsm_run('pmsm_uvw_with_harmonics_2', **phases, h5=4.0, h11=1.0)}, h511, 1e-6)
    start = im_run('im_uvw_2')
    same('direct start of the induction motor, against im_uvw_2', {n: im_run(n) for n in ('im', 'im_uvw')}, start, 1e-5)
    i, flux, torque = equivalent_circuit(1 - start[-1, 4]/(2*math.pi*IM_F))
    for label, got, expected in (('current, peak [A]', start[-1, 5], i), ('rotor flux, peak [Vs]', start[-1, 2], flux),
                                 ('torque [Nm]', start[-1, 3], torque)):
        check('end of the start = equivalent circuit: ' + label, got, expected, 2e-3*expected)
    print('E. reference values of test_motors.m')
    text = open(os.path.join(HERE, 'test_motors.m'), encoding='utf8').read()
    for name, rows, columns in (('PLAIN', table(plain, INSTANTS), 'id [A]   iq [A]   torque [Nm]  speed [rad/s]'),
                                ('H5_H7', table(h57, INSTANTS), 'the same with the 5th harmonic 4 %, the 7th -2 %'),
                                ('H5_H11', table(h511, INSTANTS), 'the same with the 5th harmonic 4 %, the 11th -1 %'),
                                ('START', table(start, IM_INSTANTS), 'iu [A]   rotor flux [Vs]   torque [Nm]  speed [rad/s]')):
        print(f'   {name}: t [ms]  {columns}')
        for r in rows:
            print('      %4.0f %10.4f %10.4f %10.4f %10.4f' % tuple(r))
        check(f'values written in test_motors.m, {name}', pm.matlab(text, name).reshape(rows.shape), rows, 1e-4)
    return pm.summary()


component_alphabeta = component('pmsm_alphabeta', number_poles=6, Ls=1e-3, Lb=3e-4, Rs=0.05, psi_m=0.1)
component_dq2 = component('pmsm_dq2')
component_im = component('im')

if __name__ == '__main__':
    sys.exit(main())
