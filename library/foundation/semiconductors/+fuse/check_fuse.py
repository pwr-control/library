#!/usr/bin/env python3
"""Checks of fuse.fuse (fuse with its time-current curve and its arc).

Pure Python (numpy only, no Simscape). The laws of the block are not retyped: fuse.ssc is read, its
parameters and the law of the arc are translated to Python expressions and evaluated as they are
written, and its equations, modes and transitions are compared with the ones this script solves.
The test circuit is a source in series with a resistor, an inductor and the fuse:

        e(t) = sqrt(2)*E*sin(w0*t + th) --- R --- L ---[ fuse ]---

  A. structure of fuse.ssc: equations, initial heating, count of the pulses, modes, transitions,
     output M, dialog; the law of the arc is zero inside +-U_arc and odd;
  B. melting, against the datasheet of the default fuse: the time-current curve from 40 ms on, the
     pre-arcing I2t, the short circuits cleared in the first half-wave against the method of the
     guides of the manufacturers (the RMS value of the current from the start of the fault meets the
     time-current curve) and the peak let-through current against its curve;
  C. arc: the clearing test of the datasheet (1250 V, power factor 0.15, prospective currents up to
     100 kA, closing angles from 0 to 90 degrees), total I2t and arc voltage against the datasheet;
     the same with 0.85 times the peak arc voltage at lower working voltages; energy balance;
  D. fixed step, backward Euler, as the Simscape local solver takes the block, against the exact
     solution;
  E. reference values of the cases that test_fuse.m runs in Simscape: the ones written there are the
     ones computed here;
  F. the library ../fuse_lib.slx is the one that ssc_build writes from this file: name of the block,
     ports, description, parameters with their defaults and units, variables. After a change to the
     component the check fails until the library is built again (ssc_build fuse in the folder
     above, in MATLAB).

Run:  python3 check_fuse.py [folder of fuse.ssc]
The output of a run without arguments is kept in check_fuse_output.txt.

Exact solution. In each mode the circuit is linear, so the current is a sum of exponentials
C_m*exp(l_m*t); its square is a sum of the same kind, and so are the response of each cell and the
integral of i^2. The only numerical steps are the search of the melting time (w = 1) and of the zero
of the current. The leakage of the open fuse (2 mA) is neglected.

Datasheet: Eaton Bussmann 170M7532 (size 4, 1250 V a.c., 1800 A, breaking capacity 100 kA, 280 W),
points read from the curves: time-current curve, peak let-through current, peak arc voltage and
correction factor of the clearing I2t against the working voltage.
"""
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
W0 = 2*math.pi*50
nfail = 0
nchk = 0

# ---------------------------------------------------------------------------- datasheet of the default fuse
DS_T = np.array([0.1, 0.3, 1, 2, 3, 5, 7, 10, 14, 20, 30, 40, 70, 100, 300, 1e3, 3e3, 1e4, 3e4, 1e5, 3e5, 1e6])*1e-3
DS_I = np.array([130, 78, 44.9, 34.1, 29.4, 25.1, 23.4, 22.3, 21.5, 21, 20.4, 20, 19.5, 19.2, 18, 16.2, 13.9, 11.3,
                 8.73, 6.36, 4.82, 3.73])*1e3
# prospective current [A RMS] and peak let-through current [A], power factor 0.15: the largest values
DS_CUT = np.array([[16, 37.5], [20, 46.9], [25, 50.4], [30, 53.4], [40, 57.4], [60, 63.5], [100, 72.1]])*1e3
DS = {'In': 1800.0, 'E': 1250.0, 'P': 280.0, 'pre': 1.7e6, 'tot': 11e6, 'Ic': 100e3}
# working voltage [V], peak arc voltage [V], correction factor of the clearing I2t
DS_ARC = np.array([[600, 1482, 0.538], [800, 1782, 0.651], [1000, 2078, 0.789], [1250, 2434, 1.0]])


def chk(label, got, expected, tol):
    """One line per check; tol is absolute."""
    global nfail, nchk
    nchk += 1
    ok = abs(got - expected) <= tol          # False for NaN
    if not ok:
        nfail += 1
    print('  %-66s got %11.6g, expected %11.6g (+- %.3g)  %s' % (label, got, expected, tol, 'OK' if ok else 'FAIL'))
    return ok


