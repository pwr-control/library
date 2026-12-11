#!/usr/bin/env python3
"""Checks of sscb.sscb (solid-state circuit breaker with a MOV that can open) on its test bench.

Pure Python (numpy only, no Simscape). The laws of the breaker are not retyped: sscb.ssc is read,
its parameters, private parameters and the two curves of its modes, i_mov(v) of the mode OPEN and
i_ov(v) of the mode FAILED, are translated to Python expressions and evaluated as they are written,
and the equations of the three modes and the transitions are compared with the ones this script
integrates. The bench is the circuit of
bench.ssc with the commands of sequence.ssc (their defaults are read from the two files); the
clamp that stands for a neighbour that breaks down is clamp.ssc and the MOV of the protections is
mov.ssc:

        +------+----------- L --[ SSCB ]-- R ---+--------+
        |      |                                |        |
        D1     D2                               S3       S4
        |      |                                |        +--- X
        S1     S2                               D3       Ltun
        |      |                                |        |
        I1     E2                               |        Rload
        |      |                                |        |
        +------+----------- N ------------------+--------+

  A. structure of sscb.ssc: the modes, their equations and the transitions are the expected ones,
     the dialog lists every parameter, the breaker is passive;
  B. V-I curve of the MOV: the four segments go through the points of the power law, the curve is
     odd, increasing and convex, and it does not conduct at the nominal voltage;
  C. normal sequence of the bench: the current of I1 goes through the closed breaker (and three
     quarters of it would go into E2 without D2), the opening at t5 against the closed forms of an
     RL circuit on the segments of the MOV (current, crest, clearing time, energy), the reverse
     voltage on D3, the energy balance;
  D. failure, the MOV opens: at the opening (E_max = 0) and in the middle of it (E_max = 5 kJ),
     against the closed forms; the breaker stays open when it is commanded closed again; with a
     clamp between R and N, which stands for whatever breaks down next to the breaker, the current
     moves there and the breaker voltage stops at the level of that clamp; with the two protections
     of mov.ssc, a backup MOV across the breaker and a MOV with its diode across the load (N - X),
     which must stay out of a normal opening;
  E. the block alone on a DC source with a resistor and a reactor, command from outside: opening,
     closing again, failure, reversed source, against the closed forms;
  F. the runs of the bench with a fixed step and backward Euler, as the Simscape local solver
     takes them;
  G. the reference values of the cases that test_sscb.m runs in Simscape (the closed forms);
  H. the library ../sscb_lib.slx is the one that ssc_build writes from these files: one block for
     each component, with its name, its ports, its parameters with their defaults and units, its
     variables. After a change to one of them the check fails until the library is built again
     (ssc_build sscb in the folder above, in MATLAB).

Run:  python3 check_sscb.py [folder of the .ssc files] [--figures DIR]
With --figures the waveforms of the normal and of the failed opening are written to DIR as tables
(time in ms from t5, voltages in V, current in A, energy in J). The output of a run without
arguments is kept in check_sscb_output.txt.

Integration: modified nodal analysis of the bench, backward Euler. Every nonlinear element is
piecewise linear (a sum of terms g*max(+-v - Vth, 0)), so each step is solved exactly by iterating
on the set of active terms. The transitions of the mode chart are taken at the end of the step in
which their condition becomes true, as Simscape does with a fixed step. The reference runs use a
step of 0.1 us from t5 until the current is zero and 2 us elsewhere.
"""
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
nfail = 0
nchk = 0


def chk(label, got, expected, tol):
    """One line per check; tol is absolute."""
    global nfail, nchk
    nchk += 1
    ok = abs(got - expected) <= tol          # False for NaN
    if not ok:
        nfail += 1
    print('  %-58s got %12.7g, expected %12.7g (+- %.3g)  %s'
          % (label, got, expected, tol, 'OK' if ok else 'FAIL'))
    return ok


def chk_true(label, cond):
    global nfail, nchk
    nchk += 1
    if not cond:
        nfail += 1
    print('  %-58s %s' % (label, 'OK' if cond else 'FAIL'))
    return cond


# ====================================================================================== .ssc files
def strip_comment(line):
    k = line.find('%')
    return line if k < 0 else line[:k]


def to_python(expr):
    """Simscape expression -> Python expression (values in SI units)."""
    e = re.sub(r"\{\s*([^,{}]+?)\s*,\s*'[^']*'\s*\}", r'(\1)', expr)     # {value, 'unit'} -> (value)
    e = e.replace('^', '**').replace('&&', ' and ').replace('||', ' or ')
    e = e.replace('simscape.enum.onoff.on', 'True').replace('simscape.enum.onoff.off', 'False')
    return e.strip()


def read_ssc(path):
    """Sections of a .ssc file: public parameters (name -> value, name -> unit), private parameters
    and intermediates (name -> expression), the names of the variables, the equations of each mode of
    a mode chart (name -> list), the title (the name of the block), the side of each port, the whole
    text without comments."""
    with open(path, encoding='utf-8') as f:
        raw = f.read()
    lines = [strip_comment(s).rstrip() for s in raw.splitlines()]
    # join the lines that end with "..."
    joined = []
    buf = ''
    for s in lines:
        if s.rstrip().endswith('...'):
            buf += s.rstrip()[:-3] + ' '
        else:
            joined.append(buf + s)
            buf = ''
    text = '\n'.join(joined)
    out = {'text': text, 'par': {}, 'unit': {}, 'private': {}, 'inter': {}, 'var': [], 'layout': [],
           'modes': {}, 'title': '', 'sides': {}}

    def blocks(keyword):
        res = []
        for m in re.finditer(r'^[ \t]*' + keyword + r'[ \t]*(\([^)\n]*\))?[ \t]*\n(.*?)^[ \t]*end[ \t]*$', text,
                             re.S | re.M):
            res.append((m.group(1) or '', m.group(2)))
        return res

    for attr, body in blocks('parameters'):
        for stmt in body.split(';'):
            m = re.match(r'\s*(\w+)\s*=\s*(.+)$', stmt.strip(), re.S)
            if not m:
                continue
            if 'private' in attr:
                out['private'][m.group(1)] = to_python(m.group(2))
            else:
                out['par'][m.group(1)] = eval(to_python(m.group(2)), {'__builtins__': {}}, {})
                u = re.match(r"\{.*,\s*'([^']*)'\s*\}$", m.group(2).strip(), re.S)
                out['unit'][m.group(1)] = u.group(1) if u else None
    for attr, body in blocks('variables'):
        if 'private' not in attr:
            out['var'] += re.findall(r'^\s*(\w+)\s*=', body, re.M)
    for attr, body in blocks('intermediates'):
        for stmt in body.split(';'):
            m = re.match(r'\s*(\w+)\s*=\s*(.+)$', stmt.strip(), re.S)
            if m:
                out['inter'][m.group(1)] = to_python(' '.join(m.group(2).split()))
    for m in re.finditer(r'\bmode\s+(\w+)\b.*?equations(.*?)\bend\b', text, re.S):
        out['modes'][m.group(1)] = [' '.join(q.split()) for q in m.group(2).split(';') if q.strip()]
    m = re.search(r'UILayout\s*=\s*\[(.*?)\]', text, re.S)
    if m:
        for g in re.finditer(r'UIGroup\(\s*"[^"]*"\s*,([^)]*)\)', m.group(1)):
            out['layout'] += [s.strip() for s in g.group(1).split(',') if s.strip()]
    # from the comments: the title (first comment line, without the scale of the icon ": 1.5") and the
    # side of each port ("% label:side"; without it inputs and nodes are on the left, outputs on the right)
    m = re.search(r'^component[ \t]+\w+[^\n]*\n%[ \t]*([^\n]*)', raw, re.M)
    if m:
        out['title'] = re.sub(r'\s*:\s*[\d.]+\s*$', '', m.group(1)).strip()
    for m in re.finditer(r'^[ \t]*(nodes|inputs|outputs)[ \t]*(?:\([^)\n]*\))?[ \t]*\n(.*?)^[ \t]*end[ \t]*$', raw,
                         re.S | re.M):
        for line in m.group(2).splitlines():
            d = re.match(r'\s*(\w+)\s*=[^%]*;\s*(?:%\s*(.*))?$', line)
            if d:
                a = re.search(r':\s*(left|right|top|bottom)\s*$', d.group(2) or '')
                out['sides'][d.group(1)] = a.group(1) if a else ('right' if m.group(1) == 'outputs' else 'left')
    return out


