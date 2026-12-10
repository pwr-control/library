#!/usr/bin/env python3
"""Checks of sscb.sscb, the functional solid-state circuit breaker with failure modes.

Pure Python (numpy only, no Simscape). The model is not retyped: sscb.ssc is read and its
parameters, private parameters, intermediates, mode equations, entry actions, transitions and
initial mode are translated to Python expressions and evaluated as they are written. Only the
circuit around the breaker is written here: a DC source Vs, a resistor R and an inductor L in
series with the breaker and, when asked, an "adjacent" element in parallel with the breaker that
avalanches at V_av (dynamic resistance R_av), which stands for whatever sits next to the breaker
and breaks down when the breaker voltage runs away.

  A. structure of the .ssc: every mode has the same number of equations in the same order (rule
     of the Simscape mode charts), equations = variables, the modes named in the transitions
     exist, the dialog layout lists every parameter, the breaker is passive in every mode;
  B. opening within the rating against the closed forms of an RL circuit on a constant
     counter-voltage: current at the opening, crest voltage, clearing time, energy; the clamp
     factor k_cl = 1.5, 2, 2.5; the same opening with the current reversed;
  C. overload and failure: instant of the failure and arc against their closed forms, the welded
     breaker, the welded breaker that opens on its Joule integral, the clamp level that rises with
     the overload, the breaker that never fails, and the sharing of the energy with the adjacent
     element against the rate of rise of the arc voltage;
  D. internal overcurrent trip and cooling of the absorber between two openings;
  E. the worst-case study as it is meant to be run: the source voltage is raised until the energy
     of the opening passes the failure threshold, and the breaker fails just above that voltage;
  F. the reference values of the cases that test_sscb.m runs in Simscape.
Every run also closes its energy balance (source = resistor + inductor + breaker + adjacent
element).

Run:  python3 check_sscb.py [path/to/sscb.ssc] [--figures DIR]
With --figures the data files of the figures of documentation/sscb (pgfplots tables) are written
to DIR. The output of a run without arguments is kept in check_sscb_output.txt.

Integration: the circuit is stiff when the breaker blocks (the inductor sees the conductance Goff,
time constant L*Goff of a few nanoseconds), so an implicit method is used: the three-stage
diagonally implicit Runge-Kutta method of Alexander (order 3, L-stable, stiffly accurate) at a
fixed step of 2 us. In each stage the breaker voltage is the root of a scalar increasing
piecewise-linear function (the breaker law of the .ssc plus the circuit), found by Newton. The
instants of the transitions and of the kinks (a min or max of the .ssc that changes side, the
adjacent element that starts or stops conducting) are located by bisection inside the step, so
that every piece is smooth.
"""
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
UNIT = {'V': 1.0, 'A': 1.0, 'J': 1.0, 'W': 1.0, 's': 1.0, 'Ohm': 1.0, '1/Ohm': 1.0, '1': 1.0,
        'V/us': 1e6, 'A^2*s': 1.0}
OPENERS = ('nodes', 'inputs', 'outputs', 'parameters', 'variables', 'intermediates', 'branches',
           'equations', 'modecharts', 'modes', 'mode', 'transitions', 'initial', 'entry',
           'annotations', 'if', 'component')

nfail = 0
nchk = 0


def chk(label, got, expected, tol):
    """One line per check; tol is absolute."""
    global nfail, nchk
    nchk += 1
    ok = abs(got - expected) <= tol
    if not ok:
        nfail += 1
    print('  %-66s got %12.6g, expected %12.6g (+- %.2g)  %s'
          % (label, got, expected, tol, 'OK' if ok else 'FAIL'))
    return ok


def chk_true(label, cond):
    global nfail, nchk
    nchk += 1
    if not cond:
        nfail += 1
    print('  %-66s %s' % (label, 'OK' if cond else 'FAIL'))
    return cond


# ====================================================================================== parser
class Node:
    def __init__(self, head):
        self.head = head          # opening line, e.g. 'mode OPEN'
        self.items = []           # strings (statements) and Node objects, in order

    def kids(self, pattern):
        return [k for k in self.items if isinstance(k, Node) and re.match(pattern, k.head)]

    def kid(self, pattern):
        k = self.kids(pattern)
        assert len(k) == 1, 'expected one block matching %r under %r, found %d' % (pattern, self.head, len(k))
        return k[0]

    def lines(self):
        return [k for k in self.items if isinstance(k, str)]


def parse_ssc(path):
    """Tree of the blocks of a .ssc file (comments removed, continuation lines joined)."""
    with open(path, encoding='utf-8') as f:
        raw = f.read()
    text = []
    for line in raw.splitlines():
        # a '%' starts a comment (the file has no '%' inside strings)
        line = line.split('%', 1)[0].rstrip()
        if line.strip():
            text.append(line.strip())
    # join the lines of a bracketed list (UILayout) and of '...' continuations
    joined = []
    buf = ''
    for line in text:
        buf = (buf + ' ' + line).strip() if buf else line
        if buf.endswith('...'):
            buf = buf[:-3]
            continue
        if buf.count('[') > buf.count(']'):
            continue
        joined.append(buf)
        buf = ''
    root = Node('file')
    stack = [root]
    for line in joined:
        word = re.match(r'[A-Za-z_]\w*', line)
        word = word.group(0) if word else ''
        if line == 'end':
            stack.pop()
        elif word in ('elseif', 'else'):
            stack[-1].items.append(line)                 # branch marker inside an if node
        elif word in OPENERS or re.match(r'\w+\s*=\s*modechart$', line):
            node = Node(line)
            stack[-1].items.append(node)
            stack.append(node)
        else:
            stack[-1].items.append(line.rstrip(';').strip())
    assert len(stack) == 1, 'unbalanced blocks in %s' % path
    return root.kid(r'component\b')


def to_py(expr):
    """Simscape expression -> Python expression (the subset used by sscb.ssc)."""
    e = expr
    e = re.sub(r"\{\s*([^,{}]+?)\s*,\s*'([^']*)'\s*\}", lambda m: '(%s*%r)' % (m.group(1), UNIT[m.group(2)]), e)
    e = re.sub(r'simscape\.enum\.onoff\.(\w+)', r"'\1'", e)
    e = re.sub(r'sscb\.failure\.(\w+)', r"'\1'", e)
    e = e.replace('&&', ' and ').replace('||', ' or ').replace('^', '**')
    return e.strip()


def code(expr):
    return compile(to_py(expr), '<ssc>', 'eval')