def chk_true(label, cond):
    global nfail, nchk
    nchk += 1
    if not cond:
        nfail += 1
    print('  %-66s %s' % (label, 'OK' if cond else 'FAIL'))
    return cond


# ====================================================================================== .ssc files
def strip_comment(line):
    k = line.find('%')
    return line if k < 0 else line[:k]


def to_python(expr):
    """Simscape expression -> Python expression (values in SI units, row vectors as arrays)."""
    e = re.sub(r"\{\s*([^,{}]+?)\s*,\s*'[^']*'\s*\}", r'(\1)', expr)     # {value, 'unit'} -> (value)
    e = re.sub(r'\[([^\[\],;]*)\]', lambda m: 'array([%s])' % ', '.join(m.group(1).split()), e)
    return e.replace('^', '**').replace('.*', '*').replace('./', '/').strip()


def statements(body):
    """Statements of a section: split at the semicolons that are not inside brackets."""
    out, buf, depth = [], '', 0
    for ch in body:
        if ch in '[({':
            depth += 1
        elif ch in '])}':
            depth -= 1
        if ch == ';' and depth == 0:
            out.append(buf)
            buf = ''
        else:
            buf += ch
    return [' '.join(q.split()) for q in out + [buf] if q.strip()]


def read_ssc(path):
    """Sections of a .ssc file: public parameters (name -> value, name -> unit), the names of the
    variables with an initial target, of the ones that are only observed and of the event variables,
    the equations without the assertions, the initial equations, the events, the modes (name -> list
    of equations), the transitions, the title (the name of the block), the description (the comment
    lines after the title, as one line), the side of each port, the parameters of the dialog."""
    with open(path, encoding='utf-8') as f:
        raw = f.read()
    lines = [strip_comment(s).rstrip() for s in raw.splitlines()]
    text = re.sub(r'\.\.\.[ \t]*\n', ' ', '\n'.join(lines))
    out = {'par': {}, 'unit': {}, 'var': [], 'observe': [], 'event': [], 'eqs': [], 'initial': [], 'modes': {},
           'transitions': [], 'title': '', 'desc': '', 'sides': {}, 'layout': []}

    def blocks(keyword, body=text):
        return [(m.group(1) or '', m.group(2)) for m in re.finditer(
            r'^[ \t]*' + keyword + r'[ \t]*(\([^)\n]*\))?[ \t]*\n(.*?)^[ \t]*end[ \t]*$', body, re.S | re.M)]

    for attr, body in blocks('parameters'):
        if 'private' in attr:
            continue
        for stmt in statements(body):
            m = re.match(r'(\w+)\s*=\s*(.+)$', stmt)
            out['par'][m.group(1)] = eval(to_python(m.group(2)), {'__builtins__': {}, 'array': np.array}, {})
            u = re.match(r"\{.*,\s*'([^']*)'\s*\}$", m.group(2))
            out['unit'][m.group(1)] = u.group(1) if u else None
    for attr, body in blocks('variables'):
        key = 'event' if 'Event' in attr else 'observe' if 'observe' in attr else 'var'
        out[key] += re.findall(r'^\s*(\w+)\s*=', body, re.M)
    chart = text.find('modecharts')
    for attr, body in blocks('equations', text[:chart]):
        body = re.sub(r"assert\s*\((?:'[^']*'|\((?:[^()']|\([^()']*\))*\)|[^()'])*\)", '', body)
        out['initial' if 'Initial' in attr else 'eqs'] += statements(body)
    m = re.search(r'^  events[ \t]*\n(.*?)^  end', text, re.S | re.M)
    out['events'] = ' '.join(m.group(1).split()) if m else ''
    for m in re.finditer(r'\bmode\s+(\w+)\b.*?equations(.*?)\bend\b', text[chart:], re.S):
        out['modes'][m.group(1)] = statements(m.group(2))
    for attr, body in blocks('transitions'):
        out['transitions'] += statements(body)
    for m in re.finditer(r'(\w+)\s*:\s*Side\s*=\s*(\w+)', text):
        out['sides'][m.group(1)] = m.group(2)
    for m in re.finditer(r'UIGroup\(\s*"[^"]*"\s*,([^)]*)\)', text):
        out['layout'] += [s.strip() for s in m.group(1).split(',')]
    m = re.search(r'^component[ \t]+\w+[^\n]*\n%[ \t]*([^\n]*)\n((?:[ \t]*%[^\n]*\n)*)', raw, re.M)
    if m:
        out['title'] = re.sub(r'\s*:\s*[\d.]+\s*$', '', m.group(1)).strip()
        out['desc'] = ' '.join(' '.join(re.sub(r'^[ \t]*%', '', q) for q in m.group(2).splitlines()).split())
    return out