# ================================================================================ the built library
def read_library(path):
    """Blocks of a library written by ssc_build, by component (sscb.<name>): the name of the block, its
    ports (how many on the left or top, how many on the right or bottom), its parameters (name ->
    text of the value, unit) and the names of its variables. A .slx file is a zip archive with the
    blocks in simulink/systems/system_root.xml; in the mask of a block a parameter comes with
    <name>_unit and <name>_conf, a variable with <name>_priority."""
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read('simulink/systems/system_root.xml'))
    lib = {}
    for blk in root.iter('Block'):
        src = [q.text for q in blk.findall('P') if q.get('Name') == 'SourceFile']
        if not src:
            continue
        val = {q.get('Name'): (q.findtext('Value') or '') for q in blk.iter('MaskParameter')}
        pc = blk.find('PortCounts')
        lib[src[0]] = {'name': ' '.join(blk.get('Name').split()),
                       'ports': (int(pc.get('lconn', 0)), int(pc.get('rconn', 0))) if pc is not None else (0, 0),
                       'par': {k: (v, val.get(k + '_unit')) for k, v in val.items() if k + '_conf' in val},
                       'var': [k for k in val if k + '_priority' in val]}
    return lib


def library_differences(ssc, blk):
    """What the dialog of a block of the library has different from its component: parameters (names,
    defaults, units) and variables (names). A list of lines, empty when they agree."""
    diff = []
    for k, want in ssc['par'].items():
        if k not in blk['par']:
            diff.append('%s: in the file, not in the block' % k)
            continue
        text, unit = blk['par'][k]
        try:
            value = eval(to_python(text), {'__builtins__': {}}, {})
        except Exception:
            value = text
        if value != want:
            diff.append('%s: %s in the block, %s in the file'
                        % (k, text, ('on' if want else 'off') if isinstance(want, bool) else want))
        if ssc['unit'][k] is not None and unit != ssc['unit'][k]:
            diff.append('%s: unit %s in the block, %s in the file' % (k, unit, ssc['unit'][k]))
    diff += ['%s: in the block, not in the file' % k for k in blk['par'] if k not in ssc['par']]
    if sorted(blk['var']) != sorted(ssc['var']):
        diff.append('variables: %s in the block, %s in the file' % (' '.join(sorted(blk['var'])) or 'none',
                                                                    ' '.join(sorted(ssc['var'])) or 'none'))
    return diff


class Curve:
    """A V-I curve given by its corners (voltage, current), the last segment open."""

    def v_mov(self, i):
        """Voltage of the MOV at the current i > 0 (inverse of the curve)."""
        c = self.corners
        for k in range(len(c) - 1):
            if i <= c[k + 1][1] or k == len(c) - 2:
                return c[k][0] + (i - c[k][1])*(c[k + 1][0] - c[k][0])/(c[k + 1][1] - c[k][1])

    def segments(self):
        """Segments of the MOV as v = a + r*i between the currents i_lo and i_hi (top one open)."""
        c = self.corners
        seg = []
        for k in range(len(c) - 1):
            r = (c[k + 1][0] - c[k][0])/(c[k + 1][1] - c[k][1])
            seg.append({'i_lo': c[k][1], 'i_hi': c[k + 1][1] if k < len(c) - 2 else math.inf,
                        'r': r, 'a': c[k][0] - r*c[k][1]})
        return seg


class Mov(Curve):
    """Curve of mov.ssc evaluated as it is written in the file."""

    def __init__(self, ssc, **par):
        self.p = dict(ssc['par'])
        for k, v in par.items():
            assert k in self.p, 'mov.ssc has no parameter %s' % k
            self.p[k] = v
        env = dict(self.p)
        for name, expr in ssc['private'].items():
            env[name] = eval(expr, {'__builtins__': {}}, dict(env))
        self.env = env
        self._ifwd = compile(ssc['inter']['i_fwd'], 'i_fwd', 'eval')
        self._irev = compile(ssc['inter']['i_rev'], 'i_rev', 'eval')
        e = env
        V, I = self.p['Vref'], self.p['Iref']
        self.terms = [(e['ga'], e['V0']), (e['gb'] - e['ga'], e['V1']), (e['gc'] - e['gb'], e['V2']),
                      (e['gd'] - e['gc'], V)]
        self.corners = [(e['V0'], 0.0), (e['V1'], 0.01*I), (e['V2'], 0.1*I), (V, I), (V + 9*I/e['gd'], 10*I)]

    def i_fwd(self, v):
        return eval(self._ifwd, {'__builtins__': {}, 'max': max, 'min': min}, dict(self.env, v=v))

    def i_rev(self, v):
        return eval(self._irev, {'__builtins__': {}, 'max': max, 'min': min}, dict(self.env, v=v))

    def i(self, v):
        """Current of the curve as the equations of the file take it (without the leakage)."""
        return self.i_fwd(v) + (0.0 if self.p['series_diode'] else self.i_rev(v))


class Breaker(Curve):
    """Laws of sscb.ssc evaluated as they are written in the file."""

    def __init__(self, ssc, **par):
        self.ssc = ssc
        self.p = dict(ssc['par'])
        for k, v in par.items():
            assert k in self.p, 'sscb.ssc has no parameter %s' % k
            self.p[k] = v
        env = dict(self.p)
        for name, expr in ssc['private'].items():
            env[name] = eval(expr, {'__builtins__': {}}, dict(env))
        self.env = env
        # the two curves, as the modes OPEN and FAILED write them
        self.curve_txt = {'i_mov': self.rhs(ssc, 'OPEN', 'i_mov'), 'i_ov': self.rhs(ssc, 'FAILED', 'i_ov')}
        self._imov = compile(to_python(self.curve_txt['i_mov']), 'i_mov', 'eval')
        self._iov = compile(to_python(self.curve_txt['i_ov']), 'i_ov', 'eval')
        e = env
        # the same curve as a list of terms g*max(v - Vth, 0) (and the mirrored ones), for the solver
        self.mov_terms = [(e['ga'], e['V0']), (e['gb'] - e['ga'], e['V1']), (e['gc'] - e['gb'], e['V2']),
                          (e['gd'] - e['gc'], e['Vcl'])]
        self.ov_terms = [(1.0/self.p['R_ov'], e['Vov'])]
        # corners of the curve: (voltage, current)
        I = self.p['Inom']
        self.corners = [(e['V0'], 0.0), (e['V1'], 0.01*I), (e['V2'], 0.1*I), (e['Vcl'], I),
                        (e['Vcl'] + 9*I/e['gd'], 10*I)]

    @staticmethod
    def rhs(ssc, mode, name):
        """Right-hand side of the equation "name == ..." of a mode."""
        eqs = [q for q in ssc['modes'][mode] if q.startswith(name + ' == ')]
        assert len(eqs) == 1, 'sscb.ssc: one equation for %s expected in the mode %s' % (name, mode)
        return eqs[0][len(name) + 4:]

    def i_mov(self, v):
        return eval(self._imov, {'__builtins__': {}, 'max': max, 'min': min}, dict(self.env, v=v))

    def i_ov(self, v):
        return eval(self._iov, {'__builtins__': {}, 'max': max, 'min': min}, dict(self.env, v=v))



# ====================================================================================== the bench
NODES = ['a', 'b', 'L', 'c', 'd', 'R', 'e', 'X', 'f']
GND = len(NODES)                    # index of the return rail N (the reference, dropped from the system)
NX = len(NODES) + 1                 # index of the current of the voltage source E2, after the nodes and N


def idx(name):
    return GND if name == 'N' else NODES.index(name)