class Model:
    """What check_sscb needs of sscb.ssc, read from the file."""

    def __init__(self, path):
        self.path = path
        c = parse_ssc(path)
        self.comp = c
        # ---- parameters (public: value in SI; enumerations: member name)
        self.par = {}
        self.par_order = []
        pub = [k for k in c.kids(r'parameters\b') if 'private' not in k.head]
        assert len(pub) == 1
        for line in pub[0].lines():
            name, rhs = [s.strip() for s in line.split('=', 1)]
            m = re.match(r"\{\s*([^,]+?)\s*,\s*'([^']*)'\s*\}$", rhs)
            if m:
                val = float(eval(m.group(1), {'inf': math.inf})) * UNIT[m.group(2)]
            else:
                val = eval(to_py(rhs))
            self.par[name] = val
            self.par_order.append(name)
        self.private = [(l.split('=', 1)[0].strip(), code(l.split('=', 1)[1]))
                        for l in c.kid(r'parameters\s*\(\s*Access\s*=\s*private').lines()]
        # ---- variables
        self.var = []
        self.evar = {}
        for blk in c.kids(r'variables\b'):
            for line in blk.lines():
                name, rhs = [s.strip() for s in line.split('=', 1)]
                if 'Event' in blk.head:
                    self.evar[name] = 0.0
                else:
                    self.var.append(name)
        # intermediates, in the order of the file: those that depend only on the states (and on the
        # parameters) and those that depend on the electrical variables v, i or on the level u
        self.inter_state = []
        self.inter_alg = []
        self.inter_text = {}
        alg = {'v', 'i', 'u'}
        for l in c.kid(r'intermediates\b').lines():
            name, rhs = [s.strip() for s in l.split('=', 1)]
            self.inter_text[name] = rhs
            if set(re.findall(r'[A-Za-z_]\w*', rhs)) & alg:
                self.inter_alg.append((name, code(rhs)))
                alg.add(name)
            else:
                self.inter_state.append((name, code(rhs)))
        # ---- common equations: derivatives and number of expressions
        self.der = {}
        self.common = []
        for line in c.kid(r'equations\b').lines():
            if line.startswith('assert'):
                continue
            lhs, rhs = [s.strip() for s in line.split('==', 1)]
            self.common.append((lhs, rhs))
            m = re.match(r'der\((\w+)\)$', lhs)
            if m:
                self.der[m.group(1)] = code(rhs)
        # ---- mode chart
        chart = c.kid(r'modecharts\b').kid(r'\w+\s*=\s*modechart')
        self.modes = {}
        self.mode_order = []
        for m in chart.kid(r'modes$').kids(r'mode\b'):
            name = m.head.split()[1]
            entry = []
            for e in m.kids(r'entry$'):
                entry += [(l.split('=', 1)[0].strip(), code(l.split('=', 1)[1])) for l in e.lines()]
            eqs = []
            for item in m.kid(r'equations$').items:
                assert isinstance(item, str), 'mode %s: only plain equations are expected' % name
                eqs.append(tuple(s.strip() for s in item.split('==', 1)))
            self.modes[name] = {'entry': entry, 'eqs': eqs}
            self.mode_order.append(name)
        self.trans = []
        for line in chart.kid(r'transitions$').lines():
            m = re.match(r'(\w+)\s*->\s*(\w+)\s*:\s*(.+)$', line)
            assert m, 'transition not understood: ' + line
            self.trans.append((m.group(1), m.group(2), m.group(3), code(m.group(3))))
        self.initial = []                      # optional section 'initial'
        for blk in chart.kids(r'initial$'):
            for line in blk.lines():
                m = re.match(r'(\w+)\s*:\s*(.+)$', line)
                self.initial.append((m.group(1), code(m.group(2))))
        # ---- dialog layout
        ann = ' '.join(c.kid(r'annotations\b').lines())
        self.ui = re.findall(r'UIGroup\("([^"]+)"\s*,\s*([^)]*)\)', ann)
        self._compile_modes()

    def _compile_modes(self):
        """Per mode: the electrical law (v == ... or i == ...) and the explicit equations of u,
        p_abs, p_f and st; and the names, among the states and their intermediates, that the law
        depends on (through the intermediates of the electrical variables)."""
        self.cm = {}
        state_names = {'E', 'E_f'} | {n for n, _ in self.inter_state}
        alg_ids = set()
        for n, _ in self.inter_alg:
            alg_ids |= set(re.findall(r'[A-Za-z_]\w*', self.inter_text[n]))
        for name, m in self.modes.items():
            expl = {}
            law = None
            for lhs, rhs in m['eqs']:
                if lhs in ('v', 'i'):
                    assert law is None, 'mode %s: two electrical laws' % name
                    law = (lhs, code(rhs), sorted((set(re.findall(r'[A-Za-z_]\w*', rhs)) | alg_ids) & state_names))
                else:
                    expl[lhs] = code(rhs)
            assert law is not None and set(expl) == {'u', 'p_abs', 'p_f', 'st'}, name
            self.cm[name] = (law, expl)

    def namespace(self, **over):
        """Parameters (with overrides) and private parameters, as numbers."""
        ns = {'abs': abs, 'min': min, 'max': max, 'inf': math.inf}
        ns.update(self.par)
        for k, val in over.items():
            assert k in self.par, 'no parameter %s in %s' % (k, self.path)
            ns[k] = val
        for name, c in self.private:
            ns[name] = eval(c, ns)
        return ns


# ===================================================================================== circuit
class Adjacent:
    """Element in parallel with the breaker: avalanche at V_av with dynamic resistance R_av."""

    def __init__(self, V_av=7500.0, R_av=50e-3, G_off=1e-7):
        self.V_av, self.R_av, self.G_off = V_av, R_av, G_off

    def i(self, v):
        if v > self.V_av:
            return self.G_off * v + (v - self.V_av) / self.R_av
        if v < -self.V_av:
            return self.G_off * v + (v + self.V_av) / self.R_av
        return self.G_off * v

    def region(self, v):
        return 1 if v > self.V_av else (-1 if v < -self.V_av else 0)