# ================================================================================ the built library
def read_library(path):
    """Blocks of a library written by ssc_build, by component: the name of the block, its ports (how
    many on the left or top, how many on the right or bottom), its description (as one line), its
    parameters (name -> text of the value, unit), the names of its variables with an initial target
    in the dialog and of those that are only observed. A .slx file is a zip archive with the blocks in
    simulink/systems/system_root.xml; in the mask of a block a parameter comes with <name>_unit and
    <name>_conf, a variable with <name>_priority and <name>_specify, the latter not visible for a
    variable with ExternalAccess = observe."""
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read('simulink/systems/system_root.xml'))
    lib = {}
    for blk in root.iter('Block'):
        src = [q.text for q in blk.findall('P') if q.get('Name') == 'SourceFile']
        if not src:
            continue
        mask = list(blk.iter('MaskParameter'))
        val = {q.get('Name'): (q.findtext('Value') or '') for q in mask}
        hidden = {q.get('Name') for q in mask if q.get('Visible') == 'off'}
        names = [k for k in val if k + '_priority' in val]
        pc = blk.find('PortCounts')
        mk = blk.find('Mask')
        lib[src[0]] = {'name': ' '.join(blk.get('Name').split()),
                       'desc': ' '.join((mk.findtext('Description') or '').split()) if mk is not None else '',
                       'ports': (int(pc.get('lconn', 0)), int(pc.get('rconn', 0))) if pc is not None else (0, 0),
                       'par': {k: (v, val.get(k + '_unit')) for k, v in val.items() if k + '_conf' in val},
                       'var': [k for k in names if k + '_specify' not in hidden],
                       'observe': [k for k in names if k + '_specify' in hidden]}
    return lib


def library_differences(ssc, blk):
    """What the dialog of the block has different from the component. A list of lines, empty when they agree."""
    diff = []
    for k, want in ssc['par'].items():
        if k not in blk['par']:
            diff.append('%s: in the file, not in the block' % k)
            continue
        text, unit = blk['par'][k]
        try:
            value = eval(to_python(text), {'__builtins__': {}, 'array': np.array}, {})
        except Exception:
            value = text
        if not np.array_equal(value, want):
            diff.append('%s: %s in the block, %s in the file' % (k, text, want))
        if ssc['unit'][k] is not None and unit != ssc['unit'][k]:
            diff.append('%s: unit %s in the block, %s in the file' % (k, unit, ssc['unit'][k]))
    diff += ['%s: in the block, not in the file' % k for k in blk['par'] if k not in ssc['par']]
    # the event variables are in the dialog like the others; the cells x are not, their number is a parameter
    want = sorted(ssc['var'] + ssc['event'])
    if sorted(blk['var']) != want or blk['observe']:
        diff.append('variables: %s in the block, %s in the file' % (' '.join(sorted(blk['var'] + blk['observe'])),
                                                                    ' '.join(want)))
    return diff