class Bench:
    """bench.ssc: sources, S1 ... S4 with their diodes, D1, D2, D3, reactor, load resistor, breaker.

    Options beyond the .ssc: d2 = False replaces D2 by a short (bench without D2); clamp = (Vcl, Rcl,
    Goff) adds between R and N the symmetric clamp of clamp.ssc, as test_sscb.m does on the ports R
    and N; closeagain = t commands the breaker closed again at the time t; mov_lr = a Mov across the
    breaker (ports L and R, symmetric); mov_x = a Mov with its diode from N to X (it conducts when X
    goes below the return rail by more than its curve).
    """

    def __init__(self, bench_ssc, seq_ssc, brk_ssc, d2=True, clamp=None, closeagain=None, mov_lr=None,
                 mov_x=None, **par):
        self.p = dict(seq_ssc['par'])
        self.p.update(bench_ssc['par'])
        for k, v in par.items():
            assert k in self.p, 'bench.ssc has no parameter %s' % k
            self.p[k] = v
        p = self.p
        self.brk = Breaker(brk_ssc, **{k: p[k] for k in brk_ssc['par'] if k in p})
        self.d2 = d2
        self.clamp = clamp
        self.closeagain = closeagain
        self.mov_lr = mov_lr
        self.mov_x = mov_x

    # ---- commands (sequence.ssc)
    def cmd(self, t):
        p = self.p
        s13 = 1.0 if p['t0'] <= t < p['t2'] else 0.0
        s24 = 1.0 if p['t3'] <= t < p['t7'] else 0.0
        g = 1.0 if p['t0'] <= t < p['t5'] else 0.0
        if self.closeagain is not None and t >= self.closeagain:
            g = 1.0
        i1 = p['I1'] if p['t1'] <= t < p['t1e'] else 0.0
        e2 = p['E2'] if p['t4'] <= t < p['t6'] else 0.0
        return s13, s24, g, i1, e2

    def run(self, grid):
        """Integrates on the time grid (increasing instants, the first one is the start)."""
        p = self.p
        b = self.brk
        gd_on = 1.0/p['Rd'] - p['Gleak']
        diodes = [('b', 'a'), ('b', 'L'), ('d', 'c'), ('e', 'R'), ('e', 'N'), ('X', 'R')]   # anode, cathode
        names = ['S1d', 'D1', 'S2d', 'S3d', 'D3', 'S4d']
        if self.d2:
            diodes.append(('d', 'L'))
            names.append('D2')
        # terms g*max(s*(v_i - v_j) - Vth, 0)*s : arrays filled once, the breaker and clamp ones last
        ti, tj, tg, tv, ts, towner = [], [], [], [], [], []
        for k, (an, ca) in enumerate(diodes):
            ti.append(idx(an)); tj.append(idx(ca)); tg.append(gd_on); tv.append(p['Vfd']); ts.append(1.0)
            towner.append(names[k])
        for g_, v_ in b.mov_terms:
            for s_ in (1.0, -1.0):
                ti.append(idx('L')); tj.append(idx('R')); tg.append(g_); tv.append(v_); ts.append(s_)
                towner.append('mov')
        for g_, v_ in b.ov_terms:
            for s_ in (1.0, -1.0):
                ti.append(idx('L')); tj.append(idx('R')); tg.append(g_); tv.append(v_); ts.append(s_)
                towner.append('ov')
        if self.clamp is not None:
            for s_ in (1.0, -1.0):
                ti.append(idx('R')); tj.append(GND); tg.append(1.0/self.clamp[1]); tv.append(self.clamp[0])
                ts.append(s_); towner.append('clamp')
        if self.mov_lr is not None:
            for g_, v_ in self.mov_lr.terms:
                for s_ in (1.0, -1.0):
                    ti.append(idx('L')); tj.append(idx('R')); tg.append(g_); tv.append(v_); ts.append(s_)
                    towner.append('movlr')
        if self.mov_x is not None:                      # only from N to X: the series diode
            for g_, v_ in self.mov_x.terms:
                ti.append(GND); tj.append(idx('X')); tg.append(g_); tv.append(v_); ts.append(1.0)
                towner.append('movx')
        ti = np.array(ti); tj = np.array(tj); tg = np.array(tg); tv = np.array(tv); ts = np.array(ts)
        towner = np.array(towner)
        is_mov = towner == 'mov'
        is_ov = towner == 'ov'
        is_clamp = towner == 'clamp'
        is_mlr = towner == 'movlr'
        is_mx = towner == 'movx'
        nt = len(tg)
        active = np.zeros(nt, dtype=bool)

        # linear conductances that never change: leakage of the diodes, load resistor, reactor leakage
        lin = [(idx(an), idx(ca), p['Gleak']) for an, ca in diodes]
        lin.append((idx('f'), GND, 1.0/p['Rload']))
        lin.append((idx('X'), idx('f'), 1e-9))          # parallel conductance of the Foundation inductor
        if not self.d2:
            lin.append((idx('d'), idx('L'), 1e6))       # D2 replaced by a short
        if self.clamp is not None:
            lin.append((idx('R'), GND, self.clamp[2]))
        if self.mov_lr is not None:
            lin.append((idx('L'), idx('R'), self.mov_lr.p['Goff']))
        if self.mov_x is not None:
            lin.append((GND, idx('X'), self.mov_x.p['Goff']))

        def stamp(A, i, j, g):
            A[i, i] += g
            A[j, j] += g
            A[i, j] -= g
            A[j, i] -= g

        A0 = np.zeros((NX + 1, NX + 1))                  # nodes, reference node, current of E2
        for i, j, g in lin:
            stamp(A0, i, j, g)

        n = len(grid)
        rec = {k: np.zeros(n) for k in ('v', 'i', 'E', 'Eov', 'iL', 'vL', 'vR', 'vD3', 'iE', 'iI', 'Ecl',
                                        'Wsrc', 'Wdis', 'iD2', 'imov', 'iov', 'icl', 'imlr', 'imx', 'Emlr',
                                        'Emx', 'vX')}
        rec['st'] = np.zeros(n, dtype=int)
        rec['t'] = np.array(grid, dtype=float)
        mode = 0                                         # 0 CLOSED, 1 OPEN, 2 FAILED
        if self.cmd(grid[0])[2] <= b.p['Vth']:
            mode = 1                                     # command low at the start: open at t = 0
        iL = 0.0
        E = 0.0
        Eov = 0.0
        Ecl = 0.0
        Emlr = 0.0
        Emx = 0.0
        Wsrc = 0.0
        Wdis = 0.0
        rec['st'][0] = mode
        iN = idx('X'); iF = idx('f'); iLn = idx('L'); iRn = idx('R'); iC = idx('c'); iA = idx('a')
        kE = NX                                          # index of the unknown current of E2
        keep = [k for k in range(NX + 1) if k != GND]
        x = np.zeros(NX + 1)
        for k in range(1, n):
            t = grid[k]
            h = t - grid[k - 1]
            s13, s24, g, i1, e2 = self.cmd(t)
            A = A0.copy()
            rhs = np.zeros(NX + 1)
            gs13 = 1.0/p['Rsw'] if s13 > 0.5 else p['Gleak']
            gs24 = 1.0/p['Rsw'] if s24 > 0.5 else p['Gleak']
            stamp(A, idx('a'), idx('b'), gs13)           # S1
            stamp(A, idx('R'), idx('e'), gs13)           # S3
            stamp(A, idx('c'), idx('d'), gs24)           # S2
            stamp(A, idx('R'), idx('X'), gs24)           # S4
            stamp(A, iLn, iRn, 1.0/b.p['Ron'] if mode == 0 else b.p['Goff'])
            rhs[iA] += i1                                # current source N -> a
            gl = h/p['Ltun']                             # reactor, backward Euler: iL' = iL + gl*(vX - vf)
            stamp(A, iN, iF, gl)
            rhs[iN] -= iL
            rhs[iF] += iL
            # voltage source: v_c = e2, its current iE flows from N to c inside the source
            A[iC, kE] -= 1.0
            A[kE, iC] += 1.0
            rhs[kE] = e2
            allowed = np.ones(nt, dtype=bool)
            allowed[is_mov] = mode == 1
            allowed[is_ov] = mode == 2
            active &= allowed
            for it in range(200):
                Ak = A.copy()
                rk = rhs.copy()
                for m in np.nonzero(active)[0]:
                    stamp(Ak, ti[m], tj[m], tg[m])
                    rk[ti[m]] += tg[m]*ts[m]*tv[m]
                    rk[tj[m]] -= tg[m]*ts[m]*tv[m]
                sol = np.linalg.solve(Ak[np.ix_(keep, keep)], rk[keep])
                x[:] = 0.0
                x[keep] = sol
                new = (ts*(x[ti] - x[tj]) > tv) & allowed
                if np.array_equal(new, active):
                    break
                active = new
            else:
                raise RuntimeError('the set of active terms does not settle at t = %g' % t)
            vb = x[iLn] - x[iRn]
            iterm = tg*(x[ti] - x[tj] - ts*tv)*active    # current of every term, from its node i to j
            imov = float(np.sum(iterm[is_mov]))
            iov = float(np.sum(iterm[is_ov]))
            icl = float(np.sum(iterm[is_clamp]))
            imlr = float(np.sum(iterm[is_mlr]))          # backup MOV, from L to R
            imx = float(np.sum(iterm[is_mx]))            # MOV across the load, from N to X
            ib = (vb/b.p['Ron'] if mode == 0 else b.p['Goff']*vb) + imov + iov
            iL = iL + gl*(x[iN] - x[iF])
            E += h*vb*imov
            Eov += h*vb*iov
            Ecl += h*x[iRn]*icl
            Emlr += h*vb*imlr
            Emx += h*(-x[iN])*imx
            iE = x[kE]
            Wsrc += h*(e2*iE + i1*x[iA])
            # dissipation everywhere but in the reactor: breaker, clamp, resistors, switches, diodes
            pd = vb*ib + x[iRn]*icl + vb*imlr - x[iN]*imx + (x[iF]**2)/p['Rload']
            pd += gs13*(x[idx('a')] - x[idx('b')])**2 + gs13*(x[iRn] - x[idx('e')])**2
            pd += gs24*(x[iC] - x[idx('d')])**2 + gs24*(x[iRn] - x[iN])**2
            vt = x[ti] - x[tj]
            dio = ~(is_mov | is_ov | is_clamp | is_mlr | is_mx)
            pd += float(np.sum((vt*iterm)[dio]))
            for i_, j_, g_ in lin[:len(diodes)]:
                pd += g_*(x[i_] - x[j_])**2
            Wdis += h*pd
            r = rec
            r['v'][k] = vb; r['i'][k] = ib; r['E'][k] = E; r['Eov'][k] = Eov; r['iL'][k] = iL
            r['vL'][k] = x[iLn]; r['vR'][k] = x[iRn]; r['vD3'][k] = x[idx('e')]; r['iE'][k] = iE
            r['iI'][k] = i1; r['Ecl'][k] = Ecl; r['Wsrc'][k] = Wsrc; r['Wdis'][k] = Wdis
            r['imov'][k] = imov; r['iov'][k] = iov; r['icl'][k] = icl
            r['imlr'][k] = imlr; r['imx'][k] = imx; r['Emlr'][k] = Emlr; r['Emx'][k] = Emx; r['vX'][k] = x[iN]
            r['st'][k] = mode
            if self.d2:
                r['iD2'][k] = float(iterm[list(towner).index('D2')]) + p['Gleak']*(x[idx('d')] - x[iLn])
            else:
                r['iD2'][k] = 1e6*(x[idx('d')] - x[iLn])
            # transitions of the mode chart, taken at the end of the step
            if mode == 0:
                if g <= b.p['Vth']:
                    mode = 1
            elif mode == 1:
                if b.p['mov_fail'] and E > b.p['E_max']:
                    mode = 2
                elif g > b.p['Vth']:
                    mode = 0
        rec['WL'] = 0.5*p['Ltun']*rec['iL']**2
        return rec