class Sim:
    """Vs - breaker (|| adjacent) - R - L, the breaker evaluated from the .ssc."""

    # Alexander's three-stage SDIRK method: order 3, L-stable, stiffly accurate
    GAM = 0.435866521508459
    B1 = -(6 * GAM * GAM - 16 * GAM + 1) / 4
    B2 = (6 * GAM * GAM - 20 * GAM + 5) / 4

    def __init__(self, model, Vs=3000.0, R=0.8, L=2e-3, i0=0.0, G=((0.0, 1.0),), adj=None,
                 h=2e-6, E_init=0.0, **par):
        self.m = model
        self.ns = model.namespace(**par)
        self.Vs, self.R, self.L, self.adj, self.h = Vs, R, L, adj, h
        self.G = list(G)                       # [(t, value), ...], steps
        self.ns.update(model.evar)
        self.ns.update(time=0.0, G=self.G[0][1], E=E_init, E_f=0.0, v=0.0, i=0.0, u=0.0)
        self.mode = None
        self.log = {k: [] for k in ('t', 'i', 'v', 'E', 'u', 'st', 'E_f', 'i_adj', 'loss', 'mode')}
        self.events = []                       # (time, from, to)
        self.kinks = []                        # (time, mode, signature before, signature after)
        # states: iL, E, E_f, E_adj, E_R, E_src, E_brk, Q
        self.y = [i0, E_init, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        self.i0 = i0
        self.cur = (0.0, 0.0, 0.0, 0.0)        # v, i, i_adj, iL of the last solution
        self.vlast = {}                        # warm start of the voltage, per mode
        self.nstage = 0
        # modes with the law v == Rb*i: read Rb from the file (and check that the law is that)
        self.Rb = {}
        for name, (law, expl) in model.cm.items():
            if law[0] == 'v':
                self.ns['i'] = 1.0
                r1 = eval(law[1], self.ns)
                self.ns['i'] = 3.0
                r3 = eval(law[1], self.ns)
                assert r1 > 0 and abs(r3 - 3 * r1) <= 1e-12 * r1, 'mode %s: v is not R*i' % name
                self.Rb[name] = r1
        self.ns['i'] = 0.0

    # ---------------------------------------------------------------- algebraic part
    @staticmethod
    def _root(f, v):
        """Root of an increasing piecewise-linear function. Newton with the slope from a probe on
        the side of the root; the signs seen so far give a bracket, and a step that leaves it, or
        that does not halve it (a kink inside the probe), is replaced by a bisection. Ends when
        the Newton step, with the local slope, is a few units in the last place of v."""
        lo, hi = -math.inf, math.inf
        w_old = math.inf
        for _ in range(400):
            fv = f(v)
            if fv == 0.0:
                return v
            if fv < 0:
                lo = v
            else:
                hi = v
            scale = max(abs(v), 1.0)
            w = hi - lo
            if w <= 4e-16 * scale:
                return v
            d = math.copysign(max(min(1e-7 * scale, 1e-2 * w), 1e-10 * scale), -fv)   # towards the root
            s = (f(v + d) - fv) / d
            vn = v - fv / s if s > 0 else None
            if vn is not None and abs(vn - v) <= 4e-15 * scale:
                return vn
            if w < math.inf:
                if vn is None or not (lo < vn < hi) or w > 0.5 * w_old:
                    vn = 0.5 * (lo + hi)
                w_old = w
            elif vn is None or not (lo < vn < hi):
                vn = lo + 2.0 * max(abs(lo), 1.0) if lo > -math.inf else hi - 2.0 * max(abs(hi), 1.0)
            if vn == v:
                return v
            v = vn
        raise RuntimeError('no root found')

    def _solve_v(self, mode, law, c1, c2, c3):
        """Breaker voltage v with (i_brk(v) + i_adj(v))*c1 + c2*v == c3: the law of the mode
        together with the (implicit) equation of the inductor. c1 = 1, c2 = 0 and c3 = iL give
        the static solution for the inductor current iL."""
        ns = self.ns
        adj = self.adj
        inter = self.m.inter_alg
        if law[0] == 'v':
            Gb = 1.0 / self.Rb[mode]
            v = c3 / (Gb * c1 + c2)
            if adj is not None:
                v = self._root(lambda vv: (Gb * vv + adj.i(vv)) * c1 + c2 * vv - c3, self.vlast.get(mode, v))
            i = Gb * v
            ns['v'], ns['i'] = v, i
            for name, c in inter:
                ns[name] = eval(c, ns)
        else:
            rhs = law[1]

            def i_brk(vv):
                ns['v'] = vv
                for name, c in inter:
                    ns[name] = eval(c, ns)
                return eval(rhs, ns)

            if adj is None:
                f = lambda vv: i_brk(vv) * c1 + c2 * vv - c3
            else:
                f = lambda vv: (i_brk(vv) + adj.i(vv)) * c1 + c2 * vv - c3
            v0 = self.vlast.get(mode)
            if v0 is None:
                v0 = math.copysign(ns['u'], c3)
            v = self._root(f, v0)
            i = i_brk(v)                       # leaves v and the intermediates at the solution
            ns['i'] = i
        self.vlast[mode] = v
        return v, i, (adj.i(v) if adj is not None else 0.0)

    def _stage(self, mode, t, base, a):
        """Solves Y = base + a*F(t, Y) for one stage (a = 0: the algebraic variables for the
        state 'base') and returns F. The namespace is left at the solution."""
        ns, m = self.ns, self.m
        law, expl = m.cm[mode]
        self.nstage += 1
        ns['time'] = t
        c1 = 1.0 + a * self.R / self.L
        c2 = a / self.L
        c3 = base[0] + a * self.Vs / self.L
        E, Ef = base[1], base[2]
        key = None
        for _ in range(100):
            ns['E'], ns['E_f'] = E, Ef
            for name, c in m.inter_state:
                ns[name] = eval(c, ns)
            ns['u'] = eval(expl['u'], ns)
            k = (ns['u'],) + tuple(ns[n] for n in law[2])
            if k != key:
                key = k
                v, i, i_adj = self._solve_v(mode, law, c1, c2, c3)
            ns['p_abs'] = eval(expl['p_abs'], ns)
            ns['p_f'] = eval(expl['p_f'], ns)
            dE = eval(m.der['E'], ns)
            dEf = eval(m.der['E_f'], ns)
            En, Efn = base[1] + a * dE, base[2] + a * dEf
            done = abs(En - E) <= 1e-13 * max(1.0, abs(En)) and abs(Efn - Ef) <= 1e-13 * max(1.0, abs(Efn))
            E, Ef = En, Efn
            if done:
                break
        else:
            raise RuntimeError('stage does not converge at t = %g in mode %s' % (t, mode))
        ns['E'], ns['E_f'] = E, Ef
        iL = i + i_adj
        self.cur = (v, i, i_adj, iL)
        return [(self.Vs - v - self.R * iL) / self.L, dE, dEf, v * i_adj, self.R * iL * iL,
                self.Vs * iL, v * i, iL]

    def _step(self, mode, t, y, h):
        """One step of the three-stage SDIRK method; the namespace is left at the end of the step."""
        g = self.GAM
        a = g * h
        F1 = self._stage(mode, t + a, y, a)
        w = h * (1 - g) / 2
        F2 = self._stage(mode, t + (1 + g) / 2 * h, [y[k] + w * F1[k] for k in range(8)], a)
        base = [y[k] + h * (self.B1 * F1[k] + self.B2 * F2[k]) for k in range(8)]
        F3 = self._stage(mode, t + h, base, a)
        return [base[k] + a * F3[k] for k in range(8)]

    # ---------------------------------------------------------------- discrete part
    def _fired(self, mode):
        """First transition of the mode whose predicate is true at the present solution."""
        ns = self.ns
        for src, dst, text, c in self.m.trans:
            if src == mode and eval(c, ns):
                return dst
        return None

    def _sig(self):
        """Side of every min and max of the intermediates, and region of the adjacent element, at
        the present solution: a change of this signature inside a step is a kink."""
        ns = self.ns
        rec = []

        def rmin(p, q):
            rec.append(p <= q)
            return p if p <= q else q

        def rmax(p, q):
            rec.append(p >= q)
            return p if p >= q else q

        ns['min'], ns['max'] = rmin, rmax
        try:
            for name, c in self.m.inter_state:
                eval(c, ns)
            for name, c in self.m.inter_alg:
                eval(c, ns)
        finally:
            ns['min'], ns['max'] = min, max
        return (tuple(rec), self.adj.region(self.cur[0]) if self.adj is not None else 0)

    def _event_iteration(self, t):
        """Transitions at the instant t, one at a time, the algebraic variables solved again in
        each new mode. Returns True when the mode has changed."""
        ns = self.ns
        changed = False
        for _ in range(20):
            dst = self._fired(self.mode)
            if dst is None:
                return changed
            # entry actions: right-hand sides evaluated just before entering the mode
            vals = [(name, eval(c, ns)) for name, c in self.m.modes[dst]['entry']]
            for name, val in vals:
                ns[name] = val
            self.events.append((t, self.mode, dst))
            self.mode = dst
            self._stage(dst, t, self.y, 0.0)
            changed = True
        raise RuntimeError('event iteration does not converge at t = %g' % t)

    def _record(self, t):
        ns = self.ns
        v, i, i_adj, iL = self.cur
        row = (('t', t), ('i', i), ('v', v), ('E', ns['E']), ('u', ns['u']),
               ('st', eval(self.m.cm[self.mode][1]['st'], ns)), ('E_f', ns['E_f']), ('i_adj', i_adj),
               ('loss', v * i - ns['p_abs'] - ns['p_f']), ('mode', self.mode))
        for k, val in row:
            self.log[k].append(val)

    def run(self, t_end):
        ns = self.ns
        t = 0.0
        # initial mode: the 'initial' section, otherwise the first mode; then the transitions
        self.mode = self.m.mode_order[0]
        for name, c in self.m.initial:
            if eval(c, ns):
                self.mode = name
        self._stage(self.mode, t, self.y, 0.0)
        self._event_iteration(t)
        self._record(t)
        marks = self._sig()
        stops = [tg for tg, _ in self.G[1:] if tg < t_end] + [t_end]
        gi = 0
        for t_stop in stops:
            while t < t_stop - 1e-15:
                h = min(self.h, t_stop - t)
                y1 = self._step(self.mode, t, self.y, h)
                if self._fired(self.mode) is not None or self._sig() != marks:
                    # earliest instant in the step at which a predicate turns true or a kink is met
                    lo, hi = 0.0, 1.0
                    for _ in range(46):
                        mid = 0.5 * (lo + hi)
                        self._step(self.mode, t, self.y, mid * h)
                        if self._fired(self.mode) is not None or self._sig() != marks:
                            hi = mid
                        else:
                            lo = mid
                    if lo > 0.0:
                        self._step(self.mode, t, self.y, lo * h)
                        self._record(t + lo * h)        # left of the kink or of the transition
                    h = hi * h
                    y1 = self._step(self.mode, t, self.y, h)
                t += h
                self.y = y1
                self._record(t)
                sig = self._sig()
                if sig != marks:
                    self.kinks.append((t, self.mode, marks, sig))
                if self._event_iteration(t):
                    self._record(t)                     # after the transition (right value)
                marks = self._sig()
            if gi + 1 < len(self.G) and abs(self.G[gi + 1][0] - t_stop) < 1e-15:
                gi += 1
                ns['G'] = self.G[gi][1]
                if self._event_iteration(t):
                    self._record(t)
                marks = self._sig()
        self.t = np.array(self.log['t'])
        for k in ('i', 'v', 'E', 'u', 'st', 'E_f', 'i_adj', 'loss'):
            setattr(self, k, np.array(self.log[k]))
        return self

    # ---------------------------------------------------------------- results
    def when(self, src, dst, k=0):
        ts = [t for t, a, b in self.events if a == src and b == dst]
        return ts[k] if len(ts) > k else math.nan

    def balance(self):
        """Source energy minus everything else, relative to the source energy."""
        iL, E, E_f, E_adj, E_R, E_src, E_brk, Q = self.y
        dEL = 0.5 * self.L * (iL ** 2 - self.i0 ** 2)
        scale = abs(E_src) + E_R + E_brk + E_adj + abs(dEL) + 1e-30
        return (E_src - E_R - dEL - E_brk - E_adj) / scale

    def t_kink(self, mode, k=-1):
        """Instant of a kink met in the given mode (the last one by default): for a mode with the
        clamp, the instant the clamp stops (or starts) conducting."""
        ts = [t for t, md, a, b in self.kinks if md == mode]
        return ts[k] if ts else math.nan

    def last_time(self, cond):
        """Last recorded time at which cond(i, v) holds."""
        idx = [k for k in range(len(self.t)) if cond(self.i[k], self.v[k])]
        return self.t[idx[-1]] if idx else math.nan


# ================================================================================ closed forms
def rl_closed(Vs, R, L, t):
    """Current of an RL circuit switched on a source at t = 0 from zero current."""
    return Vs / R * (1 - math.exp(-t * R / L))


def bisect(f, lo, hi):
    """Root of f in [lo, hi], f(lo) and f(hi) of opposite sign."""
    flo = f(lo)
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if (f(mid) > 0) == (flo > 0):
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


class Cond:
    """Closed form of the conduction of the clamp (S = 0) or of the arc (S > 0): a level
    u = u0 + S*t with the dynamic resistance Rcl, in parallel with Goff, in series with Vs, R and
    L, inductor current I0 > 0 at t = 0. With g1 = 1 + Goff*Rcl the breaker voltage is
    v = u/g1 + (Rcl/g1)*i, so that L di/dt = Vs - u/g1 - (R + Rcl/g1)*i and
        i(t) = a + b*t + c*exp(-t/tau).
    The clamp carries i_cl = (i - Goff*u)/g1 and stops when that is zero. The energies are the
    integrals of the closed form (composite Simpson rule on a fine grid)."""

    def __init__(self, Vs, R, L, I0, u0, S, Rcl, Goff):
        g1 = 1.0 + Goff * Rcl
        Rp = R + Rcl / g1
        self.g1, self.Rcl, self.Goff, self.u0, self.S = g1, Rcl, Goff, u0, S
        self.tau = L / Rp
        self.b = -(S / g1) / Rp
        self.a = (Vs - u0 / g1) / Rp + (S / g1) * self.tau / Rp
        self.c = I0 - self.a

    def i(self, t):
        return self.a + self.b * t + self.c * np.exp(-t / self.tau)

    def u(self, t):
        return self.u0 + self.S * t

    def icl(self, t):
        return (self.i(t) - self.Goff * self.u(t)) / self.g1

    def v(self, t):
        return self.u(t) / self.g1 + self.Rcl / self.g1 * self.i(t)

    def t_stop(self):
        hi = 1e-9
        while self.icl(hi) > 0:
            hi *= 2
        return bisect(self.icl, 0.0, hi)

    def energy(self, t, n=20000):
        tt = np.linspace(0.0, t, n + 1)
        w = np.ones(n + 1)
        w[1:-1:2] = 4
        w[2:-1:2] = 2
        return float(np.sum(w * self.v(tt) * self.icl(tt)) * (t / n) / 3)

    def t_energy(self, E):
        return bisect(lambda t: self.energy(t) - E, 0.0, self.t_stop())


# ====================================================================================== checks
def part_a(m):
    print('\nA. Structure of %s' % os.path.basename(m.path))
    counts = {name: len(md['eqs']) for name, md in m.modes.items()}
    chk_true('modes: %s' % ', '.join(m.mode_order), len(m.mode_order) == 7)
    chk_true('same number of equations in every mode (%d)' % counts[m.mode_order[0]],
             len(set(counts.values())) == 1)
    orders = {tuple('law' if lhs in ('v', 'i') else lhs for lhs, rhs in md['eqs']) for md in m.modes.values()}
    chk_true('same order of the equations in every mode: law, p_abs, p_f, u, st',
             orders == {('law', 'p_abs', 'p_f', 'u', 'st')})
    n_eq = len(m.common) - 1 + counts[m.mode_order[0]]          # the equation of the output M is not counted
    chk_true('equations (%d) = variables (%d: %s)' % (n_eq, len(m.var), ' '.join(m.var)), n_eq == len(m.var))
    chk_true('differential equations for E and E_f', set(m.der) == {'E', 'E_f'})
    names = set(m.mode_order)
    chk_true('%d transitions between declared modes' % len(m.trans),
             all(a in names and b in names for a, b, _, _ in m.trans))
    if m.initial:
        chk_true('initial mode declared: %s' % ', '.join(n for n, _ in m.initial),
                 all(n in names for n, _ in m.initial))
    else:
        first = [(b, t) for a, b, t, _ in m.trans if a == m.mode_order[0]][0]
        chk_true('no initial section: starts in %s, and its first transition is to %s when %s'
                 % (m.mode_order[0], first[0], first[1]),
                 m.mode_order[0] == 'CLOSED' and first[0] == 'OPEN' and first[1].replace(' ', '') == 'G<=Vth')
    ui = [p.strip() for _, lst in m.ui for p in lst.split(',')]
    chk_true('dialog layout lists the %d parameters once' % len(m.par_order), sorted(ui) == sorted(m.par_order))
    reach = {m.mode_order[0]} | {n for n, _ in m.initial}
    for _ in range(len(names)):
        reach |= {b for a, b, _, _ in m.trans if a in reach}
    chk_true('every mode can be reached', reach == names)
    ns = m.namespace()
    codes = {name: eval(m.cm[name][1]['st'], ns) for name in m.mode_order}
    chk_true('state codes M(1): ' + ', '.join('%s %g' % (k, v) for k, v in codes.items()),
             [codes[k] for k in m.mode_order] == [0, 0, 1, 2, 3, 4, 5])

    # static characteristic of every mode: the current rises with the voltage, the breaker
    # absorbs power (v*i >= 0) and the powers p_abs and p_f never exceed it
    ns.update(m.evar)
    ns.update(time=0.0, E=0.0, E_f=0.0, u_o=ns['Vcl'], u_f=ns['Vcl'])
    ok_mono, ok_pass, ok_split = True, True, True
    for name in m.mode_order:
        law, expl = m.cm[name]
        for _n, c in m.inter_state:
            ns[_n] = eval(c, ns)
        ns['u'] = eval(expl['u'], ns)
        last = -math.inf
        for v in np.linspace(-3 * ns['Vcl'], 3 * ns['Vcl'], 1201):
            ns['v'] = float(v)
            if law[0] == 'v':
                ns['i'] = 1.0
                ns['i'] = ns['v'] / eval(law[1], ns)
            for _n, c in m.inter_alg:
                ns[_n] = eval(c, ns)
            if law[0] == 'i':
                ns['i'] = eval(law[1], ns)
            pw = ns['v'] * ns['i']
            pa, pf = eval(expl['p_abs'], ns), eval(expl['p_f'], ns)
            ok_mono &= ns['i'] > last
            ok_pass &= pw >= 0 and pa >= 0 and pf >= 0
            ok_split &= pw - pa - pf >= -1e-9 * max(1.0, pw)
            last = ns['i']
    chk_true('every mode: the current rises with the voltage (-3 to 3 times the clamp level)', ok_mono)
    chk_true('every mode: v*i >= 0, p_abs >= 0, p_f >= 0 (passive)', ok_pass)
    chk_true('every mode: p_abs + p_f <= v*i (the rest is the loss in Ron or Goff)', ok_split)


def bench(m, t_open=8e-3, **kw):
    """The bench of the notes: 3 kV, 0.8 Ohm, 2 mH, closed at 0 and opened at t_open."""
    return Sim(m, G=((0.0, 1.0), (t_open, 0.0)), **kw)


def losses_ok(s):
    """The power that is neither in the clamp nor in the failure is never negative."""
    return float(s.loss.min()) >= -1e-6


def part_b(m):
    print('\nB. Opening within the rating: 3 kV, 0.8 Ohm, 2 mH, closed at 0, opened at 8 ms')
    p = m.namespace()
    Vs, R, L, t_open = 3000.0, 0.8, 2e-3, 8e-3
    s = bench(m).run(14e-3)
    I0 = rl_closed(Vs, R + p['Ron'], L, t_open)
    u = p['Vcl']
    cf = Cond(Vs, R, L, I0, u, 0.0, p['Rcl'], p['Goff'])
    tz = cf.t_stop()
    E = cf.energy(tz)
    EL = 0.5 * L * I0 ** 2
    k_open = s.log['mode'].index('OPEN')
    chk('current at the opening [A]', s.i[k_open], I0, 1e-7 * I0)
    chk('crest voltage [V] = k_cl*Vnom + Rcl*I0', s.v.max(), float(cf.v(0.0)), 1e-6)
    chk('crest voltage over Vnom', s.v.max() / p['Vnom'], p['k_cl'], 2e-3)
    chk('clearing time [ms]', (s.t_kink('OPEN') - t_open) * 1e3, tz * 1e3, 1e-7)
    chk('energy absorbed by the clamp E [J]', s.E[-1], E, 1e-7 * E)
    print('   inductor energy at the opening 0.5 L I0^2 = %.1f J: the clamp takes %.4f times that'
          % (EL, s.E[-1] / EL))
    chk('voltage left on the open breaker [V]', s.v[-1], Vs / (1 + p['Goff'] * R), 1e-3)
    chk('state at the end (1 = open)', s.st[-1], 1, 0)
    chk('energy balance of the run (relative)', s.balance(), 0, 1e-8)
    chk_true('losses in Ron and Goff never negative', losses_ok(s))
    ref = {'nominal': dict(I0=s.i[k_open], vpk=s.v.max(), tclear=s.t_kink('OPEN') - t_open, E=s.E[-1], st=s.st[-1])}

    print('   clamp factor, lossless circuit (R = 0, Vs = Vnom, 3600 A): E/(0.5 L I0^2) = k/(k - 1),')
    print('   clearing time L I0/((k - 1) Vnom); and the same openings on the bench (0.8 Ohm)')
    rows = []
    EL = 0.5 * L * 3600.0 ** 2
    for k in (1.5, 2.0, 2.5):
        sk = Sim(m, G=((0.0, 0.0),), i0=3600.0, R=1e-9, k_cl=k, E0=1e9, Rcl=1e-6, Goff=1e-12).run(6e-3)
        chk('k_cl = %.1f: E / (0.5 L I0^2), R = 0' % k, sk.E[-1] / EL, k / (k - 1), 1e-5 * k / (k - 1))
        chk('k_cl = %.1f: clearing time [ms], R = 0' % k, sk.t_kink('OPEN') * 1e3,
            L * 3600.0 / ((k - 1) * 3000.0) * 1e3, 1e-5 * L * 3600.0 / ((k - 1) * 3000.0) * 1e3)
        sb = Sim(m, G=((0.0, 0.0),), i0=3600.0, k_cl=k, E0=1e9).run(8e-3)
        cb = Cond(Vs, R, L, 3600.0, k * p['Vnom'], 0.0, p['Rcl'], p['Goff'])
        chk('k_cl = %.1f: E / (0.5 L I0^2), 0.8 Ohm' % k, sb.E[-1] / EL, cb.energy(cb.t_stop()) / EL, 1e-7)
        rows.append((k, sk.E[-1] / EL, sk.t_kink('OPEN') * 1e3, sb.E[-1] / EL, sb.t_kink('OPEN') * 1e3, sb.v.max()))
    print('   k_cl   E/EL (R = 0)   t_clear ms (R = 0)   E/EL (0.8 Ohm)   t_clear ms (0.8 Ohm)   crest V')
    for r in rows:
        print('   %.1f    %8.4f       %8.4f             %8.4f         %8.4f             %8.1f' % r)

    s0 = Sim(m, G=((0.0, 0.0), (2e-3, 1.0))).run(4e-3)
    chk('command low at the start: open at t = 0 (state 1)', s0.st[0], 1, 0)
    chk('  current before the closing at 2 ms [A] = Goff*Vs', s0.i[int(np.searchsorted(s0.t, 2e-3)) - 1],
        p['Goff'] * Vs / (1 + p['Goff'] * R), 1e-9)
    chk('  current 2 ms after the closing [A]', s0.i[-1], rl_closed(Vs, R + p['Ron'], L, 2e-3), 1e-2)
    ref['start_open'] = dict(i_end=s0.i[-1], st0=s0.st[0], st=s0.st[-1])

    sn = bench(m, Vs=-3000.0).run(14e-3)
    chk('reversed source: crest voltage [V]', sn.v.min(), -s.v.max(), 1e-6)
    chk('reversed source: energy [J]', sn.E[-1], s.E[-1], 1e-6)
    chk('reversed source: energy balance (relative)', sn.balance(), 0, 1e-8)
    ref['nominal_neg'] = dict(vpk=sn.v.min(), E=sn.E[-1], st=sn.st[-1])
    return ref, s, rows


def part_c(m):
    print('\nC. Overload and failure: E0 = 5 kJ, kE = 2 (threshold 10 kJ), same bench')
    p = m.namespace(E0=5e3)
    Vs, R, L, t_open = 3000.0, 0.8, 2e-3, 8e-3
    I0 = rl_closed(Vs, R + p['Ron'], L, t_open)
    u, S, Rcl, Goff = p['Vcl'], p['dvdt_arc'], p['Rcl'], p['Goff']
    ref = {}
    runs = {}

    # ---- arc, then open circuit (no adjacent element)
    s = bench(m, E0=5e3).run(14e-3)
    cf = Cond(Vs, R, L, I0, u, 0.0, Rcl, Goff)
    tf = cf.t_energy(p['E_fail'])
    i_f = float(cf.i(tf))
    arc = Cond(Vs, R, L, i_f, u, S, Rcl, Goff)
    tx = arc.t_stop()
    print('   arc, then open circuit (dvdt_arc = %g V/us)' % (S / 1e6))
    t_arc0 = s.when('OPEN', 'ARC')
    t_arc1 = s.when('ARC', 'FAILED_OPEN')
    k_arc = s.log['mode'].index('ARC')
    chk('failure: time after the opening [ms]', (t_arc0 - t_open) * 1e3, tf * 1e3, 1e-7)
    chk('failure: current [A]', s.i[k_arc], i_f, 1e-7 * i_f)
    chk('failure: energy in the clamp [J] = kE*E0', s.E[-1], p['E_fail'], 1e-6)
    chk('arc: duration [ms]', (t_arc1 - t_arc0) * 1e3, tx * 1e3, 1e-7)
    chk('arc: level when it goes out [V] = u + dvdt_arc*duration', s.u[-1], float(arc.u(tx)), 1e-4)
    chk('arc: energy E_f [J]', s.E_f[-1], arc.energy(tx), 1e-6 * arc.energy(tx))
    chk('peak voltage on the breaker [V]', s.v.max(), float(arc.v(tx)), 0.5)
    chk('state at the end (4 = failed open)', s.st[-1], 4, 0)
    chk('energy balance (relative)', s.balance(), 0, 1e-8)
    chk_true('losses in Ron and Goff never negative', losses_ok(s))
    print('   without anything next to the breaker the voltage runs to %.1f kV (%.1f times Vnom) in %.0f us'
          % (s.v.max() / 1e3, s.v.max() / p['Vnom'], (t_arc1 - t_arc0) * 1e6))
    ref['open'] = dict(tf=t_arc0 - t_open, tarc=t_arc1 - t_arc0, vpk=s.v.max(), E=s.E[-1], Ef=s.E_f[-1], st=s.st[-1])
    runs['open'] = s

    # ---- the same with an element next to the breaker that avalanches at 7.5 kV
    adj = Adjacent()
    sa = bench(m, E0=5e3, adj=adj).run(14e-3)
    print('   with an element in parallel that avalanches at %g kV (R_av = %g mOhm)' % (adj.V_av / 1e3, adj.R_av * 1e3))
    E_adj = sa.y[3]
    ta0, ta1 = sa.when('OPEN', 'ARC'), sa.when('ARC', 'FAILED_OPEN')
    chk('failure: time after the opening [ms] (as without the element)', (ta0 - t_open) * 1e3, tf * 1e3, 1e-6)
    # the arc alone until its voltage reaches V_av, then the element takes the current over
    t1 = bisect(lambda t: float(arc.v(t)) - adj.V_av, 0.0, tx)
    i1 = float(arc.i(t1))
    chk('arc: time to reach the avalanche voltage [us]', (sa.t_kink('ARC', 0) - ta0) * 1e6, t1 * 1e6, 1e-4)
    t_com = (adj.R_av + Rcl) * i1 / S
    chk('arc: duration [us] = rise to V_av + commutation (R_av + Rcl)*i/dvdt_arc', (ta1 - ta0) * 1e6,
        (t1 + t_com) * 1e6, 0.02)
    chk('peak voltage [V] = V_av + R_av*i: clamped by the adjacent element', sa.v.max(), adj.V_av + adj.R_av * i1, 5.0)
    chk_true('  the breaker voltage goes above the avalanche voltage of the element', sa.v.max() > adj.V_av)
    cadj = Cond(Vs, R, L, i1, adj.V_av, 0.0, adj.R_av, adj.G_off + Goff)
    chk('energy in the adjacent element [J] against the clamp closed form at V_av', E_adj,
        cadj.energy(cadj.t_stop()), 5e-3 * E_adj)
    chk('arc: energy E_f [J] against the arc alone up to V_av', sa.E_f[-1], arc.energy(t1), 0.05 * arc.energy(t1))
    print('   energy after the failure: adjacent element %.0f J, arc %.0f J (clamp before the failure %.0f J)'
          % (E_adj, sa.E_f[-1], sa.E[-1]))
    chk('state at the end (4 = failed open)', sa.st[-1], 4, 0)
    chk('energy balance (relative)', sa.balance(), 0, 1e-8)
    ref['open_adj'] = dict(tarc=ta1 - ta0, vpk=sa.v.max(), E=sa.E[-1], Ef=sa.E_f[-1], Eadj=E_adj, st=sa.st[-1])
    runs['open_adj'] = sa

    # ---- welded
    sw = bench(m, E0=5e3, fail_mode='short_circuit').run(20e-3)
    print('   short circuit (welded)')
    t_w = sw.when('OPEN', 'FAILED_SHORT')
    chk('failure: time after the opening [ms]', (t_w - t_open) * 1e3, tf * 1e3, 1e-7)
    Rw = R + p['Rfs']
    i_end = Vs / Rw + (i_f - Vs / Rw) * math.exp(-(20e-3 - t_w) * Rw / L)
    chk('current at 20 ms [A]: back towards Vs/(R + Rfs)', sw.i[-1], i_end, 1e-7 * i_end)
    chk('voltage at 20 ms [V] = Rfs*i', sw.v[-1], p['Rfs'] * i_end, 1e-6)
    chk('state at the end (5 = failed short)', sw.st[-1], 5, 0)
    chk('energy balance (relative)', sw.balance(), 0, 1e-8)
    ref['short'] = dict(tf=t_w - t_open, i_end=sw.i[-1], E=sw.E[-1], Ef=sw.E_f[-1], st=sw.st[-1])
    runs['short'] = sw

    # ---- welded, then open on the Joule integral
    I2t = 1e5
    so = bench(m, E0=5e3, fail_mode='short_then_open', I2t_fs=I2t).run(30e-3)
    print('   short circuit, then arc and open circuit (I2t_fs = %g A^2 s)' % I2t)
    t_w = so.when('OPEN', 'FAILED_SHORT')
    t_a = so.when('FAILED_SHORT', 'ARC')
    t_o = so.when('ARC', 'FAILED_OPEN')
    iw, tauw = Vs / Rw, L / Rw

    def joule(t):                      # integral of i^2 for i = iw + (i_f - iw) exp(-t/tauw)
        A = i_f - iw
        ex = math.exp(-t / tauw)
        return iw ** 2 * t + 2 * iw * A * tauw * (1 - ex) + A ** 2 * tauw / 2 * (1 - ex ** 2)
    t_fuse = bisect(lambda t: joule(t) - I2t, 0.0, 0.1)
    chk('welded for [ms]: Joule integral = I2t_fs', (t_a - t_w) * 1e3, t_fuse * 1e3, 1e-7)
    i_a = iw + (i_f - iw) * math.exp(-t_fuse / tauw)
    arc2 = Cond(Vs, R, L, i_a, 0.0, S, Rcl, Goff)
    tx2 = arc2.t_stop()
    chk('arc from zero volts: duration [ms]', (t_o - t_a) * 1e3, tx2 * 1e3, 1e-7)
    chk('arc: level when it goes out [V]', so.u[-1], float(arc2.u(tx2)), 1e-4)
    chk('energy after the failure E_f [J] = Rfs*I2t_fs + arc', so.E_f[-1], p['Rfs'] * I2t + arc2.energy(tx2),
        1e-6 * arc2.energy(tx2))
    chk('state at the end (4 = failed open)', so.st[-1], 4, 0)
    chk('energy balance (relative)', so.balance(), 0, 1e-8)
    ref['short_open'] = dict(tw=t_a - t_w, tarc=t_o - t_a, vpk=so.v.max(), Ef=so.E_f[-1], st=so.st[-1])
    runs['short_open'] = so

    # ---- clamp level that rises with the overload
    sr = bench(m, E0=5e3, kV=1.25).run(14e-3)
    print('   clamp level rising with the overload: kV = 1.25 (6 kV up to 5 kJ, 7.5 kV at 10 kJ)')
    k_arc = sr.log['mode'].index('ARC')
    tr0 = sr.when('OPEN', 'ARC')
    chk('clamp level at the failure [V] = kV*k_cl*Vnom', sr.u[k_arc - 1], 1.25 * u, 1e-4)
    k5 = int(np.argmin(np.abs(sr.E[:k_arc] - 7.5e3)))
    chk('clamp level at E = 7.5 kJ [V]: half way', sr.u[k5], u * (1 + 0.25 * (sr.E[k5] - 5e3) / 5e3), 1e-6)
    t_e0 = cf.t_energy(p['E0'])
    chk('the level starts to rise when E = E0 [ms after the opening]', (sr.t_kink('OPEN', 0) - t_open) * 1e3,
        t_e0 * 1e3, 1e-7)
    chk('energy in the clamp at the end [J] = kE*E0', sr.E[-1], p['E_fail'], 1e-6)
    chk_true('  the failure comes earlier than with the flat clamp (%.4f ms against %.4f ms)'
             % ((tr0 - t_open) * 1e3, tf * 1e3), tr0 - t_open < tf)
    chk('state at the end (4 = failed open)', sr.st[-1], 4, 0)
    chk('energy balance (relative)', sr.balance(), 0, 1e-8)
    ref['rising'] = dict(tf=tr0 - t_open, tarc=sr.when('ARC', 'FAILED_OPEN') - tr0, vpk=sr.v.max(), Ef=sr.E_f[-1],
                         st=sr.st[-1])
    runs['rising'] = sr

    # ---- failure exactly at the nominal energy (kE = 1) and no failure at all
    s1 = bench(m, E0=10e3, kE=1.0).run(14e-3)
    chk('kE = 1, E0 = 10 kJ: same failure instant as kE = 2, E0 = 5 kJ [ms]',
        (s1.when('OPEN', 'ARC') - t_open) * 1e3, tf * 1e3, 1e-7)
    sn = bench(m, E0=5e3, fail_mode='none').run(14e-3)
    chk('no failure: energy in the clamp [J] (%.2f times E0)' % (sn.E[-1] / 5e3), sn.E[-1],
        cf.energy(cf.t_stop()), 1e-7 * sn.E[-1])
    chk('no failure: state at the end (1 = open)', sn.st[-1], 1, 0)
    ref['none'] = dict(E=sn.E[-1], st=sn.st[-1])

    # ---- sharing of the energy against the rate of rise of the arc voltage
    print('   energy after the failure against dvdt_arc (adjacent element at 7.5 kV)')
    print('   dvdt_arc V/us   arc E_f J   adjacent J   share of the adjacent   peak V   arc us')
    share = []
    for Sx in (0.3, 1.0, 3.0, 10.0, 30.0, 100.0, 300.0, 1000.0):
        ss = bench(m, E0=5e3, adj=Adjacent(), dvdt_arc=Sx * 1e6).run(14e-3)
        Ea, Ef = ss.y[3], ss.E_f[-1]
        share.append((Sx, Ef, Ea, Ea / (Ea + Ef), ss.v.max(),
                      (ss.when('ARC', 'FAILED_OPEN') - ss.when('OPEN', 'ARC')) * 1e6))
        print('   %8.1f     %9.1f   %9.1f        %6.4f          %8.1f  %8.2f' % share[-1])
        if not abs(ss.balance()) < 1e-8 or ss.st[-1] != 4:
            chk_true('  dvdt_arc = %g V/us: energy balance and final state' % Sx, False)
    chk_true('  the share of the adjacent element grows with dvdt_arc',
             all(share[k + 1][3] >= share[k][3] for k in range(len(share) - 1)))
    chk('  at 1000 V/us the adjacent element takes nearly everything (share)', share[-1][3], 1.0, 0.01)
    chk('  at 0.3 V/us the arc keeps everything: the element never avalanches (share)', share[0][3], 0.0, 1e-4)
    return ref, runs, share


def part_d(m):
    print('\nD. Internal overcurrent trip and cooling of the absorber')
    p = m.namespace()
    Vs, R, L = 3000.0, 0.1, 0.5e-3
    s = Sim(m, Vs=Vs, R=R, L=L, G=((0.0, 1.0),), trip='on').run(6e-3)
    Rc = R + p['Ron']
    t_det = -L / Rc * math.log(1 - p['I_trip'] * Rc / Vs)
    chk('fault 3 kV, 0.1 Ohm, 0.5 mH: detection at I_trip = 5 kA [ms]', s.when('CLOSED', 'DETECT') * 1e3, t_det * 1e3, 1e-7)
    chk('opening after t_trip [us]', (s.when('DETECT', 'TRIPPED') - s.when('CLOSED', 'DETECT')) * 1e6,
        p['t_trip'] * 1e6, 1e-6)
    i_pk = rl_closed(Vs, Rc, L, t_det + p['t_trip'])
    chk('peak current [A]', s.i.max(), i_pk, 1e-7 * i_pk)
    cf = Cond(Vs, R, L, i_pk, p['Vcl'], 0.0, p['Rcl'], p['Goff'])
    chk('energy absorbed [J]', s.E[-1], cf.energy(cf.t_stop()), 1e-7 * s.E[-1])
    chk('state at the end (2 = open after an internal trip)', s.st[-1], 2, 0)
    chk('energy balance (relative)', s.balance(), 0, 1e-8)
    ref = {'trip': dict(tdet=s.when('CLOSED', 'DETECT'), ipk=s.i.max(), E=s.E[-1], st=s.st[-1])}
    s2 = Sim(m, Vs=Vs, R=R, L=L, G=((0.0, 1.0), (6e-3, 0.0), (7e-3, 1.0)), trip='on').run(9e-3)
    chk('command low after the trip: state 1 (open)', s2.st[int(np.searchsorted(s2.t, 6.5e-3))], 1, 0)
    chk('command high again: closes, and trips again after the same time [ms]',
        (s2.when('CLOSED', 'DETECT', 1) - 7e-3) * 1e3, t_det * 1e3, 1e-4)
    chk('  state at the end (2)', s2.st[-1], 2, 0)
    s3 = Sim(m, Vs=Vs, R=R, L=L, G=((0.0, 1.0),)).run(3e-3)
    chk('trip = off: stays closed, current at 3 ms [A]', s3.i[-1], rl_closed(Vs, Rc, L, 3e-3), 1e-4)
    s4 = Sim(m, Vs=Vs, R=R, L=L, G=((0.0, 1.0), (0.5e-3, 0.0)), trip='on').run(3e-3)
    chk('command low before the trip level: opened by the command (state 1)', s4.st[-1], 1, 0)

    tau_c = 20e-3
    G2 = ((0.0, 1.0), (8e-3, 0.0), (30e-3, 1.0), (38e-3, 0.0))
    sc = Sim(m, G=G2, tau_c=tau_c).run(46e-3)
    sa = Sim(m, G=G2).run(46e-3)
    k30 = int(np.searchsorted(sc.t, 30e-3))
    k14 = int(np.searchsorted(sc.t, 14e-3))
    chk('cooling, tau_c = 20 ms: E at 30 ms over E at 14 ms', sc.E[k30] / sc.E[k14], math.exp(-(sc.t[k30] - sc.t[k14]) / tau_c), 1e-9)
    chk_true('  two openings, adiabatic: %.0f J at the end, twice one opening, no failure below %.0f J'
             % (sa.E[-1], p['E_fail']), abs(sa.E[-1] / sa.E[k14] - 2) < 1e-3 and sa.st[-1] == 1)
    chk_true('  two openings, tau_c = 20 ms: %.0f J at the end' % sc.E[-1], sc.E[-1] < sa.E[-1])
    s5 = Sim(m, G=((0.0, 1.0), (8e-3, 0.0), (30e-3, 1.0), (38e-3, 0.0), (60e-3, 1.0), (68e-3, 0.0))).run(76e-3)
    chk('three openings, adiabatic: the third one fails (state 4)', s5.st[-1], 4, 0)
    chk('  energy in the clamp at the end [J] = kE*E0', s5.E[-1], p['E_fail'], 1e-6)
    ref['cooling'] = dict(E30=sc.E[k30], Eend=sc.E[-1], st=sc.st[-1])
    ref['two_shots'] = dict(Eend=sa.E[-1], st=sa.st[-1])
    return ref


def opening_energy(p, Vs, R=0.8, L=2e-3, t_on=8e-3):
    """Closed form: current after t_on on the source Vs and energy of the opening that follows."""
    I0 = rl_closed(Vs, R + p['Ron'], L, t_on)
    cf = Cond(Vs, R, L, I0, p['Vcl'], 0.0, p['Rcl'], p['Goff'])
    tz = cf.t_stop()
    return I0, cf.energy(tz), tz


def part_e(m):
    print('\nE. Raising the source voltage until the breaker fails (defaults: E0 = 20 kJ, kE = 2, clamp at 6 kV)')
    p = m.namespace()
    v_e0 = bisect(lambda V: opening_energy(p, V)[1] - p['E0'], 1000.0, 5500.0)
    v_fail = bisect(lambda V: opening_energy(p, V)[1] - p['E_fail'], 1000.0, 5500.0)
    print('   closed form: the opening takes E0 = %.0f kJ at Vs = %.1f V (%.3f Vnom) and kE*E0 = %.0f kJ at %.1f V (%.3f Vnom)'
          % (p['E0'] / 1e3, v_e0, v_e0 / p['Vnom'], p['E_fail'] / 1e3, v_fail, v_fail / p['Vnom']))
    print('   Vs V     I0 A      E closed form J   E simulated J   state at the end')
    sweep = []
    ref = {}
    for Vs in (2000.0, 3000.0, v_e0, 3600.0, 0.995 * v_fail, 1.005 * v_fail, 4200.0):
        I0, E, tz = opening_energy(p, Vs)
        s = bench(m, Vs=Vs).run(16e-3)
        sweep.append((Vs, I0, E, s.E[-1], s.st[-1], s.v.max()))
        if Vs == 0.995 * v_fail:
            ref['source_below'] = dict(Vs=Vs, E=s.E[-1], st=s.st[-1])
        if Vs == 1.005 * v_fail:
            ref['source_above'] = dict(Vs=Vs, tf=s.when('OPEN', 'ARC') - 8e-3, vpk=s.v.max(), E=s.E[-1],
                                       Ef=s.E_f[-1], st=s.st[-1])
        print('   %7.1f  %7.1f   %12.1f      %12.1f       %d' % sweep[-1][:5])
        if E < p['E_fail']:
            chk('Vs = %.1f V: energy [J] as the closed form, breaker open and healthy' % Vs, s.E[-1], E, 1e-7 * E)
            chk('  state at the end (1)', s.st[-1], 1, 0)
        else:
            chk('Vs = %.1f V: the clamp stops at kE*E0 [J] and the breaker fails' % Vs, s.E[-1], p['E_fail'], 1e-6)
            chk('  state at the end (4 = failed open)', s.st[-1], 4, 0)
        chk('  energy balance (relative)', s.balance(), 0, 1e-8)
    chk_true('the breaker fails just above %.1f V and not just below' % v_fail,
             sweep[4][4] == 1 and sweep[5][4] == 4)
    return dict(v_e0=v_e0, v_fail=v_fail, sweep=sweep, ref=ref)


def write_figures(folder, s_nom, rows, runs, share, m, vs=None):
    os.makedirs(folder, exist_ok=True)

    def table(name, s, t0, t1, n=600):
        keep = [k for k in range(len(s.t)) if t0 <= s.t[k] <= t1]
        # thin out the smooth parts, keep every point next to a jump or to a change of state
        step = max(1, len(keep) // n)
        jump = {k for k in keep if k > 0 and (abs(s.v[k] - s.v[k - 1]) > 30 or s.st[k] != s.st[k - 1]
                                              or s.t[k] - s.t[k - 1] < 0.5 * s.h)}
        sel = sorted(set(keep[::step]) | jump | {k - 1 for k in jump} | {min(k + 1, keep[-1]) for k in jump}
                     | {keep[-1]})
        with open(os.path.join(folder, name), 'w') as f:
            f.write('t_ms i_kA v_kV E_kJ u_kV st Ef_kJ iadj_kA\n')
            for k in sel:
                f.write('%.7f %.6f %.6f %.6f %.6f %g %.6f %.6f\n'
                        % (s.t[k] * 1e3, s.i[k] / 1e3, s.v[k] / 1e3, s.E[k] / 1e3, s.u[k] / 1e3, s.st[k],
                           s.E_f[k] / 1e3, s.i_adj[k] / 1e3))
    table('nominal.dat', s_nom, 7.5e-3, 10.5e-3)
    table('fail_open.dat', runs['open'], 7.5e-3, 10.5e-3)
    table('fail_open_adj.dat', runs['open_adj'], 7.5e-3, 10.5e-3)
    table('fail_open_adj_zoom.dat', runs['open_adj'], runs['open_adj'].when('OPEN', 'ARC') - 20e-6,
          runs['open_adj'].when('OPEN', 'ARC') + 60e-6, n=2000)
    table('fail_short.dat', runs['short'], 7.5e-3, 20e-3)
    table('fail_short_open.dat', runs['short_open'], 7.5e-3, 24e-3)
    table('rising.dat', runs['rising'], 7.5e-3, 10.5e-3)
    with open(os.path.join(folder, 'share.dat'), 'w') as f:
        f.write('dvdt Ef_kJ Eadj_kJ share vpk_kV tarc_us\n')
        for Sx, Ef, Ea, sh, vpk, ta in share:
            f.write('%g %.6f %.6f %.6f %.6f %.4f\n' % (Sx, Ef / 1e3, Ea / 1e3, sh, vpk / 1e3, ta))
    with open(os.path.join(folder, 'clamp_factor.dat'), 'w') as f:
        f.write('k EoverEL tclear_pu\n')
        for k in np.linspace(1.2, 3.0, 91):
            f.write('%.4f %.6f %.6f\n' % (k, k / (k - 1), 1 / (k - 1)))
    if vs is not None:
        p = m.namespace()
        with open(os.path.join(folder, 'energy_vs_source.dat'), 'w') as f:
            f.write('Vs_kV I0_kA E_kJ EL_kJ tclear_ms\n')
            for V in np.linspace(1000.0, 5200.0, 85):
                I0, E, tz = opening_energy(p, float(V))
                f.write('%.4f %.6f %.6f %.6f %.6f\n' % (V / 1e3, I0 / 1e3, E / 1e3, 0.5 * 2e-3 * I0 ** 2 / 1e3, tz * 1e3))
        with open(os.path.join(folder, 'energy_vs_source_points.dat'), 'w') as f:
            f.write('Vs_kV E_kJ st vpk_kV\n')
            for Vs_, I0, E, Es, st, vpk in vs['sweep']:
                f.write('%.4f %.6f %g %.6f\n' % (Vs_ / 1e3, Es / 1e3, st, vpk / 1e3))
    with open(os.path.join(folder, 'clamp_factor_points.dat'), 'w') as f:
        f.write('k EoverEL tclear_ms EoverEL_R tclear_ms_R crest_V\n')
        for r in rows:
            f.write('%.2f %.6f %.6f %.6f %.6f %.2f\n' % r)
    print('\nfigure data written to %s' % folder)


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    figures = None
    if '--figures' in argv:
        figures = argv[argv.index('--figures') + 1]
        args = [a for a in args if a != figures]
    path = args[0] if args else None
    if path is None:
        for cand in (os.path.join(HERE, 'sscb.ssc'), os.path.join(HERE, '..', 'ssc', 'sscb.ssc')):
            if os.path.exists(cand):
                path = cand
                break
    assert path and os.path.exists(path), 'sscb.ssc not found: give its path as first argument'
    m = Model(path)
    print('check_sscb: %s' % os.path.basename(path))
    print('defaults: ' + ', '.join('%s = %s' % (k, ('%g' % v) if not isinstance(v, str) else v)
                                    for k, v in m.par.items()))
    part_a(m)
    ref_b, s_nom, rows = part_b(m)
    ref_c, runs, share = part_c(m)
    ref_d = part_d(m)
    vs = part_e(m)
    ref = {}
    ref.update(ref_b)
    ref.update(ref_c)
    ref.update(ref_d)
    ref.update(vs['ref'])
    print('\nF. Reference values for test_sscb.m (SI units)')
    for case in ref:
        print('   ref.%-12s = struct(%s);' % (case, ', '.join("'%s', %.8g" % kv for kv in ref[case].items())))
    if figures:
        write_figures(figures, s_nom, rows, runs, share, m, vs)
    print('\n%d checks, %d failed' % (nchk, nfail))
    print('ALL CHECKS PASSED' if nfail == 0 else '%d CHECK(S) FAILED' % nfail)
    return nfail


if __name__ == '__main__':
    sys.exit(1 if main(sys.argv[1:]) else 0)