# ================================================================================== exact solution
class ExpSum:
    """y(t) = sum of C_m*exp(l_m*t), real."""

    def __init__(self, C, l):
        self.C = np.asarray(C, complex)
        self.l = np.asarray(l, complex)
        self.D = np.outer(self.C, self.C).ravel()            # y^2 = sum of D_k*exp(mu_k*t)
        self.mu = np.add.outer(self.l, self.l).ravel()

    def __call__(self, t):
        return np.real(np.exp(np.multiply.outer(t, self.l)) @ self.C)

    @staticmethod
    def _integral(C, l, t):
        z = np.abs(l) < 1e-9
        g = np.where(z, 1.0, l)
        return np.real(np.where(z, np.multiply.outer(t, np.ones(len(l))), np.expm1(np.multiply.outer(t, g))/g) @ C)

    def integral(self, t):
        return self._integral(self.C, self.l, t)

    def square_integral(self, t):
        return self._integral(self.D, self.mu, t)

    def cells(self, t, p, x0):
        """Heating of each cell at the times t (last axis: the cells), from x0 at t = 0."""
        t = np.asarray(t, float)
        r = 1/p['tau']
        e = np.exp(-np.multiply.outer(t, r))
        s = sum(D*(np.exp(np.multiply.outer(t, mu))[..., None] - e)/(mu + r) for D, mu in zip(self.D, self.mu))
        return x0*e + p['a']*r/p['In']**2*np.real(s)


def current(Epk, Vdc, R, L, th, i0, U=0.0):
    """Current of the circuit from t = 0, where it is i0: L*di/dt = Epk*sin(w0*t + th) + Vdc - U - R*i."""
    c = Epk/(R + 1j*W0*L)*np.exp(1j*th)/2j
    C = [c, np.conj(c), (Vdc - U)/R]
    return ExpSum(C + [i0 - np.real(sum(C))], [1j*W0, -1j*W0, 0.0, -R/L])


def root(f, a, b):
    """Zero of f between a and b, where it changes sign (bisection)."""
    neg = f(a) < 0
    for _ in range(70):
        c = 0.5*(a + b)
        if (f(c) < 0) == neg:
            a = c
        else:
            b = c
    return 0.5*(a + b)


def solve(p, E, Ip, th, tmax, pf=0.15, I0=0.0, Vf=0.0, Rf=0.0):
    """The circuit with source E [V RMS], impedance E/Ip of power factor pf, closed at t = 0 at the
    angle th [deg]. Vf, Rf: threshold and slope of a diode in series, which carries the first pulse.
    Returns what happens until the end of the arc, or until tmax when the fuse does not melt."""
    Z = E/Ip
    R = pf*Z + Rf
    L = math.sqrt(1 - pf*pf)*Z/W0
    Epk = math.sqrt(2)*E
    th = math.radians(th)
    x0 = p['a']*(I0/p['In'])**2
    e = current(Epk, -Vf, R + p['R'], L, th, 0.0)
    t = np.linspace(0, tmax, int(round(tmax/2e-5)) + 1)
    i = e(t)
    w = e.cells(t, p, x0).sum(-1)
    k = int(np.argmax(w >= 1)) if (w >= 1).any() else len(t) - 1
    tm = root(lambda q: e.cells(q, p, x0).sum() - 1, t[k - 1], t[k]) if w[k] >= 1 else tmax
    # start of the last pulse: the last time the current went above 10 % of In
    Ith = 0.1*p['In']
    up = np.nonzero((np.abs(i[1:k]) > Ith) & ((np.abs(i[:k - 1]) <= Ith) | (i[1:k]*i[:k - 1] < 0)))[0]
    j = up[-1]
    s = np.sign(i[j + 1])
    t0 = root(lambda q: s*e(q) - Ith, t[j], t[j + 1])
    d = dict(tm=tm, im=float(e(tm)), Wpulse=e.square_integral(tm) - e.square_integral(t0), w=e.cells(tm, p, x0).sum(),
             npulse=len(up))
    d['ipk'] = max(np.abs(i[:k]).max(), abs(d['im']))
    if w[k] < 1:
        return d
    s = np.sign(d['im'])
    g = current(Epk, -Vf, R + p['R_arc'], L, th + W0*tm, d['im'], s*p['U_arc'])
    t = np.linspace(0, 0.03, 6001)
    out = s*g(t) <= 0
    if not out.any():
        return d
    k = int(np.argmax(out))
    ta = root(lambda q: s*g(q), t[k - 1], t[k])
    d['ipk'] = max(d['ipk'], np.abs(g(t[:k])).max())
    d.update(tc=tm + ta, Warc=float(g.square_integral(ta)), Wpre=float(e.square_integral(tm)),
             vpk=p['U_arc'] + p['R_arc']*np.abs(g(t[:k])).max())
    d['E_arc'] = float(p['U_arc']*s*g.integral(ta) + p['R_arc']*d['Warc'])
    d['Wpulse'] += d['Warc']
    d['Wtot'] = d['Wpre'] + d['Warc']
    # energy: from the source, into the resistances
    c = np.linspace(0, 1, 20001)
    simpson = np.ones(20001)
    simpson[1:-1:2] = 4
    simpson[2:-1:2] = 2
    q1, q2 = c*tm, c*ta
    d['balance'] = (tm*simpson @ ((Epk*np.sin(W0*q1 + th) - Vf)*e(q1)) + ta*simpson
                    @ ((Epk*np.sin(W0*(tm + q2) + th) - Vf)*g(q2)))/60000 - R*d['Wtot'] - p['R']*d['Wpre'] - d['E_arc']
    return d