def grid_ref(p, t_end, fine=(0.0, 3.2e-3), h_fine=1e-7, h=2e-6):
    """Reference grid: step h, and h_fine in the window fine (relative to t5). Every instant of the
    sequence is a grid point."""
    marks = sorted(set([0.0, t_end, p['t5'] + fine[0], p['t5'] + fine[1]]
                       + [p[k] for k in ('t0', 't1', 't1e', 't2', 't3', 't4', 't5', 't6', 't7')]))
    marks = [m for m in marks if 0.0 <= m <= t_end]
    out = [0.0]
    for a, b_ in zip(marks[:-1], marks[1:]):
        step = h_fine if (a >= p['t5'] + fine[0] - 1e-12 and b_ <= p['t5'] + fine[1] + 1e-12) else h
        nstep = max(1, int(round((b_ - a)/step)))
        out += list(a + (b_ - a)*np.arange(1, nstep + 1)/nstep)
    return np.array(out)


def grid_fixed(t_end, h):
    return h*np.arange(0, int(round(t_end/h)) + 1)


def at(rec, key, t):
    return float(np.interp(t, rec['t'], rec[key]))


def t_first(rec, mask):
    k = np.nonzero(mask)[0]
    return float(rec['t'][k[0]]) if len(k) else float('nan')


def t_last(rec, mask):
    k = np.nonzero(mask)[0]
    return float(rec['t'][k[-1]]) if len(k) else float('nan')


# ===================================================================== the block alone (series)
def series_run(brk, Vs, R, L, cmd, grid):
    """Vs - R - L - breaker in series, backward Euler on the time grid. cmd(t) is the command G.
    The law of the open breaker, i = Goff*v + sum of g*(max(v - Vt, 0) + min(v + Vt, 0)), is
    piecewise linear: each step is solved exactly by iterating on the set of active terms."""
    p = brk.p
    n = len(grid)
    rec = {k: np.zeros(n) for k in ('v', 'i', 'E', 'Eov', 'imov', 'iov')}
    rec['st'] = np.zeros(n, dtype=int)
    rec['t'] = np.array(grid, dtype=float)
    mode = 1 if cmd(grid[0]) <= p['Vth'] else 0
    rec['st'][0] = mode
    i = 0.0
    E = 0.0
    Eov = 0.0
    act = (0, 0)                                      # number of active terms for v > 0 and for v < 0
    for k in range(1, n):
        t = grid[k]
        h = t - grid[k - 1]
        z = L/h + R
        imov = 0.0
        iov = 0.0
        if mode == 0:
            i = (Vs + L*i/h)/(z + p['Ron'])
            v = p['Ron']*i
        else:
            terms = brk.mov_terms if mode == 1 else brk.ov_terms
            for _ in range(50):
                gs = p['Goff'] + sum(g for g, _ in terms[:act[0]]) + sum(g for g, _ in terms[:act[1]])
                c = sum(g*vt for g, vt in terms[:act[0]]) - sum(g*vt for g, vt in terms[:act[1]])
                v = (Vs + L*i/h + z*c)/(1.0 + z*gs)
                new = (sum(1 for _, vt in terms if v > vt), sum(1 for _, vt in terms if v < -vt))
                if new == act:
                    break
                act = new
            else:
                raise RuntimeError('the set of active terms does not settle at t = %g' % t)
            inl = sum(g*(max(v - vt, 0.0) + min(v + vt, 0.0)) for g, vt in terms)
            i = p['Goff']*v + inl
            if mode == 1:
                imov = inl
                E += h*v*inl
            else:
                iov = inl
                Eov += h*v*inl
        rec['v'][k] = v; rec['i'][k] = i; rec['E'][k] = E; rec['Eov'][k] = Eov
        rec['imov'][k] = imov; rec['iov'][k] = iov; rec['st'][k] = mode
        g = cmd(t)
        if mode == 0:
            if g <= p['Vth']:
                mode = 1
                act = (0, 0)
        elif mode == 1:
            if p['mov_fail'] and E > p['E_max']:
                mode = 2
                act = (0, 0)
            elif g > p['Vth']:
                mode = 0
    return rec


# ============================================================================== closed forms (RL)
def rl_piece(i0, L, R, U, i_end=None, T=None):
    """L di/dt = -(R i + U) from i0: time to reach i_end (or state after T), with the integrals of i
    and of i^2 over that time. Returns (T, i_T, int_i, int_i2)."""
    tau = L/R
    c = U/R
    if T is None:
        T = tau*math.log((i0 + c)/(i_end + c))
    ex = math.exp(-T/tau)
    iT = (i0 + c)*ex - c
    s1 = (i0 + c)*tau*(1.0 - ex) - c*T
    s2 = (i0 + c)**2*tau/2.0*(1.0 - ex*ex) - 2.0*c*(i0 + c)*tau*(1.0 - ex) + c*c*T
    return T, iT, s1, s2


def opening_closed_form(brk, i0, L, Rser, Useries, E_stop=None):
    """Opening of the healthy breaker from the current i0 on the loop E2 - Rser - L: the current goes
    down the segments of the MOV. Useries = drops in series - E2 (without the MOV). Returns the
    clearing time and the energy in the MOV; with E_stop, the time and the current at which the
    energy reaches E_stop (None if it never does)."""
    seg = brk.segments()
    t = 0.0
    E = 0.0
    i = i0
    for s in reversed(seg):
        if i <= s['i_lo']:
            continue
        R = Rser + s['r']
        U = Useries + s['a']
        T, iT, s1, s2 = rl_piece(i, L, R, U, i_end=s['i_lo'])
        dE = s['a']*s1 + s['r']*s2
        if E_stop is not None and E + dE >= E_stop:
            lo, hi = 0.0, T                           # bisection on the time inside this segment
            for _ in range(200):
                mid = 0.5*(lo + hi)
                _, im, m1, m2 = rl_piece(i, L, R, U, T=mid)
                if E + s['a']*m1 + s['r']*m2 < E_stop:
                    lo = mid
                else:
                    hi = mid
            _, im, m1, m2 = rl_piece(i, L, R, U, T=hi)
            return t + hi, im
        t += T
        E += dE
        i = s['i_lo']
    return (t, E) if E_stop is None else (None, None)