def melting_current(p, t):
    """Constant current that melts the cold fuse after the time t: the time-current curve of the block."""
    return p['In']/np.sqrt((1 - np.exp(-np.multiply.outer(t, 1/p['tau']))) @ p['a'])


def guide_method(E, Ip, pf=0.15):
    """Short circuit closed at the zero of the voltage, without the resistance of the fuse: the fuse melts when
    the RMS value of the current from the start of the fault meets the time-current curve of the datasheet.
    Returns the melting time, the current and the I2t at that instant."""
    Z = E/Ip
    e = current(math.sqrt(2)*E, 0.0, pf*Z, math.sqrt(1 - pf*pf)*Z/W0, 0.0, 0.0)

    def excess(t):
        return e.square_integral(t) - math.exp(np.interp(math.log(t), np.log(DS_T), np.log(DS_I)))**2*t

    t = np.arange(1e-4, 0.02, 2e-5)
    k = next(j for j in range(len(t)) if excess(t[j]) >= 0)
    tm = root(excess, t[k - 1], t[k])
    return tm, float(e(tm)), float(e.square_integral(tm))


def clearing_test(p, E, Ic, step=5):
    """Largest total I2t of the clearing test of the datasheet, with its case."""
    best = None
    for Ip in [k*p['In'] for k in (30, 40, 50) if k*p['In'] < Ic] + [Ic]:
        for th in range(0, 91, step):
            d = solve(p, E, Ip, th, 0.012)
            if best is None or d['Wtot'] > best['Wtot']:
                best = dict(d, Ip=Ip, th=th)
    return best


# ======================================================================= fixed step, backward Euler
def fixed_step(p, arc_law, E, Ip, th, tmax, h, pf=0.15, I0=0.0):
    """The block in the circuit with backward Euler, as the Simscape local solver: a transition is taken at
    the end of the step in which its condition becomes true. The arc is solved in closed form and the law
    written in the file is evaluated on the result."""
    Z = E/Ip
    R, L, Epk, th = pf*Z, math.sqrt(1 - pf*pf)*Z/W0, math.sqrt(2)*E, math.radians(th)
    q, Ith = h/p['tau'], 0.1*p['In']
    x, i, i2t, i2t_0, Wa, Ea = p['a']*(I0/p['In'])**2, 0.0, 0.0, 0.0, 0.0, 0.0
    mode, tm, tc, vpk, worst = 0, None, None, 0.0, 0.0
    for k in range(1, int(round(tmax/h)) + 1):
        z, y, i_old = L/h + R, Epk*math.sin(W0*k*h + th) + L*i/h, i
        if mode == 0:
            i = y/(z + p['R'])
            v, ia = p['R']*i, 0.0
        else:
            v = y/(1 + z*p['Goff'])                       # no arc: only the leakage
            ia = 0.0
            if mode == 1 and abs(v) > p['U_arc']:
                s = math.copysign(1.0, v)
                v = (y + z*s*p['U_arc']/p['R_arc'])/(1 + z*(p['Goff'] + 1/p['R_arc']))
                ia = (v - s*p['U_arc'])/p['R_arc']
            if mode == 1:
                worst = max(worst, abs(arc_law(v) - ia))
            i = p['Goff']*v + ia
        x = (x + q*p['a']*(i/p['In'])**2)/(1 + q)
        i2t += h*i*i
        Wa += h*ia*ia
        Ea += h*v*ia
        vpk = max(vpk, abs(v))
        if (i > Ith and i_old <= Ith) or (i < -Ith and i_old >= -Ith):
            i2t_0 = i2t
        if mode == 0 and x.sum() >= 1:
            mode, tm, im = 1, k*h, i
        elif mode == 1 and abs(i) < p['Goff']*p['U_arc']:
            mode, tc = 2, k*h
    return dict(tm=tm, im=im, tc=tc, Wpulse=i2t - i2t_0, Warc=Wa, E_arc=Ea, vpk=vpk, worst=worst, mode=mode)


# ============================================================================================ main
def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else HERE
    ssc = read_ssc(os.path.join(folder, 'fuse.ssc'))
    p = ssc['par']
    print('check_fuse: fuse.ssc')

    print('A. structure')
    chk_true('equations of the element, of the pulses and of the arc', ssc['eqs'] == [
        'v == p.v - n.v', 'tau.*x.der == a*(i/In)^2 - x', 'w == sum(x)', 'der(i2t) == i*i',
        'der(i2t_a) == i_arc*i_arc', 'der(E_arc) == p_arc',
        "M == [st; i/{1, 'A'}; v/{1, 'V'}; w; (i2t - i2t_0)/{1, 'A^2*s'}; i2t_a/{1, 'A^2*s'}; E_arc/{1, 'J'}]"])
    chk_true('initial heating: steady state with the current I0', ssc['initial'] == ['x == a*(I0/In)^2'])
    chk_true('the count of M(5) starts again at each pulse, in both directions',
             ssc['events'] == 'when edge(i > Ip) i2t_0 = i2t; elsewhen edge(i < -Ip) i2t_0 = i2t; end')
    law = "i_arc == (max(v - U_arc, {0, 'V'}) + min(v + U_arc, {0, 'V'}))/R_arc"
    zero = "i_arc == {0, 'A'}"
    chk_true('modes INTACT, ARCING, OPEN with their equations', ssc['modes'] == {
        'INTACT': ['v == R*i', zero, 'st == 0'], 'ARCING': ['i == Goff*v + i_arc', law, 'st == 1'],
        'OPEN': ['i == Goff*v', zero, 'st == 2']})
    chk_true('transitions: melting at w = 1, then open when the arc has no current; no way back',
             ssc['transitions'] == ['INTACT -> ARCING : w >= 1', 'ARCING -> OPEN : abs(i) < Goff*U_arc'])
    chk_true('the dialog lists every parameter once', sorted(ssc['layout']) == sorted(p))
    solved = (['i', 'v', 'i_arc', 'w', 'st', 'i2t', 'i2t_a', 'E_arc'], ['x'], ['i2t_0'])
    chk_true('every variable is in the list of the ones this script solves',
             (ssc['var'], ssc['observe'], ssc['event']) == solved)
    code = compile(to_python(law.split('==')[1]), 'fuse.ssc', 'eval')
    num = {k: float(p[k]) for k in ('U_arc', 'R_arc')}

    def arc_law(v):
        return eval(code, {'__builtins__': {}, 'max': max, 'min': min}, dict(num, v=v))

    vv = np.linspace(0, 2*p['U_arc'], 401)
    ii = np.array([arc_law(v) for v in vv])
    chk_true('arc: no current inside +-U_arc, slope 1/R_arc outside, odd, passive',
             np.allclose(ii, np.maximum(vv - p['U_arc'], 0)/p['R_arc']) and (ii*vv >= 0).all()
             and all(arc_law(-v) == -arc_law(v) for v in vv))

    print('B. melting, against the datasheet')
    err = 100*(melting_current(p, DS_T)/DS_I - 1)
    slow = DS_T > 0.0399
    chk('time-current curve from 40 ms to 1000 s: largest error of the current [%]', np.abs(err[slow]).max(), 0, 2)
    chk('pre-arcing I2t of a short pulse, In^2/sum(a/tau) [A^2*s]', p['In']**2/(p['a']/p['tau']).sum(), DS['pre'],
        0.02*DS['pre'])
    print('  constant current that melts the fuse in less than 40 ms, error of the current:')
    print('    ' + ', '.join('%g ms %+.0f %%' % (1e3*t, q) for t, q in zip(DS_T[~slow], err[~slow])))
    chk_true('never before the curve, and not more than 30 % after it', err[~slow].min() > -1 and err[~slow].max() < 30)
    print('  short circuits closed at the zero of the voltage: melting time, current and pre-arcing I2t')
    dev = []
    for Ip in np.geomspace(0.8*DS_I[DS_T == 1e-2][0], DS['Ic'], 9):
        d = solve(p, DS['E'], Ip, 0, 0.02)
        tm, im, W = guide_method(DS['E'], Ip)
        dev.append((d['im']/im - 1, d['Wpre']/W - 1))
        print('    %6.1f kA   method of the guides %.2f ms %.1f kA %.2e   block %.2f ms %.1f kA %.2e A^2*s'
              % (Ip/1e3, 1e3*tm, im/1e3, W, 1e3*d['tm'], d['im']/1e3, d['Wpre']))
    dev = 100*np.abs(np.array(dev)).max(0)
    chk('largest difference of the current at the melting [%]', dev[0], 0, 3)
    chk('largest difference of the pre-arcing I2t [%]', dev[1], 0, 6)
    print('  peak let-through current: the datasheet gives the largest value over the closing angles')
    cut = [100*(max(solve(p, DS['E'], Ip, th, 0.02)['ipk'] for th in range(0, 180, 10))/ip - 1) for Ip, ip in DS_CUT]
    print('    ' + ', '.join('%g kA %+.1f %%' % (Ip/1e3, q) for Ip, q in zip(DS_CUT[:, 0], cut)))
    chk_true('not above the curve, and not more than 10 % below it', max(cut) < 1 and min(cut) > -10)
    chk('resistance: power loss at In [W]', p['R']*p['In']**2, DS['P'], 1)
    print('  smallest melting current %.0f A (%.2f In); heating at In in steady state w = %.3f'
          % (p['In']/math.sqrt(p['a'].sum()), 1/math.sqrt(p['a'].sum()), p['a'].sum()))

    print('C. arc: clearing test of the datasheet, power factor 0.15, 30 In to 100 kA, 0 to 90 degrees')
    c = clearing_test(p, DS['E'], DS['Ic'])
    print('  worst case: %.0f kA, closed at %d degrees: melts after %.3f ms at %.1f kA, open after %.2f ms'
          % (c['Ip']/1e3, c['th'], c['tm']*1e3, abs(c['im'])/1e3, c['tc']*1e3))
    print('  pre-arcing %.3g, arc %.3g, total %.4g A^2*s; energy of the arc %.0f kJ'
          % (c['Wpre'], c['Warc'], c['Wtot'], c['E_arc']/1e3))
    chk('total I2t at 1250 V [A^2*s]', c['Wtot'], DS['tot'], 0.01*DS['tot'])
    chk_true('voltage on the fuse %.0f V, below the peak arc voltage of the datasheet, %.0f V'
             % (c['vpk'], DS_ARC[-1, 1]), c['vpk'] < DS_ARC[-1, 1])
    chk('energy balance: source - resistances - arc, over the arc', c['balance']/c['E_arc'], 0, 1e-6)
    for E, UL, K in DS_ARC:
        d = clearing_test(dict(p, U_arc=0.85*UL), E, DS['Ic'], step=10)
        chk('U_arc = 0.85 times the peak of the datasheet: total I2t at %.0f V' % E, d['Wtot']/(K*DS['tot']), 1.1, 0.15)

    print('D. fixed step, backward Euler, against the exact solution (%.0f kA at %d degrees)' % (c['Ip']/1e3, c['th']))
    for h, tol in ((1e-6, 2e-3), (1e-5, 1.5e-2), (5e-5, 8e-2)):
        f = fixed_step(p, arc_law, DS['E'], c['Ip'], c['th'], 0.012, h)
        dev = [f['Wpulse']/c['Wpulse'] - 1, f['E_arc']/c['E_arc'] - 1, abs(f['im']/c['im']) - 1]
        chk('step %g us: error of I2t %+.2f %%, arc energy %+.2f %%, current at melting %+.2f %%'
            % ((h*1e6,) + tuple(100*q for q in dev)), max(abs(q) for q in dev), 0, tol)
        chk_true('step %g us: melts and opens within two steps of the exact instants; the arc is on its law' % (h*1e6),
                 abs(f['tm'] - c['tm']) <= 2*h and abs(f['tc'] - c['tc']) <= 2*h + tol*c['tc'] and f['mode'] == 2
                 and f['worst'] < 1e-3)

    print('E. reference values of test_fuse.m (exact solution)')
    ref = {}
    cases = {'short': dict(Ip=100e3, th=40, tmax=0.01), 'hot': dict(Ip=100e3, th=40, tmax=0.01, I0=1800.0),
             'diode': dict(Ip=100e3, th=40, tmax=0.01, Vf=1.0, Rf=0.2e-3), 'slow': dict(Ip=20.5e3, th=80, tmax=0.1)}
    for name, kw in cases.items():
        d = solve(p, 1250.0, **kw)
        ref[name] = {k: abs(d[k]) for k in ('tm', 'im', 'tc', 'Wpulse', 'Warc', 'E_arc', 'vpk')}
        if name == 'slow':
            chk_true('slow: melts in the third half-wave', d['npulse'] == 3)
    d = solve(p, 1250.0, 1800.0, math.degrees(math.acos(0.15)), 0.1)
    ref['rated'] = {'w': d['w'], 'Wpulse': d['Wpulse']}
    ref['curve'] = {'t%d' % (k + 1): root(lambda t: I - melting_current(p, t), 1e-5, 1e3)
                    for k, I in enumerate((44.9e3, 22.3e3, 16.2e3, 6.36e3))}
    path = os.path.join(folder, 'test_fuse.m')
    test = open(path, encoding='utf-8').read() if os.path.exists(path) else ''
    for name, r in ref.items():
        print('    ref.%-5s = struct(%s);' % (name, ', '.join("'%s', %.8g" % kv for kv in r.items())))
        m = re.search(r'ref\.%s\s*=\s*struct\((.*?)\);' % name, test, re.S)
        got = dict((k, float(v)) for k, v in re.findall(r"'(\w+)',\s*([-\d.e+]+)", m.group(1))) if m else {}
        chk_true('test_fuse.m has the values of the case %s' % name,
                 got.keys() == r.keys() and all(abs(got[k] - r[k]) <= 1e-6*abs(r[k]) for k in r))

    print('F. library ../fuse_lib.slx')
    path = os.path.join(folder, '..', 'fuse_lib.slx')
    if chk_true('the library is there (ssc_build fuse, in MATLAB, writes it)', os.path.exists(path)):
        lib = read_library(path)
        blk = lib.get('fuse.fuse', {'name': '', 'desc': '', 'ports': (0, 0), 'par': {}, 'var': [], 'observe': []})
        chk_true('one block, %s' % ssc['title'], sorted(lib) == ['fuse.fuse'] and blk['name'] == ssc['title'])
        side = list(ssc['sides'].values())
        chk_true('ports: p on the left, M on top, n on the right', blk['ports'] == (
            side.count('left') + side.count('top'), side.count('right') + side.count('bottom')))
        chk_true('description: the header of the file', blk['desc'] == ssc['desc'])
        diff = library_differences(ssc, blk)
        chk_true('%d parameters with defaults and units, %d variables' % (len(p), len(ssc['var'] + ssc['event'])),
                 not diff)
        for q in diff:
            print('      ' + q)

    print('%d checks, %d failed' % (nchk, nfail))
    print('ALL CHECKS PASSED' if nfail == 0 else 'SOME CHECKS FAILED')
    return 1 if nfail else 0


if __name__ == '__main__':
    sys.exit(main())