# ============================================================================================ main
def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    figdir = None
    if '--figures' in sys.argv:
        figdir = sys.argv[sys.argv.index('--figures') + 1]
        args = [a for a in args if a != figdir]
    folder = args[0] if args else HERE
    S = read_ssc(os.path.join(folder, 'sscb.ssc'))
    Bn = read_ssc(os.path.join(folder, 'bench.ssc'))
    Sq = read_ssc(os.path.join(folder, 'sequence.ssc'))
    Cl = read_ssc(os.path.join(folder, 'clamp.ssc'))
    Mv = read_ssc(os.path.join(folder, 'mov.ssc'))
    brk = Breaker(S)
    p = brk.p
    e = brk.env
    print('check_sscb: sscb.ssc, bench.ssc, sequence.ssc, clamp.ssc and mov.ssc'
          + ('' if os.path.abspath(folder) == HERE else ' in %s' % folder))

    # ------------------------------------------------------------------------------------------ A
    print('A. structure of sscb.ssc')
    text = S['text']
    flat = re.sub(r'\s+', ' ', text)
    modes = re.findall(r'\bmode\s+(\w+)', text)
    chk_true('three modes: CLOSED, OPEN, FAILED', modes == ['CLOSED', 'OPEN', 'FAILED'])
    # the MOV carries current only in the mode OPEN, the limit of the breaker only in the mode FAILED
    want = {'CLOSED': ['v == Ron*i', "i_mov == {0, 'A'}", "i_ov == {0, 'A'}", 'st == 0'],
            'OPEN': ['i == Goff*v + i_mov', 'i_mov == ' + brk.curve_txt['i_mov'], "i_ov == {0, 'A'}", 'st == 1'],
            'FAILED': ['i == Goff*v + i_ov', "i_mov == {0, 'A'}", 'i_ov == ' + brk.curve_txt['i_ov'], 'st == 2']}
    for mname in modes:
        chk_true('equations of the mode %s' % mname, S['modes'][mname] == want[mname])
    chk_true('the two curves depend only on the voltage v and on parameters',
             all(set(re.findall(r'[A-Za-z_]\w*', brk.curve_txt[k])) <= set(e) | {'v', 'max', 'min', 'V'}
                 for k in brk.curve_txt))
    m = re.search(r'transitions(.*?)\bend\b', text, re.S)
    trans = [' '.join(s.split()) for s in m.group(1).split(';') if s.strip()]
    chk_true('transitions: opening, failure before closing',
             trans == ['CLOSED -> OPEN : G <= Vth',
                       'OPEN -> FAILED : mov_fail == simscape.enum.onoff.on && E > E_max',
                       'OPEN -> CLOSED : G > Vth'])
    chk_true('energies: der(E) == p_mov = v*i_mov, der(E_ov) == p_ov = v*i_ov',
             'der(E) == p_mov;' in flat and 'der(E_ov) == p_ov;' in flat
             and S['inter'].get('p_mov') == 'v*i_mov' and S['inter'].get('p_ov') == 'v*i_ov')
    chk_true("output M == [st; i; v; E; E_ov]",
             "M == [st; i/{1, 'A'}; v/{1, 'V'}; E/{1, 'J'}; E_ov/{1, 'J'}];" in flat)
    chk_true('the dialog lists every parameter once', sorted(S['layout']) == sorted(S['par']))
    chk_true('bench.ssc: the dialog lists every parameter once', sorted(Bn['layout']) == sorted(Bn['par']))
    same = [k for k in S['par'] if k in Bn['par'] and k != 'Vth']
    chk_true('bench.ssc has the parameters of the breaker with the same defaults',
             len(same) == len(S['par']) - 1 and all(S['par'][k] == Bn['par'][k] for k in same))
    chk_true('bench.ssc and sequence.ssc have the same instants and sources',
             all(Sq['par'][k] == Bn['par'][k] for k in Sq['par']))
    cflat = re.sub(r'\s+', ' ', Cl['text'])
    chk_true('clamp.ssc: i == Goff*v + i_cl, der(E) == v*i_cl',
             'i == Goff*v + i_cl;' in cflat and 'der(E) == v*i_cl;' in cflat)
    icl = lambda v: eval(Cl['inter']['i_cl'], {'__builtins__': {}, 'max': max, 'min': min}, dict(Cl['par'], v=v))
    cv, cr = Cl['par']['Vcl'], Cl['par']['Rcl']
    chk_true('clamp.ssc: no current inside +-Vcl, slope Rcl outside, odd',
             icl(0.999*cv) == 0.0 and icl(-0.999*cv) == 0.0 and abs(icl(cv + 1.0) - 1.0/cr) < 1e-9
             and abs(icl(-cv - 1.0) + 1.0/cr) < 1e-9)
    mflat = re.sub(r'\s+', ' ', Mv['text'])
    chk_true('mov.ssc: with the series diode only the curve for v > 0, otherwise both',
             'if series_diode == simscape.enum.onoff.on i == Goff*v + i_fwd; der(E) == v*i_fwd; '
             'else i == Goff*v + i_fwd + i_rev; der(E) == v*(i_fwd + i_rev); end' in mflat)
    vv = np.concatenate([np.linspace(-3*e['Vov'], 3*e['Vov'], 6001), [0.0]])
    chk_true('passive: v*i_mov >= 0 and v*i_ov >= 0 at every voltage',
             all(v*brk.i_mov(v) >= 0 and v*brk.i_ov(v) >= 0 for v in vv))

    # ------------------------------------------------------------------------------------------ B
    print('B. V-I curve of the MOV (Vnom = %g V, Inom = %g A, k_cl = %g, alpha = %g)'
          % (p['Vnom'], p['Inom'], p['k_cl'], p['alpha']))
    Vcl = p['k_cl']*p['Vnom']
    for frac in (1e-2, 1e-1, 1.0, 10.0):
        vpl = Vcl*frac**(1.0/p['alpha'])
        chk('i_mov at the power-law voltage of %g Inom [A]' % frac, brk.i_mov(vpl), frac*p['Inom'],
            1e-9*p['Inom']*max(frac, 1))
    v0 = Vcl*10**(-3.0/p['alpha'])
    chk('no current up to V0 = k_cl*Vnom*10^(-3/alpha) [A]', brk.i_mov(v0), 0.0, 1e-12)
    chk('V0 over the crest', v0/Vcl, 10**(-3.0/p['alpha']), 1e-12)
    chk_true('the MOV does not conduct at the nominal voltage (V0 = %.0f V)' % v0,
             brk.i_mov(p['Vnom']) == 0.0 and v0 > p['Vnom'])
    chk('crest at Inom over Vnom', brk.v_mov(p['Inom'])/p['Vnom'], p['k_cl'], 1e-12)
    vs = np.linspace(0, 1.3*Vcl, 2601)
    im = np.array([brk.i_mov(v) for v in vs])
    chk_true('increasing and convex for v > 0', bool(np.all(np.diff(im) >= -1e-9) and np.all(np.diff(im, 2) >= -1e-6)))
    chk_true('odd: i_mov(-v) = -i_mov(v), i_ov(-v) = -i_ov(v)',
             all(abs(brk.i_mov(-v) + brk.i_mov(v)) < 1e-9 and abs(brk.i_ov(-v) + brk.i_ov(v)) < 1e-6
                 for v in np.linspace(0, 2.5*e['Vov'], 501)))
    # worst distance of the four segments from the power law, between 0.1 % and 1000 % of Inom
    worst = 0.0
    for ii in np.logspace(-3, 1, 400)*p['Inom']:
        worst = max(worst, abs(brk.v_mov(ii)/(Vcl*(ii/p['Inom'])**(1.0/p['alpha'])) - 1.0))
    chk('segments against the power law, worst voltage error', worst, 0.0, 0.03)
    terms = lambda v: sum(g*(max(v - vt, 0.0) + min(v + vt, 0.0)) for g, vt in brk.mov_terms)
    chk_true('the terms given to the solver are the curve of the file',
             all(abs(terms(v) - brk.i_mov(v)) <= 1e-9*(1 + abs(brk.i_mov(v))) for v in np.linspace(-2*Vcl, 2*Vcl, 801)))
    chk('limit of the breaker without MOV, k_ov*Vnom [V]', e['Vov'], p['k_ov']*p['Vnom'], 1e-9)
    chk('i_ov just above the limit: (v - Vov)/R_ov [A]', brk.i_ov(e['Vov'] + 1.0), 1.0/p['R_ov'], 1e-6)

    mov = Mov(Mv)
    mp = mov.p
    print('   mov.ssc (Vref = %g V at Iref = %g A, alpha = %g)' % (mp['Vref'], mp['Iref'], mp['alpha']))
    for frac in (1e-2, 1e-1, 1.0, 10.0):
        vpl = mp['Vref']*frac**(1.0/mp['alpha'])
        chk('mov: i_fwd at the power-law voltage of %g Iref [A]' % frac, mov.i_fwd(vpl), frac*mp['Iref'],
            1e-9*mp['Iref']*max(frac, 1))
    v0m = mp['Vref']*10**(-3.0/mp['alpha'])
    chk('mov: no current up to Vref*10^(-3/alpha) = %.0f V [A]' % v0m, mov.i_fwd(v0m), 0.0, 1e-12)
    chk_true('mov: symmetric without the diode, i(-v) = -i(v)',
             all(abs(mov.i(-v) + mov.i(v)) < 1e-9*(1 + abs(mov.i(v))) for v in np.linspace(0, 1.5*mp['Vref'], 301)))
    mdio = Mov(Mv, series_diode=True)
    chk_true('mov: with the series diode no current for v < 0, the same curve for v > 0',
             all(mdio.i(-v) == 0.0 and mdio.i(v) == mov.i(v) for v in np.linspace(0, 1.5*mp['Vref'], 301)))
    chk_true('mov: the terms given to the solver are the curve of the file',
             all(abs(sum(g*max(v - vt, 0.0) for g, vt in mov.terms) - mov.i_fwd(v)) <= 1e-9*(1 + mov.i_fwd(v))
                 for v in np.linspace(0, 1.5*mp['Vref'], 601)))

    # ------------------------------------------------------------------------------------------ C
    bench = Bench(Bn, Sq, S)
    q = bench.p
    T_END = q['t7'] + 1e-3
    print('C. normal sequence (I1 = %g A, E2 = %g V, Ltun = %g mH, Rload = %.4g Ohm, opening at t5 = %g ms)'
          % (q['I1'], q['E2'], q['Ltun']*1e3, q['Rload'], q['t5']*1e3))
    g_ref = grid_ref(q, T_END)
    r = bench.run(g_ref)
    t5 = q['t5']
    tm = 0.5*(q['t1'] + q['t1e'])
    chk('conduction phase: current in the breaker [A]', at(r, 'i', tm), q['I1'], 1e-3)
    chk('conduction phase: breaker voltage Ron*I1 [V]', at(r, 'v', tm), q['Ron']*q['I1'], 1e-6)
    chk('conduction phase: current into E2 [A]', -at(r, 'iE', tm), 0.0, 1e-3)
    rn = Bench(Bn, Sq, S, d2=False).run(grid_fixed(q['t2'], 1e-5))
    # without D2 the diode of S2 is in parallel with breaker + S3 + D3: the two paths have the same
    # diode drop, so the current splits as the resistances, (Ron + Rsw + Rd) against Rd
    share = (q['Ron'] + q['Rsw'] + q['Rd'])/(q['Ron'] + q['Rsw'] + 2*q['Rd'])
    chk('without D2: current of I1 that goes into E2 [A]', -at(rn, 'iE', tm), share*q['I1'], 1e-3*q['I1'])
    chk('without D2: current left in the breaker [A]', at(rn, 'i', tm), (1 - share)*q['I1'], 1e-3*q['I1'])
    # voltage phase: series loop E2 - S2 - D2 - breaker - S4 - Ltun - Rload
    Rser = q['Rload'] + 2*q['Rsw'] + q['Rd']
    Ud = q['Vfd'] - q['E2']
    tau_on = q['Ltun']/(Rser + q['Ron'])
    I0 = (q['E2'] - q['Vfd'])/(Rser + q['Ron'])*(1.0 - math.exp(-(t5 - q['t4'])/tau_on))
    chk('current at the opening I0 [A]', at(r, 'i', t5), I0, 2e-4*I0)
    crest = brk.v_mov(I0)
    chk('crest of the opening [V]', float(np.max(r['v'])), crest, 2e-4*crest)
    chk('crest over Vnom', float(np.max(r['v']))/q['Vnom'], q['k_cl']*(I0/q['Inom'])**(1/q['alpha']), 5e-3)
    tc, Ec = opening_closed_form(brk, I0, q['Ltun'], Rser, Ud)
    t_clear = t_last(r, r['imov'] > 0) - t5
    chk('clearing time [ms]', t_clear*1e3, tc*1e3, 5e-4*tc*1e3)
    chk('energy absorbed by the MOV [J]', r['E'][-1], Ec, 2e-4*Ec)
    chk('MOV voltage when the current ends over the crest at Inom', at(r, 'v', t5 + t_clear)/Vcl,
        10**(-3/q['alpha']), 0.02)
    chk('breaker voltage after the opening = E2 - Vfd [V]', at(r, 'v', 0.5*(t5 + t_clear + q['t6'])),
        q['E2'] - q['Vfd'], 0.1)
    # node R at the crest: E2 less the drops of S2 and D2, less the crest; D3 takes it in reverse,
    # less the forward voltage of the diode of S3, which carries the leakage of D3
    drop = q['Vfd'] + (q['Rsw'] + q['Rd'])*I0
    chk('node R at the crest = E2 - drops - crest [V]', float(np.min(r['vR'])), q['E2'] - drop - crest, 0.5)
    chk('reverse voltage on D3 at the crest = crest - E2 + (Rsw + Rd)*I0 [V]', -float(np.min(r['vD3'])),
        crest - q['E2'] + drop - q['Vfd'], 0.5)
    chk('state at the end (1 = open)', r['st'][-1], 1, 0)
    chk('energy after the failure E_ov [J]', r['Eov'][-1], 0.0, 0.0)
    bal = r['Wsrc'][-1] - r['Wdis'][-1] - r['WL'][-1]
    chk('energy balance: sources - dissipated - reactor [J]', bal, 0.0, 2e-3*r['Wsrc'][-1])
    ref = {'normal': {'I0': I0, 'vpk': crest, 'tclear': tc, 'E': Ec, 'vD3': crest - q['E2'] + drop - q['Vfd'],
                      'st': 1}}
    sim = {'normal': {'vpk': float(np.max(r['v'])), 'E': r['E'][-1]}}
    r_normal = r

    # ------------------------------------------------------------------------------------------ D
    print('D. failure: the MOV opens')
    bf = Bench(Bn, Sq, S, mov_fail=True, E_max=0.0)
    r = bf.run(g_ref)
    Vov = e['Vov']
    k2 = t_first(r, r['st'] == 2)
    chk('E_max = 0: failure after the opening [us]', (k2 - t5)*1e6, 0.0, 0.25)
    vpk = Vov + p['R_ov']*I0
    chk('E_max = 0: peak voltage = k_ov*Vnom + R_ov*I0 [V]', float(np.max(r['v'])), vpk, 2e-4*vpk)
    Tf, _, s1, s2 = rl_piece(I0, q['Ltun'], Rser + p['R_ov'], Ud + Vov, i_end=0.0)
    Eov = Vov*s1 + p['R_ov']*s2
    chk('E_max = 0: energy in the breaker without MOV, E_ov [J]', r['Eov'][-1], Eov, 2e-3*Eov)
    chk('E_max = 0: energy taken by the MOV before it opens [J]', r['E'][-1], 0.0, 2*crest*I0*1e-7)
    tcl = t_last(r, r['iov'] > 0) - t5
    chk('E_max = 0: current at zero after [ms]', tcl*1e3, Tf*1e3, 5e-4*Tf*1e3 + 2e-4)
    chk('E_max = 0: reverse voltage on D3 = peak - E2 + (Rsw + Rd)*I0 [V]', -float(np.min(r['vD3'])),
        vpk - q['E2'] + drop - q['Vfd'], 0.5)
    chk('E_max = 0: state at the end (2 = MOV failed)', r['st'][-1], 2, 0)
    bal = r['Wsrc'][-1] - r['Wdis'][-1] - r['WL'][-1]
    chk('E_max = 0: energy balance [J]', bal, 0.0, 2e-3*r['Wsrc'][-1])
    ref['fail_start'] = {'vpk': vpk, 'Eov': Eov, 'tclear': Tf, 'vD3': vpk - q['E2'] + drop - q['Vfd'], 'st': 2}
    sim['fail_start'] = {'vpk': float(np.max(r['v'])), 'Eov': r['Eov'][-1]}
    r_fail = r

    Em = 5e3
    bm = Bench(Bn, Sq, S, mov_fail=True, E_max=Em)
    r = bm.run(g_ref)
    tfm, ifm = opening_closed_form(brk, I0, q['Ltun'], Rser, Ud, E_stop=Em)
    k2 = t_first(r, r['st'] == 2)
    chk('E_max = 5 kJ: failure after the opening [ms]', (k2 - t5)*1e3, tfm*1e3, 2e-3*tfm*1e3 + 2e-4)
    chk('E_max = 5 kJ: current at the failure [A]', at(r, 'i', k2), ifm, 2e-3*ifm)
    chk('E_max = 5 kJ: energy in the MOV [J]', r['E'][-1], Em, 2e-3*Em)
    Tf2, _, s1, s2 = rl_piece(ifm, q['Ltun'], Rser + p['R_ov'], Ud + Vov, i_end=0.0)
    Eov2 = Vov*s1 + p['R_ov']*s2
    chk('E_max = 5 kJ: energy in the breaker without MOV [J]', r['Eov'][-1], Eov2, 3e-3*Eov2)
    chk('E_max = 5 kJ: peak voltage [V]', float(np.max(r['v'])), Vov + p['R_ov']*ifm, 2e-3*Vov)
    chk('E_max = 5 kJ: state at the end (2 = MOV failed)', r['st'][-1], 2, 0)
    ref['fail_mid'] = {'tf': tfm, 'i_f': ifm, 'vpk': Vov + p['R_ov']*ifm, 'E': Em, 'Eov': Eov2, 'st': 2}

    # the breaker is commanded closed again 1 ms after the failure: it must stay open
    ba = Bench(Bn, Sq, S, mov_fail=True, E_max=0.0, closeagain=t5 + 1e-3)
    r = ba.run(g_ref)
    chk('closed again after the failure: state (2 = MOV failed)', r['st'][-1], 2, 0)
    chk('closed again after the failure: current at t5 + 2 ms [A]', at(r, 'i', t5 + 2e-3), q['Goff']*q['E2'], 1e-4)
    # and a healthy breaker commanded closed again while the MOV conducts closes
    bh = Bench(Bn, Sq, S, closeagain=t5 + 1e-3)
    r = bh.run(g_ref)
    chk('healthy breaker closed again at t5 + 1 ms: state at t5 + 2 ms', int(round(at(r, 'st', t5 + 2e-3))), 0, 0)

    # with the clamp of clamp.ssc between R and N (whatever breaks down next to the breaker)
    Vav, Rav, Gav = Cl['par']['Vcl'], Cl['par']['Rcl'], Cl['par']['Goff']
    print('   clamp between R and N: %g V, %g mOhm' % (Vav, Rav*1e3))
    bc = Bench(Bn, Sq, S, mov_fail=True, E_max=0.0, clamp=(Vav, Rav, Gav))
    r = bc.run(g_ref)
    # the reactor discharges in the loop clamp - S4 - Ltun - Rload, the source is out of it
    Rl2 = q['Rload'] + q['Rsw'] + Rav
    Tc, _, s1, s2 = rl_piece(I0, q['Ltun'], Rl2, Vav, i_end=0.0)
    Ecl = Vav*s1 + Rav*s2
    vpk_c = q['E2'] - q['Vfd'] + Vav + Rav*I0       # node L at E2 less the diode D2, node R on the clamp
    chk('with a 4 kV clamp on R-N: peak breaker voltage = E2 + clamp [V]', float(np.max(r['v'])), vpk_c, 2e-4*vpk_c)
    chk('with a 4 kV clamp on R-N: energy in the clamp [J]', r['Ecl'][-1], Ecl, 1e-3*Ecl)
    chk('with a 4 kV clamp on R-N: energy in the breaker, E_ov [J]', r['Eov'][-1], 0.0, 1e-6)
    vD3c = Vav + Rav*I0 - q['Vfd']                  # the clamp level, less the diode of S3
    chk('with a 4 kV clamp on R-N: reverse voltage on D3 = clamp [V]', -float(np.min(r['vD3'])), vD3c, 0.5)
    tcl = t_last(r, r['icl'] < 0) - t5
    chk('with a 4 kV clamp on R-N: reactor current at zero after [ms]', tcl*1e3, Tc*1e3, 5e-4*Tc*1e3 + 2e-4)
    chk('with a 4 kV clamp on R-N: state at the end (2 = MOV failed)', r['st'][-1], 2, 0)
    bal = r['Wsrc'][-1] - r['Wdis'][-1] - r['WL'][-1]
    chk('with a 4 kV clamp on R-N: energy balance [J]', bal, 0.0, 2e-3*r['Wsrc'][-1])
    ref['fail_clamp'] = {'vpk': vpk_c, 'Ecl': Ecl, 'tclear': Tc, 'vD3': vD3c, 'st': 2}
    sim['fail_clamp'] = {'Ecl': r['Ecl'][-1]}
    r_clamp = r

    # the two protections made with mov.ssc. A: backup MOV across the breaker (ports L and R), 4.0 kV at
    # 10 A on the power law; B: MOV with its diode across the load (N to X), the defaults of mov.ssc
    VA = 5320.0
    mA = Mov(Mv, Vref=VA)
    mB = Mov(Mv, series_diode=True)
    print('   A: backup MOV across the breaker, %g V at %g A, alpha %g, from %.0f V' % (VA, mA.p['Iref'], mA.p['alpha'], mA.corners[0][0]))
    print('   B: MOV with diode across the load (N - X), %g V at %g A, alpha %g, from %.0f V'
          % (mB.p['Vref'], mB.p['Iref'], mB.p['alpha'], mB.corners[0][0]))
    r = Bench(Bn, Sq, S, mov_lr=mA, mov_x=mB).run(g_ref)
    chk('healthy breaker with A and B: energy in A [J]', r['Emlr'][-1], 0.0, 0.0)
    chk('healthy breaker with A and B: energy in B [J]', r['Emx'][-1], 0.0, 0.0)
    chk('healthy breaker with A and B: energy in the MOV of the breaker [J]', r['E'][-1], Ec, 2e-4*Ec)
    chk('healthy breaker: node X at the crest against the start of B [V]', -float(np.min(r['vX'])),
        crest - q['E2'] + drop + q['Rsw']*I0, 0.5)
    chk_true('healthy breaker: B starts above that voltage, A above the crest',
             mB.corners[0][0] > -float(np.min(r['vX'])) and mA.corners[0][0] > crest)
    # A alone: the same loop as the healthy opening, on the curve of A
    r = Bench(Bn, Sq, S, mov_fail=True, E_max=0.0, mov_lr=mA).run(g_ref)
    TA, EA = opening_closed_form(mA, I0, q['Ltun'], Rser, Ud)
    vpkA = mA.v_mov(I0)
    chk('A, MOV of the breaker open: peak breaker voltage [V]', float(np.max(r['v'])), vpkA, 2e-4*vpkA)
    chk('A: energy in the backup MOV [J]', r['Emlr'][-1], EA, 1e-3*EA)
    chk('A: energy in the breaker, E_ov [J]', r['Eov'][-1], 0.0, 1e-6)
    chk('A: current at zero after [ms]', (t_last(r, r['imlr'] > 0) - t5)*1e3, TA*1e3, 5e-4*TA*1e3 + 2e-4)
    chk('A: reverse voltage on D3 = peak - E2 + (Rsw + Rd)*I0 [V]', -float(np.min(r['vD3'])),
        vpkA - q['E2'] + drop - q['Vfd'], 0.5)
    chk('A: state at the end (2 = MOV failed)', r['st'][-1], 2, 0)
    bal = r['Wsrc'][-1] - r['Wdis'][-1] - r['WL'][-1]
    chk('A: energy balance [J]', bal, 0.0, 2e-3*r['Wsrc'][-1])
    ref['fail_backup'] = {'vpk': vpkA, 'Ep': EA, 'tclear': TA, 'vD3': vpkA - q['E2'] + drop - q['Vfd'], 'st': 2}
    sim['fail_backup'] = {'Ep': r['Emlr'][-1]}
    r_backup = r
    # B alone: the reactor discharges in the loop B - Ltun - Rload, the source and S4 are out of it
    r = Bench(Bn, Sq, S, mov_fail=True, E_max=0.0, mov_x=mB).run(g_ref)
    TB, EB = opening_closed_form(mB, I0, q['Ltun'], q['Rload'], 0.0)
    vB = mB.v_mov(I0)
    vpkB = q['E2'] - q['Vfd'] + vB                  # node L at E2 less the diode D2, node R on node X
    chk('B, MOV of the breaker open: peak breaker voltage = E2 - Vfd + B [V]', float(np.max(r['v'])), vpkB, 2e-4*vpkB)
    chk('B: energy in the MOV across the load [J]', r['Emx'][-1], EB, 1e-3*EB)
    chk('B: energy in the breaker, E_ov [J]', r['Eov'][-1], 0.0, 1e-6)
    chk('B: reactor current at zero after [ms]', (t_last(r, r['imx'] > 0) - t5)*1e3, TB*1e3, 5e-4*TB*1e3 + 2e-4)
    chk('B: reverse voltage on D3 = B - Vfd [V]', -float(np.min(r['vD3'])), vB - q['Vfd'], 0.5)
    chk('B: state at the end (2 = MOV failed)', r['st'][-1], 2, 0)
    bal = r['Wsrc'][-1] - r['Wdis'][-1] - r['WL'][-1]
    chk('B: energy balance [J]', bal, 0.0, 2e-3*r['Wsrc'][-1])
    ref['fail_freewheel'] = {'vpk': vpkB, 'Ep': EB, 'tclear': TB, 'vD3': vB - q['Vfd'], 'st': 2}
    sim['fail_freewheel'] = {'Ep': r['Emx'][-1]}
    r_freewheel = r

    # ------------------------------------------------------------------------------------------ E
    Vs, Rs, Ls = q['E2'], q['Rload'], q['Ltun']
    T_OPEN, T_CLOSE, T_ALONE = 20e-3, 26e-3, 30e-3
    print('E. the block alone: %g V, %.4g Ohm, %g mH, closed at 0, opened at %g ms, closed again at %g ms'
          % (Vs, Rs, Ls*1e3, T_OPEN*1e3, T_CLOSE*1e3))
    cmd = lambda t: 0.0 if T_OPEN <= t < T_CLOSE else 1.0
    ga_ = [0.0]
    for a_, b_, h_ in ((0.0, T_OPEN, 2e-6), (T_OPEN, T_OPEN + 3.2e-3, 1e-7), (T_OPEN + 3.2e-3, T_CLOSE, 2e-6),
                       (T_CLOSE, T_ALONE, 2e-6)):
        ns = int(round((b_ - a_)/h_))
        ga_ += list(a_ + (b_ - a_)*np.arange(1, ns + 1)/ns)
    ga_ = np.array(ga_)
    tau_s = Ls/(Rs + p['Ron'])
    I0s = Vs/(Rs + p['Ron'])*(1.0 - math.exp(-T_OPEN/tau_s))
    i_end = Vs/(Rs + p['Ron'])*(1.0 - math.exp(-(T_ALONE - T_CLOSE)/tau_s))
    crest_s = brk.v_mov(I0s)
    tcs, Ecs = opening_closed_form(brk, I0s, Ls, Rs, -Vs)
    r = series_run(brk, Vs, Rs, Ls, cmd, ga_)
    chk('current at the opening [A]', at(r, 'i', T_OPEN), I0s, 2e-4*I0s)
    chk('crest of the opening [V]', float(np.max(r['v'])), crest_s, 2e-4*crest_s)
    chk('clearing time [ms]', (t_last(r, r['imov'] > 0) - T_OPEN)*1e3, tcs*1e3, 5e-4*tcs*1e3)
    chk('energy absorbed by the MOV [J]', r['E'][-1], Ecs, 2e-4*Ecs)
    chk('state before the closing command (1 = open)', int(round(at(r, 'st', T_CLOSE - 1e-4))), 1, 0)
    chk('closed again: current at the end [A]', r['i'][-1], i_end, 1e-3*i_end)
    chk('closed again: state at the end (0 = closed)', r['st'][-1], 0, 0)
    ref['alone'] = {'I0': I0s, 'vpk': crest_s, 'tclear': tcs, 'E': Ecs, 'i_end': i_end, 'st': 0}
    rneg = series_run(brk, -Vs, Rs, Ls, cmd, ga_)
    chk('reversed source: crest [V]', float(np.min(rneg['v'])), -crest_s, 2e-4*crest_s)
    chk('reversed source: energy absorbed by the MOV [J]', rneg['E'][-1], Ecs, 2e-4*Ecs)
    chk('reversed source: mirror of the direct run, worst current difference [A]',
        float(np.max(np.abs(rneg['i'] + r['i']))), 0.0, 1e-9)
    bfa = Breaker(S, mov_fail=True, E_max=0.0)
    r = series_run(bfa, Vs, Rs, Ls, cmd, ga_)
    vpk_s = Vov + p['R_ov']*I0s
    Tfs, _, s1, s2 = rl_piece(I0s, Ls, Rs + p['R_ov'], Vov - Vs, i_end=0.0)
    Eov_s = Vov*s1 + p['R_ov']*s2
    chk('MOV failed at the opening: peak voltage [V]', float(np.max(r['v'])), vpk_s, 2e-4*vpk_s)
    chk('MOV failed at the opening: energy E_ov [J]', r['Eov'][-1], Eov_s, 2e-3*Eov_s)
    chk('MOV failed at the opening: current at zero after [ms]', (t_last(r, r['iov'] > 0) - T_OPEN)*1e3, Tfs*1e3,
        5e-4*Tfs*1e3 + 2e-4)
    i_leak = Vs/(Rs + 1.0/p['Goff'])                 # only the leakage Goff, in series with the resistor
    chk('MOV failed, commanded closed again: current at the end, leakage [A]', r['i'][-1], i_leak, 1e-9)
    chk('MOV failed, commanded closed again: state at the end (2)', r['st'][-1], 2, 0)
    ref['alone_fail'] = {'vpk': vpk_s, 'Eov': Eov_s, 'tclear': Tfs, 'i_end': i_leak, 'st': 2}
    rneg = series_run(bfa, -Vs, Rs, Ls, cmd, ga_)
    chk('MOV failed, reversed source: peak voltage [V]', float(np.min(rneg['v'])), -vpk_s, 2e-4*vpk_s)
    chk('MOV failed, reversed source: energy E_ov [J]', rneg['Eov'][-1], Eov_s, 2e-3*Eov_s)

    # ------------------------------------------------------------------------------------------ F
    print('F. the bench with a fixed step, backward Euler (as the Simscape local solver)')
    for hfix, tolr in ((1e-6, 0.01), (12.5e-6, 0.05)):
        gf = grid_fixed(T_END, hfix)
        r = Bench(Bn, Sq, S).run(gf)
        x = sim['normal']
        chk('%g us, normal: crest [V]' % (hfix*1e6), float(np.max(r['v'])), x['vpk'], tolr*x['vpk'])
        chk('%g us, normal: energy in the MOV [J]' % (hfix*1e6), r['E'][-1], x['E'], tolr*x['E'])
        r = Bench(Bn, Sq, S, mov_fail=True, E_max=0.0).run(gf)
        x = sim['fail_start']
        chk('%g us, failure at the opening: peak voltage [V]' % (hfix*1e6), float(np.max(r['v'])), x['vpk'], tolr*x['vpk'])
        chk('%g us, failure at the opening: E_ov [J]' % (hfix*1e6), r['Eov'][-1], x['Eov'], 2*tolr*x['Eov'])
        chk('%g us, failure at the opening: state at the end' % (hfix*1e6), r['st'][-1], 2, 0)
        r = Bench(Bn, Sq, S, mov_fail=True, E_max=0.0, clamp=(Vav, Rav, Gav)).run(gf)
        x = sim['fail_clamp']
        chk('%g us, failure with the clamp: energy in the clamp [J]' % (hfix*1e6), r['Ecl'][-1], x['Ecl'], 2*tolr*x['Ecl'])
        r = Bench(Bn, Sq, S, mov_fail=True, E_max=0.0, mov_lr=mA).run(gf)
        x = sim['fail_backup']
        chk('%g us, failure with A: energy in the backup MOV [J]' % (hfix*1e6), r['Emlr'][-1], x['Ep'], 2*tolr*x['Ep'])
        r = Bench(Bn, Sq, S, mov_fail=True, E_max=0.0, mov_x=mB).run(gf)
        x = sim['fail_freewheel']
        chk('%g us, failure with B: energy in the MOV across the load [J]' % (hfix*1e6), r['Emx'][-1], x['Ep'], 2*tolr*x['Ep'])

    # ------------------------------------------------------------------------------------------ G
    print('G. reference values for test_sscb.m: the closed forms (SI units)')
    for name in ('alone', 'alone_fail', 'normal', 'fail_start', 'fail_mid', 'fail_clamp', 'fail_backup',
                 'fail_freewheel'):
        items = ', '.join("'%s', %.8g" % (k, v) for k, v in ref[name].items())
        print('    ref.%-14s = struct(%s);' % (name, items))

    # ------------------------------------------------------------------------------------------ H
    libpath = os.path.join(os.path.dirname(os.path.abspath(folder)), 'sscb_lib.slx')
    names = sorted(f[:-4] for f in os.listdir(folder) if f.endswith('.ssc'))
    if args and not os.path.exists(libpath):
        print('H. the library sscb_lib.slx: none next to %s, not checked' % folder)
    else:
        print('H. the library sscb_lib.slx (written by ssc_build) against the .ssc files')
        try:
            lib = read_library(libpath)
        except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError) as err:
            lib = None
            print('      %s: %s' % (type(err).__name__, err))
        if chk_true('the library can be read: ../sscb_lib.slx', lib is not None):
            chk_true('one block for each component: %s' % ', '.join(names),
                     sorted(lib) == ['sscb.' + n for n in names])
            for n in names:
                blk = lib.get('sscb.' + n)
                if blk is None:
                    chk_true('sscb.%s: block in the library' % n, False)
                    continue
                c = read_ssc(os.path.join(folder, n + '.ssc'))
                side = list(c['sides'].values())
                ports = (side.count('left') + side.count('top'), side.count('right') + side.count('bottom'))
                chk_true('sscb.%s: name of the block; ports: %d left or top, %d right or bottom' % ((n,) + ports),
                         blk['name'] == c['title'] and blk['ports'] == ports)
                diff = library_differences(c, blk)
                chk_true('sscb.%s: %d parameters with defaults and units, %d variables'
                         % (n, len(c['par']), len(c['var'])), not diff)
                for d in diff:
                    print('      ' + d)

    if figdir:
        os.makedirs(figdir, exist_ok=True)
        for name, rr in (('normal', r_normal), ('fail_start', r_fail), ('fail_clamp', r_clamp),
                         ('fail_backup', r_backup), ('fail_freewheel', r_freewheel)):
            m = (rr['t'] >= t5 - 0.2e-3) & (rr['t'] <= t5 + 3.2e-3)
            kk = np.nonzero(m)[0][::20]
            with open(os.path.join(figdir, 'sscb_%s.dat' % name), 'w') as f:
                f.write('t_ms v i E Eov vR iL\n')
                for k in kk:
                    f.write('%.5f %.3f %.3f %.2f %.2f %.3f %.3f\n' % ((rr['t'][k] - t5)*1e3, rr['v'][k], rr['i'][k],
                                                                    rr['E'][k], rr['Eov'][k], rr['vR'][k], rr['iL'][k]))
        print('figures: tables written to %s' % figdir)

    print('%d checks, %d failed' % (nchk, nfail))
    print('ALL CHECKS PASSED' if nfail == 0 else 'SOME CHECKS FAILED')
    return 1 if nfail else 0


if __name__ == '__main__':
    sys.exit(main())
