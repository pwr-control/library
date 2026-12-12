#!/usr/bin/env python3
"""Checks of igbt_dyn_2.igbt_dyn_2 (behavioural IGBT for switching transients, charge based).

Pure Python (numpy only, no Simscape). The laws of the block are not retyped: igbt_dyn_2.ssc is
read, its parameters and its intermediates (conduction law, off state and avalanche, charge laws)
are translated to Python expressions and evaluated as they are written, and its equations are
compared with the ones this script integrates. The diode of the test circuit is the library
component ../+diode_rr/diode_rr.ssc, read in the same way. The test circuit is the double pulse
test of the datasheets, with the load as an ideal current source:

        VCC+ --- Ls --- P ---+-----------+
                             |           |
                           I0 (down)    D (cathode on P)
                             |           |
                             +---- C ----+
                                   |
        driver -- Rg(ext) -- G --[ IGBT ]
                                   |
        VCC- --------------------- E   (reference)

  A. structure of igbt_dyn_2.ssc: ports, parameters, variables, the equations are the expected
     ones, no if, no events;
  B. conduction: the current is exactly zero at vce = 0 and has the sign of vce (also with a tail
     current left), the static curve is ich0 and it is monotonic, saturation and linear region
     against the square law, the output and the transfer characteristic against the datasheet;
     what the first version igbt_dyn gives at vce = 0 (its laws are read from
     ../+igbt_dyn/igbt_dyn.ssc);
  C. charges: their derivatives are the incremental capacitances of the header, the capacitance
     matrix is positive definite (index 1), small-signal capacitances against the datasheet;
  D. double pulse test at the datasheet point (3600 V, 1000 A, 150 nH, +-15 V, RG(off) 39 Ohm,
     RG(on) 4.3 Ohm), turn-off and turn-on, with the datasheet definitions of times and energies
     (IEC 60747-9, levels of VGE referred to 0 V): model against datasheet, charge of the gate,
     energy balance (energy at the terminals = heat + change of the stored energy), no negative
     dissipation at any instant; the first version igbt_dyn in the same test against igbt_dyn_2
     with Vk = 0 and Cgen = Cge;
  E. gate charge test (constant gate current) against the gate charge curve of the datasheet;
  F. fixed step, backward Euler, as the Simscape local solver takes the block: the values at 10 ns
     ... 1 us against the reference, and the same runs with the capacitances written as
     C(v)*dv/dt, the voltages as states: the charge is no longer conserved; the advance of one
     step that comes from the command being taken at the end of the step;
  G. trends away from the fitted point (collector current, gate resistances) against the curves
     of the datasheet: where the model follows them and where it does not;
  H. reference values of the cases that test_igbt_dyn_2.m runs in Simscape;
  I. the library ../igbt_dyn_2_lib.slx is the one that ssc_build writes from this file: block
     name, ports, description (the header comment of the file), parameters with their defaults
     and units, variables. After a change to the component, also to its header, the check fails
     until the library is built again (ssc_build igbt_dyn_2 in the folder above, in MATLAB).

Run:  python3 check_igbt_dyn_2.py [folder of igbt_dyn_2.ssc] [--figures DIR] [--quick]
With --figures the curves and the waveforms of the note are written to DIR as tables. With
--quick the long runs are left out: the first version in the test (part D), parts E and G, and
in part F the runs with C(v)*dv/dt, the advance and the steps that test_igbt_dyn_2.m does not
use. The output of a run without arguments is kept in check_igbt_dyn_2_output.txt (about two
minutes). With a folder, the test file and the library
are checked only if they are next to it, and the components of the other packages (diode_rr,
igbt_dyn) are looked for next to it and then in this library.

Integration: the unknowns of a step are the six states of the circuit (current of Ls, vce, vge at
the chip, junction voltage and stored charge of the diode, tail current); the differential
quantities are the charges, as in the block. Newton with a numerical jacobian and a line search.
Reference runs: an L-stable SDIRK method of order 4 with a step of 2 ns; the same run with 4 ns
gives the error of the reference. Fixed-step runs: backward Euler, as the Simscape local solver.

Datasheet: Mitsubishi CM1000HG-130XA, HVM-1097-E (October 2023), values at Tj = 25 degC. The
definitions of the switching times and energies are the ones of the Mitsubishi HVIGBT application
note HVM-0021 (December 2022), section 3.2, as IEC 60747-9:
  td(off)  from 90 % of VGE (13.5 V) to 90 % of IC        tf  from 90 % to 10 % of IC
  td(on)   from 10 % of VGE (1.5 V) to 10 % of IC         tr  from 10 % to 90 % of IC
  Eoff     from 10 % of VCE to 2 % of IC (Eoff(10 %): to 10 % of IC)
  Eon      from 10 % of IC to 2 % of VCE (Eon(10 %): to 10 % of VCE)
  trr      from the zero of the diode current to the line through 90 % and 50 % of Irr
  Qrr      from the zero of the diode current to 2 % of IE (Qrr(10 %): to 10 % of IE)
  Erec     from 10 % of the diode reverse voltage to 2 % of IE (Erec(10 %): to 10 % of IE)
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

# Mitsubishi CM1000HG-130XA, HVM-1097-E, Tj = 25 degC. The values of the curves were read from the
# graphs of the datasheet, pixel by pixel on a 220 dpi image: about 1 % of the full scale.
DS = {
    'out': [(1.5, 215.0), (2.0, 510.0), (2.6, 1000.0), (3.0, 1376.0), (3.55, 1968.0)],    # VGE 15 V: (VCE, IC)
    'transfer': [(10.0, 476.0), (10.5, 705.0), (11.05, 993.0), (11.5, 1255.0), (12.45, 1983.0)],   # VCE = VGE: (VGE, IC)
    'VCEsat': 2.60,                                                                       # 1000 A, 15 V
    'Cies': 152e-9, 'Coes': 6.2e-9, 'Cres': 0.8e-9,                                       # VCE 10 V, VGE 0 V
    'Coes50': 2.7e-9, 'Cres50': 0.35e-9,                                                  # VCE 50 V (graph)
    'caps': [(2.0, 156.0, 17.1, 2.3), (5.0, 153.6, 9.1, 1.18), (10.0, 152.0, 6.2, 0.8), (20.0, 151.2, 4.34, 0.556),
             (50.0, 148.9, 2.7, 0.35)],                                                   # graph: (VCE, Cies, Coes, Cres) in nF
    'QG': 9.9e-6,                                                                         # 3600 V, 1000 A, +-15 V
    'gate_charge': [(0.0, -15.0), (4.7, 0.0), (5.5, 6.05), (5.75, 8.25), (6.0, 9.35), (6.5, 10.4), (7.0, 10.55),
                    (8.0, 11.1), (8.7, 11.4), (9.2, 12.7), (9.9, 15.0), (11.35, 20.0)],   # (uC, V)
    'VCC': 3600.0, 'IC': 1000.0, 'Ls': 150e-9, 'RGon': 4.3, 'RGoff': 39.0, 'VGE': 15.0,
    'td_off': 7.40, 'tf': 0.50, 'Eoff10': 5.50, 'Eoff': 5.90,                            # us, J
    'td_on_max': 1.20, 'tr_max': 0.70,                 # td(on), tr: the datasheet has only the maxima at 150 degC
    'Eon10': 10.5, 'Eon': 11.0,
    'Irr': 1130.0, 'Qrr10': 2200.0, 'Qrr': 2250.0, 'trr': 2.70, 'Erec10': 3.40, 'Erec': 3.60,
    # curves at 125 degC (IC) and 150 degC (RG): used as ratios to the value at the datasheet point
    'Eoff_IC': [(500.0, 4.15), (1000.0, 7.5), (1500.0, 10.85), (2000.0, 14.2)],             # 125 degC
    'Eon_IC': [(500.0, 5.45), (1000.0, 11.0), (1500.0, 18.2), (2000.0, 27.0)],              # 125 degC
    'Eoff_RG': [(39.0, 8.0), (50.0, 8.4), (60.0, 8.9), (70.0, 9.65), (78.0, 10.35)],        # 150 degC
    'Eon_RG': [(4.3, 11.6), (6.0, 13.1), (8.0, 16.35), (8.6, 17.65)],                       # 150 degC
    'tdoff_IC': [(100.0, 12.6), (1000.0, 8.05), (2000.0, 7.0)],                             # 150 degC
    'tf_IC': [(100.0, 1.0), (1000.0, 0.655), (2000.0, 0.58)],                               # 150 degC
}

# diode of the module as a diode_rr (Lauritzen-Ma), from Irr and Qrr of the datasheet at 25 degC
FWD = {'tau': 4.250e-6, 'TM': 3.198e-6, 'N': 2.0, 'Vt': 25.7e-3, 'Rs': 0.79e-3, 'Rr': 1e12, 'Cj0': 40e-9,
       'Vjp': 0.7, 'mg': 0.5}
FWD['Is'] = 2.8e-11*(FWD['tau'] + FWD['TM'])/FWD['tau']


def chk(label, got, expected, tol):
    """One line per check; tol is absolute."""
    global nfail, nchk
    nchk += 1
    ok = abs(got - expected) <= tol          # False for NaN
    if not ok:
        nfail += 1
    print('  %-62s got %12.7g, expected %12.7g (+- %.3g)  %s'
          % (label, got, expected, tol, 'OK' if ok else 'FAIL'))
    return ok


def chk_true(label, cond):
    global nfail, nchk
    nchk += 1
    if not cond:
        nfail += 1
    print('  %-62s %s' % (label, 'OK' if cond else 'FAIL'))
    return cond


def pct(x):
    """Signed value with one decimal for the tables of the note; no sign on a zero."""
    s_ = '%+.1f' % x
    return '0.0' if s_ in ('+0.0', '-0.0') else s_


def info(label, text):
    print('  %-62s %s' % (label, text))


part_first = {}


def part(letter):
    """Start of a part: the number of checks so far, for the count of each part in the note."""
    part_first[letter] = nchk


def part_counts():
    letters = sorted(part_first)
    ends = [part_first[k] for k in letters[1:]] + [nchk]
    return [(k, e - part_first[k]) for k, e in zip(letters, ends)]


# ====================================================================================== .ssc files
def strip_comment(line):
    k = line.find('%')
    return line if k < 0 else line[:k]


def to_python(expr):
    """Simscape expression -> Python expression (values in SI units)."""
    e = re.sub(r"\{\s*([^,{}]+?)\s*,\s*'[^']*'\s*\}", r'(\1)', expr)     # {value, 'unit'} -> (value)
    return e.replace('^', '**').strip()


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
    return [q for q in out + [buf] if q.strip()]


def read_ssc(path):
    """Sections of a .ssc file: public parameters (name -> value, name -> unit), private parameters
    (name -> expression), intermediates (list of name, expression, in the order of the file), the
    names of the variables (and of the ones that are only observed), the equations without the
    assertions, the title (the name of the block), the description (the comment lines after the
    title, as one line), the side of each port, the rows of the outputs, the whole text without
    comments."""
    with open(path, encoding='utf-8') as f:
        raw = f.read()
    lines = [strip_comment(s).rstrip() for s in raw.splitlines()]
    joined = []
    buf = ''
    for s in lines:                          # join the lines that end with "..."
        if s.rstrip().endswith('...'):
            buf += s.rstrip()[:-3] + ' '
        else:
            joined.append(buf + s)
            buf = ''
    text = '\n'.join(joined)
    out = {'text': text, 'par': {}, 'unit': {}, 'private': {}, 'inter': [], 'var': [], 'observe': [],
           'eqs': [], 'asserts': 0, 'title': '', 'desc': '', 'sides': {}, 'rows': {}}

    def blocks(keyword):
        return [(m.group(1) or '', m.group(2)) for m in re.finditer(
            r'^[ \t]*' + keyword + r'[ \t]*(\([^)\n]*\))?[ \t]*\n(.*?)^[ \t]*end[ \t]*$', text, re.S | re.M)]

    for attr, body in blocks('parameters'):
        for stmt in statements(body):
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
        names = re.findall(r'^\s*(\w+)\s*=', body, re.M)
        if 'private' in attr:
            continue
        if 'observe' in attr:
            out['observe'] += names
        else:
            out['var'] += names
    for attr, body in blocks('intermediates'):
        for stmt in statements(body):
            m = re.match(r'\s*(\w+)\s*=\s*(.+)$', stmt.strip(), re.S)
            if m:
                out['inter'].append((m.group(1), to_python(' '.join(m.group(2).split()))))
    for attr, body in blocks('equations'):
        body, n = re.subn(r"assert\s*\((?:'[^']*'|[^()'])*\)", '', body)
        out['asserts'] += n
        out['eqs'] += [' '.join(q.split()) for q in statements(body)]
    for attr, body in blocks('annotations'):
        for m in re.finditer(r'(\w+)\s*:\s*Side\s*=\s*(\w+)', body):
            out['sides'][m.group(1)] = m.group(2)
    for attr, body in blocks('outputs'):
        for m in re.finditer(r'(\w+)\s*=\s*\{\s*zeros\(\s*(\d+)\s*,\s*1\s*\)', body):
            out['rows'][m.group(1)] = int(m.group(2))
    m = re.search(r'^component[ \t]+\w+[^\n]*\n%[ \t]*([^\n]*)\n((?:[ \t]*%[^\n]*\n)*)', raw, re.M)
    if m:
        out['title'] = re.sub(r'\s*:\s*[\d.]+\s*$', '', m.group(1)).strip()
        out['desc'] = ' '.join(re.sub(r'^[ \t]*%', '', q, flags=re.M) for q in m.group(2).splitlines())
        out['desc'] = ' '.join(out['desc'].split())
    return out


def compile_laws(defs, args, ret, env, vec=False):
    """Python function of the arguments args that evaluates the definitions defs (name, expression)
    in the order given and returns the names ret; the parameters come from env. With vec the
    function takes arrays."""
    src = 'def f(%s):\n' % ', '.join(args)
    for name, expr in defs:
        src += '    %s = %s\n' % (name, expr)
    src += '    return (%s,)\n' % ', '.join(ret)
    ns = dict(env)
    ns['__builtins__'] = {}
    ns['sqrt'] = np.sqrt if vec else math.sqrt
    ns['exp'] = np.exp if vec else math.exp
    exec(src, ns)                            # the expressions come from the component files
    return ns['f']


def rhs_of(ssc, name):
    """Right-hand side of the equation "name == ..." of a component, as a Python expression."""
    for q in ssc['eqs']:
        m = re.match(r'%s\s*==\s*(.+)$' % re.escape(name), q)
        if m:
            return to_python(m.group(1))
    raise KeyError(name)


class Igbt:
    """Laws of igbt_dyn_2.ssc evaluated as they are written in the file."""
    RET = ('icnd', 'ilk', 'qge', 'qgc', 'qce', 'ich0', 'sd', 'iav')

    def __init__(self, ssc, **par):
        self.p = dict(ssc['par'])
        for k, v in par.items():
            assert k in self.p, 'igbt_dyn_2.ssc has no parameter %s' % k
            self.p[k] = v
        self.names = [n for n, _ in ssc['inter']]
        self.f = compile_laws(ssc['inter'], ('vge', 'vce', 'itl'), self.RET, self.p)
        self._all = compile_laws(ssc['inter'], ('vge', 'vce', 'itl'), self.names, self.p, vec=True)

    def all(self, vge, vce, itl=0.0):
        """Every intermediate at the given voltages (arrays), by name."""
        vge, vce, itl = np.broadcast_arrays(np.asarray(vge, float), np.asarray(vce, float), np.asarray(itl, float))
        return dict(zip(self.names, self._all(vge, vce, itl)))

    def ich0(self, vge, vce):
        return self.f(vge, vce, 0.0)[5]

    def qg(self, vge, vce):
        r = self.f(vge, vce, 0.0)
        return r[2] + r[3]

    def qc(self, vge, vce):
        r = self.f(vge, vce, 0.0)
        return r[4] - r[3]

    def vce_at(self, vge, ic, hi=50.0):
        """vce at which the static characteristic carries ic (bisection, the curve is monotonic)."""
        lo = 0.0
        for _ in range(200):
            mid = 0.5*(lo + hi)
            r = self.f(vge, mid, 0.0)
            if r[5] + r[1] < ic:
                lo = mid
            else:
                hi = mid
        return 0.5*(lo + hi)

    def stored_energy(self, vge, vce):
        """Energy stored in the three capacitances: sum of v*q(v) - integral of q from 0 to v."""
        def w(kind, v):
            u = np.linspace(0.0, v, 400001)
            a = self.all(u if kind == 'ge' else 0.0, 0.0 if kind == 'ge' else (-u if kind == 'gc' else u))
            if kind == 'ge':
                q = a['qge']
            elif kind == 'gc':               # qgc as a function of vgc = u: vge = 0, vce = -u
                q = a['qgc']
            else:
                q = a['qce']
            return v*q[-1] - np.trapezoid(q, u)
        return w('ge', vge) + w('gc', vge - vce) + w('ce', vce)


class IgbtFirst(Igbt):
    """Laws of the first version, ../+igbt_dyn/igbt_dyn.ssc, evaluated as they are written in that
    file and given in the form that Dpt takes. The conduction current is the sum of its two branches
    from C to E, the channel ich == (1 - ftail)*ich0 and the tail itl; the tail follows ftail*ich0
    whatever the sign of vce (sd = 1); no off-state conductance, no avalanche. Parameters: the ones
    of that file, with the values given for those that igbt_dyn_2 has too."""

    def __init__(self, ssc, **par):
        self.p = dict(ssc['par'])
        self.p.update({k: v for k, v in par.items() if k in self.p})
        defs = [('vgc', 'vge - vce')] + list(ssc['inter'])
        defs += [(n, rhs_of(ssc, n)) for n in ('qge', 'qgc', 'qce', 'ich')]
        defs += [('icnd', 'ich + itl'), ('ilk', '0.0*vce'), ('sd', '1.0 + 0.0*vce'), ('iav', '0.0*vce')]
        self.names = [n for n, _ in defs]
        self.f = compile_laws(defs, ('vge', 'vce', 'itl'), self.RET, self.p)
        self._all = compile_laws(defs, ('vge', 'vce', 'itl'), self.names, self.p, vec=True)


class Diode:
    """Laws of diode_rr.ssc evaluated as they are written in the file."""

    def __init__(self, ssc, **par):
        self.p = dict(ssc['par'])
        for k, v in par.items():
            assert k in self.p, 'diode_rr.ssc has no parameter %s' % k
            self.p[k] = v
        env = dict(self.p)
        for name, expr in ssc['private'].items():
            env[name] = eval(expr, {'__builtins__': {}, 'log': math.log, 'sqrt': math.sqrt}, env)
        defs = list(ssc['inter']) + [('qE', rhs_of(ssc, 'qE')), ('qj', rhs_of(ssc, 'qj'))]
        self.f = compile_laws(defs, ('vj',), ('qE', 'qj'), env)

    def vj_at(self, i):
        """Junction voltage at the static forward current i."""
        p = self.p
        lo, hi = 0.0, 5.0
        for _ in range(200):
            mid = 0.5*(lo + hi)
            if self.f(mid)[0]/(p['tau'] + p['TM']) + mid/p['Rr'] < i:
                lo = mid
            else:
                hi = mid
        return 0.5*(lo + hi)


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
    """What the dialog of a block of the library has different from its component: parameters (names,
    defaults, units), variables with an initial target and variables only observed (names). A list
    of lines, empty when they agree."""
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
            diff.append('%s: %s in the block, %s in the file' % (k, text, want))
        if ssc['unit'][k] is not None and unit != ssc['unit'][k]:
            diff.append('%s: unit %s in the block, %s in the file' % (k, unit, ssc['unit'][k]))
    diff += ['%s: in the block, not in the file' % k for k in blk['par'] if k not in ssc['par']]
    for key, what in (('var', 'variables with a target'), ('observe', 'observed variables')):
        if sorted(blk[key]) != sorted(ssc[key]):
            diff.append('%s: %s in the block, %s in the file' % (what, ' '.join(sorted(blk[key])) or 'none',
                                                                 ' '.join(sorted(ssc[key])) or 'none'))
    return diff


# ===================================================================== incremental capacitances
def sp(x, d):
    """smooth positive part"""
    return 0.5*(x + np.sqrt(x*x + d*d))


def dsp(x, d):
    return 0.5*(1.0 + x/np.sqrt(x*x + d*d))


def cap_ge(p, vge):
    """dqge/dvge: Cge above 0 V, Cgen below"""
    s = dsp(vge, p['dsm'])
    return p['Cge']*s + p['Cgen']*(1 - s)


def cap_gc(p, vgc):
    """dqgc/dvgc: Cgc0 for vgc > 0, depletion law for vgc < 0"""
    s = dsp(vgc, p['dsm'])
    vgn = vgc - sp(vgc, p['dsm'])
    return p['Cgc0']*s + p['Cgc0']*(1 - vgn/p['Vjc'])**(-p['mc'])*(1 - s)


def cap_ce(p, vce):
    """dqce/dvce: depletion law for vce > 0, Cce0 for vce < 0"""
    s = dsp(vce, p['dsm'])
    return p['Cce0']*(1 + sp(vce, p['dsm'])/p['Vjo'])**(-p['mo'])*s + p['Cce0']*(1 - s)


# ============================================================================ double pulse test
# L-stable, stiffly accurate SDIRK method of order 4 with 5 stages (Hairer, Wanner, Solving Ordinary
# Differential Equations II, table 6.5): the reference integrator
SDIRK_A = ((1/4,), (1/2, 1/4), (17/50, -1/25, 1/4), (371/1360, -137/2720, 15/544, 1/4),
           (25/24, -49/48, 125/16, -85/12, 1/4))


class Dpt:
    """Double pulse test of the header. Unknowns of a step: x = [iLs, vce, vge, vj, qM, itl] (vge at
    the chip). Differential quantities: iLs, the charges qc and qg of the IGBT, the depletion charge
    qj and the stored charge qM of the diode, the tail current. With Ig the gate is fed by a current
    source that steps from 0 to Ig at t_sw (gate charge test)."""
    SC = np.array([1.0, 1.0, 1e-2, 1e-2, 1e-6, 1.0])       # scale of the unknowns
    RS = np.array([1.0, 1.0, 1e-2, 1.0, 1.0, 1e6])         # scale of the residuals
    NAMES = ('t', 'ic', 'vce', 'vgi', 'ig', 'vge', 'iD', 'vD', 'itl', 'qg', 'qc', 'p', 'icnd', 'iav', 'vj', 'qM',
             'Qg', 'Eh', 'Et')

    def __init__(self, q, d, kind, VCC=None, I0=None, Ls=None, Rgx=None, Von=None, Voff=None, t_sw=1e-6,
                 Ig=None):
        self.q, self.d, self.kind = q, d, kind
        self.VCC = DS['VCC'] if VCC is None else VCC
        self.I0 = DS['IC'] if I0 is None else I0
        self.Ls = DS['Ls'] if Ls is None else Ls
        self.Rgx = (DS['RGoff'] if kind == 'off' else DS['RGon']) if Rgx is None else Rgx
        self.Von = DS['VGE'] if Von is None else Von
        self.Voff = -DS['VGE'] if Voff is None else Voff
        self.v0, self.v1 = (self.Von, self.Voff) if kind == 'off' else (self.Voff, self.Von)
        self.t_sw, self.Ig = t_sw, Ig

    def ev(self, x, u):
        """Differential quantities y, their derivatives f (the first one times Ls) and auxiliary values
        at the state x with the command u (source voltage of the driver, or gate current with Ig)."""
        iLs, vce, vge, vj, qM, itl = x
        p = self.q.p
        dp = self.d.p
        icnd, ilk, qge, qgc, qce, ich0, sd, iav = self.q.f(vge, vce, itl)
        qE, qj = self.d.f(vj)
        if self.Ig is None:
            ig = (u - vge - 1e-12*vge**3)/(self.Rgx + p['Rg'])        # gate loop of the block and Rg(ext)
        else:
            ig = u
        iD = self.I0 - iLs
        vD = vj + dp['Rs']*iD
        y = (self.Ls*iLs, qce - qgc, qge + qgc, qj, qM, itl)
        f = (self.VCC - vce + vD, iLs - icnd - ilk, ig, iD - (qE - qM)/dp['TM'] - vj/dp['Rr'],
             (qE - qM)/dp['TM'] - qM/dp['tau'], (p['ftail']*sd*ich0 - itl)/p['tauT'])
        return y, f, (ig, iD, vD, icnd, ilk, iav)

    def newton(self, x, res, Jinv=None):
        """Solution of res(x) = 0 from x: Newton with a numerical jacobian, reused while the iteration
        converges fast, and a line search on the scaled residual. Converged when the update is below
        1e-10 of the unknowns (or of their scale). Jinv: inverse jacobian to start with (the one of
        the previous stage of the same step). Returns the solution and the last inverse jacobian."""
        x = np.array(x, dtype=float)
        r = np.array(res(x))
        fresh = False
        for it in range(80):
            if Jinv is None:
                J = np.empty((6, 6))
                for k in range(6):
                    dx = 1e-7*max(abs(x[k]), self.SC[k])
                    xp = x.copy()
                    xp[k] += dx
                    J[:, k] = (np.array(res(xp)) - r)/dx
                Jinv = np.linalg.inv(J)
                fresh = True
            dxv = -Jinv.dot(r)
            if np.all(np.abs(dxv) <= 1e-10*np.maximum(np.abs(x), self.SC)):
                return x + dxv, Jinv
            n0 = np.linalg.norm(r/self.RS)
            g = 1.0
            while True:
                x1 = x + g*dxv
                r1 = np.array(res(x1))
                n1 = np.linalg.norm(r1/self.RS)
                if np.all(np.isfinite(r1)) and n1 <= (1 - 1e-4*g)*n0:
                    break
                g *= 0.5
                if g < 1e-3 and not fresh:
                    break
                if g < 1e-10:
                    raise RuntimeError('line search failed')
            if g < 1e-3:                      # an old jacobian that no longer helps: take a new one
                Jinv = None
                continue
            x, r = x1, r1
            if n1 > 0.1*n0 or g < 1.0:        # slow: new jacobian at the next iteration
                Jinv = None
            else:
                fresh = False
        raise RuntimeError('no convergence')

    def steady(self):
        """Operating point before the command: derivatives zero with the command at its first value
        (with Ig: no gate current and the gate at its first voltage)."""
        p = self.q.p
        dp = self.d.p
        u = self.v0 if self.Ig is None else 0.0
        vge = self.v0
        if self.kind == 'off':               # IGBT on with I0, diode blocking
            vce = self.q.vce_at(vge, self.I0)
            vj = vce - self.VCC
            iLs = self.I0
        else:                                # diode conducting I0, IGBT off
            vj = self.d.vj_at(self.I0)
            vce = self.VCC + vj + dp['Rs']*self.I0
            r = self.q.f(vge, vce, 0.0)
            iLs = r[5] + r[1]
        r = self.q.f(vge, vce, 0.0)
        qE = self.d.f(vj)[0]
        x0 = [iLs, vce, vge, vj, qE*dp['tau']/(dp['tau'] + dp['TM']), p['ftail']*r[6]*r[5]]

        def res(x):
            f = list(self.ev(x, u)[1])
            if self.Ig is not None:
                f[2] = self.v0 - x[2]
            return f

        return self.newton(x0, res)[0]

    def command(self, t, as_simscape):
        """Command at the end of a step that ends at t. In continuous time it changes at t_sw: the step
        that ends at t_sw still has the first value. A fixed-step Simscape run samples the command at
        the end of the step, and the Step block already gives its final value at t_sw."""
        new = t >= self.t_sw*(1 - 1e-9) if as_simscape else t > self.t_sw*(1 + 1e-9)
        if self.Ig is None:
            return self.v1 if new else self.v0
        return self.Ig if new else 0.0

    def run(self, t_end, h, scheme='sdirk', form='Q', x0=None):
        """Fixed-step run. scheme 'sdirk' (reference, order 4), 'bdf2', or 'be' (backward Euler, as the
        Simscape local solver, with the command sampled as Simscape does). form 'Q': the charges of
        the IGBT are the differential quantities, as in the block; 'V': incremental capacitances
        times dv/dt (backward Euler only). Three integrals are carried with the rule of the scheme:
        Qg of the gate current, Eh of the dissipated power, Et of the power at the terminals."""
        p = self.q.p
        be = scheme == 'be'
        assert form == 'Q' or be
        x = self.steady() if x0 is None else np.array(x0, dtype=float)
        n = int(round(t_end/h))
        rec = np.empty((n + 1, len(self.NAMES)))
        u_old = self.command(0.0, be)
        y1, f, aux = self.ev(x, u_old)
        y2 = None
        acc = np.zeros(3)

        def rates(x, aux):
            """gate current, dissipated power, power at the terminals G-E and C-E"""
            ig, iD, vD, icnd, ilk, iav = aux
            vgt = x[2] + p['Rg']*ig + 1e-12*x[2]**3
            return np.array([ig, x[1]*(icnd + ilk) + p['Rg']*ig*ig, x[1]*x[0] + vgt*ig])

        def store(k, t, x, y, aux):
            ig, iD, vD, icnd, ilk, iav = aux
            vgt = x[2] + p['Rg']*ig + 1e-12*x[2]**3
            rec[k] = (t, x[0], x[1], x[2], ig, vgt, iD, vD, x[5], y[2], y[1], x[1]*(icnd + ilk) + p['Rg']*ig*ig,
                      icnd, iav, x[3], x[4], acc[0], acc[1], acc[2])

        store(0, 0.0, x, y1, aux)
        w_old = rates(x, aux)
        for k in range(1, n + 1):
            t = k*h
            u = self.command(t, be)
            if scheme == 'sdirk':
                F = []
                Jinv = None
                for a in SDIRK_A:
                    hist = [y1[i] + h*sum(a[j]*F[j][i] for j in range(len(F))) for i in range(6)]
                    hg = h*a[-1]
                    x, Jinv = self.newton(x, lambda xx: self._res(xx, u, hist, hg), Jinv)
                    y, f, aux = self.ev(x, u)
                    F.append(f)
                    w = rates(x, aux)
                    acc += h*SDIRK_A[-1][len(F) - 1]*w
            else:
                if be or y2 is None or u != u_old:
                    a0, hist = 1.0, y1                                           # backward Euler
                else:
                    a0, hist = 1.5, [2.0*a - 0.5*b for a, b in zip(y1, y2)]      # BDF2
                xp = x

                def res(xx):
                    y, f, _ = self.ev(xx, u)
                    r = [(a0*y[i] - hist[i])/h - f[i] for i in range(6)]
                    if form == 'V':          # the two charge equations as C(v)*dv/dt
                        dvc = (xx[1] - xp[1])/h
                        dvg = (xx[2] - xp[2])/h
                        cge = cap_ge(p, xx[2])
                        cgc = cap_gc(p, xx[2] - xx[1])
                        cce = cap_ce(p, xx[1])
                        r[1] = cce*dvc - cgc*(dvg - dvc) - f[1]
                        r[2] = cge*dvg + cgc*(dvg - dvc) - f[2]
                    return r

                try:
                    x = self.newton(x, res)[0]
                except RuntimeError:         # a long step across a switching: start from the end of
                    x = self.newton(self._guess(x, y1, u, h), res)[0]        # the same time in short steps
                y, f, aux = self.ev(x, u)
                w = rates(x, aux)
                acc += h*w if be else 0.5*h*(w + w_old)
            y2, y1, u_old, w_old = y1, y, u, w
            store(k, t, x, y, aux)
        return {nm: rec[:, j].copy() for j, nm in enumerate(self.NAMES)}

    def _guess(self, x, y, u, h, n=8, depth=0):
        """State after the time h in n backward Euler steps (halved again where the iteration fails):
        the first guess for a long step that does not converge from the previous state."""
        for _ in range(n):
            try:
                x1 = self.newton(x, lambda xx: self._res(xx, u, y, h/n))[0]
            except RuntimeError:
                if depth > 6:
                    raise
                x1 = self._guess(x, y, u, h/n, 2, depth + 1)
            x, y = x1, self.ev(x1, u)[0]
        return x

    def _res(self, x, u, hist, hg):
        """Residual of an implicit stage: (y(x) - hist)/hg - f(x)."""
        y, f, _ = self.ev(x, u)
        return [(y[i] - hist[i])/hg - f[i] for i in range(6)]


# ========================================================================= datasheet definitions
def cross(t, y, level, direction, after=-math.inf):
    """First instant after `after` at which y crosses level upwards (direction > 0) or downwards."""
    if not np.isfinite(after) and after > 0:
        return math.nan
    k0 = int(np.searchsorted(t, after))
    s = np.sign(y[k0:] - level)
    if direction > 0:
        k = np.where((s[:-1] < 0) & (s[1:] >= 0))[0]
    else:
        k = np.where((s[:-1] > 0) & (s[1:] <= 0))[0]
    if len(k) == 0:
        return math.nan
    k = k[0] + k0
    return t[k] + (level - y[k])*(t[k + 1] - t[k])/(y[k + 1] - y[k])


def integ(t, y, t1, t2):
    """Trapezoidal integral of y between t1 and t2, with the end points interpolated."""
    if not (np.isfinite(t1) and np.isfinite(t2)):
        return math.nan
    m = (t > t1) & (t < t2)
    tt = np.concatenate(([t1], t[m], [t2]))
    yy = np.concatenate(([np.interp(t1, t, y)], y[m], [np.interp(t2, t, y)]))
    return float(np.trapezoid(yy, tt))


def m_off(r, c):
    """Turn-off: times in us, energies in J (definitions of the header)."""
    t, ic, vce, vge = r['t'], r['ic'], r['vce'], r['vge']
    t_g90 = cross(t, vge, 0.9*c.Von, -1)
    t_i90 = cross(t, ic, 0.9*c.I0, -1, t_g90)
    t_i10 = cross(t, ic, 0.1*c.I0, -1, t_i90)
    t_i02 = cross(t, ic, 0.02*c.I0, -1, t_i10)
    t_v10 = cross(t, vce, 0.1*c.VCC, +1, t_g90)
    t_v90 = cross(t, vce, 0.9*c.VCC, +1, t_g90)
    p = vce*ic
    return {'td_off': (t_i90 - t_g90)*1e6, 'tf': (t_i10 - t_i90)*1e6, 'Eoff10': integ(t, p, t_v10, t_i10),
            'Eoff': integ(t, p, t_v10, t_i02), 'Vpk': float(vce.max()),
            'dvdt': 0.8*c.VCC/(t_v90 - t_v10)/1e9, 'didt': 0.8*c.I0/(t_i10 - t_i90)/1e9,
            'Eheat': float(np.trapezoid(r['p'], t)), 't_g90': t_g90, 't_i90': t_i90, 't_i10': t_i10,
            't_v10': t_v10, 't_i02': t_i02}


def m_on(r, c):
    """Turn-on and recovery of the diode: times in us, energies in J, charges in uC."""
    t, ic, vce, vge, iD, vD = r['t'], r['ic'], r['vce'], r['vge'], r['iD'], r['vD']
    t_g10 = cross(t, vge, 0.1*c.Von, +1)
    t_i10 = cross(t, ic, 0.1*c.I0, +1, t_g10)
    t_i90 = cross(t, ic, 0.9*c.I0, +1, t_i10)
    t_v10 = cross(t, vce, 0.1*c.VCC, -1, t_i10)
    t_v02 = cross(t, vce, 0.02*c.VCC, -1, t_i10)
    p = vce*ic
    t0 = cross(t, iD, 0.0, -1, t_g10)                    # zero of the diode current
    k = int(np.argmin(iD))
    Irr = float(-iD[k])
    t_pk = t[k]
    t_q10 = cross(t, iD, -0.1*c.I0, +1, t_pk)
    t_q02 = cross(t, iD, -0.02*c.I0, +1, t_pk)
    t90 = cross(t, iD, -0.9*Irr, +1, t_pk)
    t50 = cross(t, iD, -0.5*Irr, +1, t_pk)
    t_d10 = cross(t, -vD, 0.1*c.VCC, +1, t0)
    pd = vD*iD
    neg = np.minimum(iD, 0.0)
    return {'td_on': (t_i10 - t_g10)*1e6, 'tr': (t_i90 - t_i10)*1e6, 'Eon10': integ(t, p, t_i10, t_v10),
            'Eon': integ(t, p, t_i10, t_v02), 'Ipk': float(ic.max()), 'Irr': Irr,
            'Qrr10': -integ(t, neg, t0, t_q10)*1e6, 'Qrr': -integ(t, neg, t0, t_q02)*1e6,
            'trr': (t90 + (t50 - t90)*0.9/(0.9 - 0.5) - t0)*1e6, 'Erec10': integ(t, pd, t_d10, t_q10),
            'Erec': integ(t, pd, t_d10, t_q02),
            'didt': 0.5*c.I0/(cross(t, iD, 0.25*c.I0, -1, t_g10) - cross(t, iD, 0.75*c.I0, -1, t_g10))/1e9,
            'Eheat': float(np.trapezoid(r['p'], t)), 't_g10': t_g10, 't_i10': t_i10, 't_i90': t_i90,
            't_v10': t_v10, 't_v02': t_v02, 't_0': t0, 't_q02': t_q02}


def fmt(m, keys):
    return '  '.join('%s %.5g' % (k, m[k]) for k in keys)


# ========================================================================================= helpers
def equation_residuals(ssc, q, dpt, x, u):
    """Every equation of the component with the quantities that this script integrates at the state x
    and command u: list of (equation, |left - right| relative to the larger side)."""
    p = q.p
    y, f, (ig, iD, vD, icnd, ilk, iav) = dpt.ev(x, u)
    env = dict(p)
    env.update({k: float(v) for k, v in q.all(x[2], x[1], x[5]).items()})
    env.update(vge=x[2], vce=x[1], itl=x[5], ig=ig, ic=x[0], qg=y[2], qc=y[1], qg_der=f[2], qc_der=f[1],
               itl_der=f[5], G_v=u - dpt.Rgx*ig, E_v=0.0, C_v=x[1],
               M=[x[0], x[1], x[2], ig, icnd, iav, x[1]*(icnd + ilk) + p['Rg']*ig*ig])
    out = []
    for eq in ssc['eqs']:
        sides = []
        for side in eq.split('=='):
            e = to_python(re.sub(r'\b([A-Za-z_]\w*)\.(v|der)\b', r'\1_\2', side))
            if e.startswith('['):
                e = e.replace(';', ',')
            sides.append(np.atleast_1d(np.array(eval(e, {'__builtins__': {}, 'sqrt': math.sqrt}, env), dtype=float)))
        scale = max(np.abs(sides[0]).max(), np.abs(sides[1]).max(), 1e-300)
        out.append((eq, float(np.abs(sides[0] - sides[1]).max()/scale)))
    return out


def thin(cols, tol=2e-3):
    """Indices of the samples to keep, so that straight lines between them follow every column within
    tol times the span of the column (tables of the figures)."""
    n = len(cols[0])
    lim = [tol*(float(np.ptp(c)) or 1.0) for c in cols]

    def ok(k0, k1):
        if k1 - k0 < 2:
            return True
        w = np.arange(1, k1 - k0)/(k1 - k0)
        return all(np.abs(c[k0 + 1:k1] - (c[k0] + w*(c[k1] - c[k0]))).max() <= e for c, e in zip(cols, lim))

    keep = [0]
    k0 = 0
    while k0 < n - 1:
        lo, hi = k0 + 1, min(n - 1, k0 + 2)
        while hi < n - 1 and ok(k0, hi):
            lo, hi = hi, min(n - 1, k0 + 2*(hi - k0))
        if ok(k0, hi):
            lo = hi
        else:
            while hi - lo > 1:
                mid = (lo + hi)//2
                if ok(k0, mid):
                    lo = mid
                else:
                    hi = mid
        keep.append(lo)
        k0 = lo
    return np.array(keep)


def write_table(path, names, cols, fmt='%.6g'):
    with open(path, 'w') as f:
        f.write(' '.join(names) + '\n')
        for row in zip(*cols):
            f.write(' '.join(fmt % v for v in row) + '\n')


def wrap_matlab(stmt, indent, width=112):
    """A long MATLAB statement on several lines, broken after commas and continued with '...'."""
    out, line = [], indent
    for part in stmt.split(', '):
        piece = part if line.strip() == '' else ', ' + part
        if len(line) + len(piece) > width and line.strip():
            out.append(line + ', ...')
            line = indent + '    ' + part
        else:
            line += piece
    return '\n'.join(out + [line])


OFF_KEYS = ('td_off', 'tf', 'Eoff10', 'Eoff', 'Vpk', 'Eheat')
ON_KEYS = ('td_on', 'tr', 'Eon10', 'Eon', 'Ipk', 'Irr', 'Qrr10', 'Qrr', 'trr', 'Erec10', 'Erec', 'Eheat')
H_REF = 2e-9                                 # step of the reference runs
T_END = 22e-6                                # length of the runs of the double pulse test
H_BE = (10e-9, 100e-9, 250e-9, 500e-9, 1e-6)  # backward Euler steps of part F
H_TEST = (10e-9, 100e-9, 250e-9)             # the ones that test_igbt_dyn_2.m can run


# ============================================================================================ main
def other_package(up, package, name):
    """Path of a component of another package of the library: next to the folder of igbt_dyn_2.ssc,
    next to the folder of this script or, for the copy of the script that is kept with the note
    (documentation/igbt_dyn_2/py), in foundation/semiconductors of the same repository."""
    for base in (up, os.path.dirname(HERE), os.path.join(HERE, '..', '..', '..', 'foundation', 'semiconductors')):
        path = os.path.normpath(os.path.join(base, package, name))
        if os.path.exists(path):
            return path
    return os.path.join(up, package, name)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    figdir = None
    if '--figures' in sys.argv:
        figdir = sys.argv[sys.argv.index('--figures') + 1]
        args = [a for a in args if a != figdir]
    quick = '--quick' in sys.argv
    folder = args[0] if args else HERE
    up = os.path.dirname(os.path.abspath(folder))
    S = read_ssc(os.path.join(folder, 'igbt_dyn_2.ssc'))
    dpath = other_package(up, '+diode_rr', 'diode_rr.ssc')
    q = Igbt(S)
    d = Diode(read_ssc(dpath), **FWD)
    p = q.p
    val = {}                                 # numbers of the note, written with the figures
    print('check_igbt_dyn_2: igbt_dyn_2.ssc' + ('' if os.path.abspath(folder) == HERE else ' in %s' % folder))

    # ------------------------------------------------------------------------------------------ A
    part('A')
    print('A. structure of igbt_dyn_2.ssc')
    text = S['text']
    code = re.sub(r"'[^']*'", "''", text)
    chk_true('name of the block: IGBT (switching dynamics) 2', S['title'] == 'IGBT (switching dynamics) 2')
    chk_true('ports: G left, C top, E bottom, M right with 7 values',
             S['sides'] == {'G': 'left', 'C': 'top', 'E': 'bottom', 'M': 'right'} and S['rows'] == {'M': 7})
    chk_true('%d parameters, each with its unit' % len(p), len(p) == 20 and all(S['unit'][k] for k in p))
    chk_true('variables ig, ic, itl, vge, vce; in the log only: qg, qc',
             S['var'] == ['ig', 'ic', 'itl', 'vge', 'vce'] and S['observe'] == ['qg', 'qc'])
    chk_true('continuous laws only: no if, no events, no modes, no loops',
             not re.search(r'\b(if|else|elseif|for|while|events|when|modecharts?|edge|initialevent|functions)\b', code))
    funcs = set(f for _, e in S['inter'] for f in re.findall(r'\b([A-Za-z_]\w*)\s*\(', e))
    chk_true('the laws use sums, products, powers and sqrt only (no max, min, abs, sign)', funcs == {'sqrt'})
    chk_true('one equation with der for each state: qg, qc, itl', sorted(re.findall(r'(\w+)\.der', text)) == ['itl', 'qc', 'qg'])
    chk_true('%d assertions on the parameters, %d equations' % (S['asserts'], len(S['eqs'])),
             S['asserts'] == 6 and len(S['eqs']) == 8)
    worst, n_eq = 0.0, 0
    rng = np.random.default_rng(1)
    for kind in ('off', 'on'):
        dp = Dpt(q, d, kind)
        for _ in range(20):
            x = [rng.uniform(-200, 2500), rng.choice([rng.uniform(-5, 20), rng.uniform(20, 7200)]), rng.uniform(-20, 20),
                 rng.uniform(-4000, 1.2), rng.uniform(0, 5e-3), rng.uniform(0, 200)]
            for eq, r in equation_residuals(S, q, dp, x, rng.uniform(-15, 15)):
                worst = max(worst, r)
                n_eq += 1
    chk('the equations of the file hold for what this script integrates', worst, 0.0, 1e-12)

    # ------------------------------------------------------------------------------------------ B
    part('B')
    print('B. conduction (Vth = %g V, Kp = %g A/V^2, Vk = %g V, ftail = %g, dsm = %g V)'
          % (p['Vth'], p['Kp'], p['Vk'], p['ftail'], p['dsm']))
    vg = np.array([-15.0, 0.0, p['Vth'], 10.0, 15.0, 20.0])
    a0 = q.all(vg[:, None], 0.0, np.array([0.0, 73.0, 300.0])[None, :])
    chk('current at vce = 0, any vge, any tail current left [A]', float(np.abs(a0['icnd'] + a0['ilk']).max()), 0.0, 0.0)
    vgg = np.linspace(-20.0, 25.0, 181)[:, None, None]
    vcc = np.concatenate([-np.logspace(2, -4, 61), np.logspace(-4, np.log10(8000.0), 241)])[None, :, None]
    itt = np.array([0.0, 1.0, 73.0, 300.0])[None, None, :]
    ag = q.all(vgg, vcc, itt)
    chk_true('the conduction current has the sign of vce at any vge and tail current',
             bool(np.all(ag['icnd']*vcc >= 0)) and bool(np.all((ag['icnd'] + ag['ilk'])*vcc >= 0)))
    chk_true('dissipated power vce*(icnd + ilk) >= 0 everywhere', bool(np.all(vcc*(ag['icnd'] + ag['ilk']) >= 0)))
    st = q.all(vgg, vcc, 0.0)
    st2 = q.all(vgg, vcc, p['ftail']*st['sd']*st['ich0'])
    chk('static curve: with the tail settled icnd = ich0, worst relative difference',
        float(np.abs(st2['icnd'] - st['ich0']).max()/np.abs(st['ich0']).max()), 0.0, 1e-12)
    vfine = np.linspace(-5.0, 7200.0, 144101)
    mono = all(np.all(np.diff(q.all(v, vfine)['ich0'] + q.all(v, vfine)['ilk']) > 0) for v in (9.0, 11.0, 13.0, 15.0, 20.0))
    gfine = np.linspace(-20.0, 25.0, 4501)
    mono = mono and all(np.all(np.diff(q.all(gfine, v)['ich0']) >= 0) for v in (1.0, 2.0, 3.0, 5.0, 100.0, 3600.0))
    chk_true('the static curve increases with vce and with vge', mono)
    for vge in (9.0, 11.0, 15.0):
        vov = vge - p['Vth']
        chk('saturation at vge = %g V, vce = 100 V: Kp/2*vov^2 [A]' % vge, q.ich0(vge, 100.0), 0.5*p['Kp']*vov**2,
            5e-3*0.5*p['Kp']*vov**2)
    vov = 15.0 - p['Vth']
    chk('linear region at vge = 15 V, vce = Vk + 1 V: Kp*vd*(vov - vd/2) [A]', q.ich0(15.0, p['Vk'] + 1.0),
        p['Kp']*1.0*(vov - 0.5), 5e-3*p['Kp']*(vov - 0.5))
    chk('channel current below the threshold, vge = 0, vce = 3600 V [A]', q.ich0(0.0, 3600.0), 0.0, 1e-4)
    info('off state at 3600 V, vge = -15 V', '%.3g mA (Goff = %g S)' % (1e3*sum(q.f(-15.0, 3600.0, 0.0)[k] for k in (0, 1)), p['Goff']))
    chk('avalanche current at Vbr + 100 V: 100 V/Rbr [A]', q.f(-15.0, p['Vbr'] + 100.0, 0.0)[7], 100.0/p['Rbr'], 1.0)
    chk('avalanche current at the rated voltage 6500 V [A]', q.f(-15.0, 6500.0, 0.0)[7], 0.0, 1e-3)
    print('   datasheet, output characteristic at VGE = 15 V and transfer characteristic at VCE = VGE (25 degC)')
    vsat = q.vce_at(15.0, DS['IC'])
    chk('VCEsat at %g A, 15 V [V]' % DS['IC'], vsat, DS['VCEsat'], 0.05)
    val['vcesat'] = '%.2f' % vsat
    val['dev.vcesat'] = pct(100*(vsat/DS['VCEsat'] - 1))
    dev_out = 0.0
    for v_ds, i_ds in DS['out']:
        v_m = q.vce_at(15.0, i_ds)
        if i_ds >= 0.5*DS['IC']:
            chk('vce at %g A, 15 V [V]' % i_ds, v_m, v_ds, 0.15)
            dev_out = max(dev_out, abs(v_m - v_ds))
        else:
            info('vce at %g A, 15 V [V]' % i_ds, 'model %.3f, datasheet %.2f: the knee of the model is sharp' % (v_m, v_ds))
            val['out.low'] = '%.2f' % v_m
    val['out.dev'] = '%.2f' % dev_out
    dev_tr = 0.0
    for v_ds, i_ds in DS['transfer']:
        i_m = float(q.ich0(v_ds, v_ds))
        chk('ic at vge = vce = %g V [A]' % v_ds, i_m, i_ds, 0.06*i_ds)
        dev_tr = max(dev_tr, abs(i_m/i_ds - 1))
    val['transfer.dev'] = '%.1f' % (100*dev_tr)
    # the square law that fits the read points best: a straight line through sqrt(ic)
    a_, b_ = np.polyfit([v for v, _ in DS['transfer']], [math.sqrt(i) for _, i in DS['transfer']], 1)
    info('square law through the points of the transfer characteristic',
         'Kp %.0f A/V^2, Vth %.2f V (the block: %g A/V^2, %g V)' % (2*a_*a_, -b_/a_, p['Kp'], p['Vth']))
    info('gate voltage of the plateau at %g A, Vth + sqrt(2*IC/Kp)' % DS['IC'], '%.2f V with the block, %.2f V with that fit'
         % (p['Vth'] + math.sqrt(2*DS['IC']/p['Kp']), -b_/a_ + math.sqrt(DS['IC'])/a_))
    val['fit.Kp'] = '%.0f' % (2*a_*a_)
    val['fit.Vth'] = '%.2f' % (-b_/a_)
    val['fit.vpl'] = '%.2f' % (-b_/a_ + math.sqrt(DS['IC'])/a_)
    val['vpl0'] = '%.2f' % (p['Vth'] + math.sqrt(2*DS['IC']/p['Kp']))
    val['isat15'] = '%.0f' % q.ich0(15.0, 100.0)
    val['ileak'] = '%.1f' % (1e3*sum(q.f(-15.0, DS['VCC'], 0.0)[k] for k in (0, 1)))
    # the first version, with the same values of the parameters that the two versions share
    old_path = other_package(up, '+igbt_dyn', 'igbt_dyn.ssc')
    q1 = None
    if os.path.exists(old_path):
        q1 = IgbtFirst(read_ssc(old_path), **p)
        i_old = q1.ich0(15.0, 0.0)
        chk('igbt_dyn (first version), same Kp and Vth: current at vce = 0, 15 V [A]', i_old,
            p['Kp']*(15.0 - p['Vth'])*p['dsm']/2, 1.0)
        v_old = q1.vce_at(15.0, DS['IC'])
        info('igbt_dyn: vce at %g A, 15 V' % DS['IC'], '%.3f V (datasheet %.2f V): no knee voltage' % (v_old, DS['VCEsat']))
        i_tl = p['ftail']*DS['IC']
        i_1, i_2 = q1.f(15.0, -1.0, i_tl)[0], q.f(15.0, -1.0, i_tl)[0]
        info('igbt_dyn: at vce = -1 V with a tail current of %.0f A left' % i_tl,
             '%.1f A from C to E, against the voltage: the block gives %.0f W (igbt_dyn_2: %.1f A, with the voltage)'
             % (i_1, i_1, i_2))
        val['old_tail_w'] = '%.0f' % i_1
        val['old_i0'] = '%.0f' % i_old
        val['old_vcesat'] = '%.2f' % v_old

    # ------------------------------------------------------------------------------------------ C
    part('C')
    print('C. charges (Cge = %g nF, Cgen = %g nF, Cgc0 = %g nF, Vjc = %g V, mc = %g, Cce0 = %g nF, Vjo = %g V, mo = %g)'
          % (p['Cge']*1e9, p['Cgen']*1e9, p['Cgc0']*1e9, p['Vjc'], p['mc'], p['Cce0']*1e9, p['Vjo'], p['mo']))
    dv = 1e-4
    v1 = np.concatenate([-np.logspace(1.4, -2, 60), [0.0], np.logspace(-2, 1.4, 60)])
    v2 = np.concatenate([-np.logspace(np.log10(7000.0), -2, 120), [0.0], np.logspace(-2, 1.4, 60)])
    v3 = np.concatenate([-np.logspace(1, -2, 40), [0.0], np.logspace(-2, np.log10(7000.0), 120)])
    num = (q.all(v1 + dv, 0.0)['qge'] - q.all(v1 - dv, 0.0)['qge'])/(2*dv)
    chk('dqge/dvge against Cge above 0 V, Cgen below: worst relative difference',
        float(np.abs(num/cap_ge(p, v1) - 1).max()), 0.0, 1e-5)
    num = (q.all(0.0, -(v2 + dv))['qgc'] - q.all(0.0, -(v2 - dv))['qgc'])/(2*dv)
    chk('dqgc/dvgc against Cgc0 above 0 V, Cgc0*(1 - vgc/Vjc)^-mc below',
        float(np.abs(num/cap_gc(p, v2) - 1).max()), 0.0, 1e-5)
    num = (q.all(0.0, v3 + dv)['qce'] - q.all(0.0, v3 - dv)['qce'])/(2*dv)
    chk('dqce/dvce against Cce0*(1 + vce/Vjo)^-mo above 0 V, Cce0 below',
        float(np.abs(num/cap_ce(p, v3) - 1).max()), 0.0, 1e-5)
    chk('incremental capacitance G-E at +15 V [nF]', 1e9*float(cap_ge(p, 15.0)), 1e9*p['Cge'], 1e-2)
    chk('incremental capacitance G-E at -15 V [nF]', 1e9*float(cap_ge(p, -15.0)), 1e9*p['Cgen'], 1e-2)
    chk('Miller capacitance at vgc = +10 V [nF]', 1e9*float(cap_gc(p, 10.0)), 1e9*p['Cgc0'], 1e-3)
    chk('Miller capacitance at vgc = -3600 V [nF]', 1e9*float(cap_gc(p, -3600.0)),
        1e9*p['Cgc0']*(1 + 3600.0/p['Vjc'])**(-p['mc']), 1e-6)
    # capacitance matrix d(qg, qc)/d(vge, vce) = [[cge + cgc, -cgc], [-cgc, cce + cgc]]
    G_, C_ = np.meshgrid(np.linspace(-20.0, 25.0, 181), np.concatenate([np.linspace(-5.0, 30.0, 351), np.logspace(1.5, np.log10(7200.0), 100)]))
    cge, cgc, cce = cap_ge(p, G_), cap_gc(p, G_ - C_), cap_ce(p, C_)
    tr_, det = cge + cce + 2*cgc, cge*cce + cgc*(cge + cce)
    lmin = 0.5*(tr_ - np.sqrt(tr_*tr_ - 4*det))
    chk_true('capacitance matrix of (qg, qc) positive definite everywhere: smallest eigenvalue %.3g nF' % (1e9*lmin.min()),
             bool(np.all(lmin > 0)))
    print('   datasheet, small-signal capacitances at VGE = 0 (25 degC)')
    chk('Cce at vce = 10 V against Coes - Cres [nF]', 1e9*float(cap_ce(p, 10.0)), 1e9*(DS['Coes'] - DS['Cres']), 0.2)
    chk('Cce at vce = 50 V against Coes - Cres [nF]', 1e9*float(cap_ce(p, 50.0)), 1e9*(DS['Coes50'] - DS['Cres50']), 0.1)
    chk('Cge + Cgc at vce = 10 V against Cies [nF]', 1e9*(p['Cge'] + float(cap_gc(p, -10.0))), 1e9*DS['Cies'], 5.0)
    info('Miller capacitance at vce = 10 V', '%.3g nF, datasheet Cres %.2g nF: an effective law, fitted on the turn-off'
         % (1e9*float(cap_gc(p, -10.0)), 1e9*DS['Cres']))
    print('   the curves of the datasheet graph against the model [nF]: datasheet / model')
    print('     vce [V]      Cies             Coes             Cres')
    for v_, ci, co, cr in DS['caps']:
        cg, cc = 1e9*float(cap_gc(p, -v_)), 1e9*float(cap_ce(p, v_))
        print('     %5g    %6.1f / %6.1f   %5.2f / %5.2f   %5.3f / %5.2f' % (v_, ci, 1e9*p['Cge'] + cg, co, cc + cg, cr, cg))
    val['cgc10'] = '%.1f' % (1e9*float(cap_gc(p, -10.0)))
    val['cgc50'] = '%.1f' % (1e9*float(cap_gc(p, -50.0)))
    val['cgc3600'] = '%.2f' % (1e9*float(cap_gc(p, -DS['VCC'])))
    val['cce50'] = '%.2f' % (1e9*float(cap_ce(p, 50.0)))
    val['cce3600'] = '%.2f' % (1e9*float(cap_ce(p, DS['VCC'])))
    val['cce10'] = '%.2f' % (1e9*float(cap_ce(p, 10.0)))
    val['cies10'] = '%.0f' % (1e9*(p['Cge'] + float(cap_gc(p, -10.0))))

    # ------------------------------------------------------------------------------------------ D
    part('D')
    print('D. double pulse test at the datasheet point: %g V, %g A, %g nH, +-%g V, RG(off) %g Ohm, RG(on) %g Ohm'
          % (DS['VCC'], DS['IC'], DS['Ls']*1e9, DS['VGE'], DS['RGoff'], DS['RGon']))
    ref, run, start = {}, {}, {}
    for kind, mfun, keys in (('off', m_off, OFF_KEYS), ('on', m_on, ON_KEYS)):
        dp = Dpt(q, d, kind)
        start[kind] = dp.steady()
        run[kind] = dp.run(T_END, H_REF)
        ref[kind] = mfun(run[kind], dp)
        m4 = mfun(dp.run(T_END, 2*H_REF), dp)
        err = max(abs(m4[k]/ref[kind][k] - 1) for k in keys)
        ref[kind]['dqg'] = 1e6*(run[kind]['qg'][-1] - run[kind]['qg'][0])
        chk('turn-%s: reference with %g ns against %g ns, worst relative difference' % (kind, H_REF*1e9, 2e9*H_REF),
            err, 0.0, 2e-4)
    xo, xn = start['off'], start['on']
    info('start of the turn-off (steady state)', 'ic %.6g A, vce %.6g V, tail state %.6g A' % (xo[0], xo[1], xo[5]))
    info('start of the turn-on (steady state)', 'ic %.6g A, vce %.6g V, diode %.6g A, %.6g V'
         % (xn[0], xn[1], DS['IC'] - xn[0], xn[3] + d.p['Rs']*(DS['IC'] - xn[0])))
    ref['off'].update(ic0=xo[0], vce0=xo[1], itl0=xo[5])
    ref['on'].update(ic0=xn[0], vce0=xn[1], vD0=xn[3] + d.p['Rs']*(DS['IC'] - xn[0]))
    print('   model against datasheet (25 degC, definitions of the header)')
    mo, mn = ref['off'], ref['on']
    chk('td(off) [us]', mo['td_off'], DS['td_off'], 0.03*DS['td_off'])
    chk('tf [us]', mo['tf'], DS['tf'], 0.15*DS['tf'])
    chk('Eoff(10 %) [J]', mo['Eoff10'], DS['Eoff10'], 0.05*DS['Eoff10'])
    chk('Eoff [J]', mo['Eoff'], DS['Eoff'], 0.02*DS['Eoff'])
    info('turn-off: peak of vce, dv/dt (10-90 %), di/dt (90-10 %)', '%.0f V, %.2f kV/us, %.2f kA/us' % (mo['Vpk'], mo['dvdt'], mo['didt']))
    ro = run['off']
    kp = int(np.argmax(ro['vce']))
    slope = np.gradient(ro['ic'], ro['t'])
    info('turn-off: the overshoot is Ls times the largest di/dt', '%.0f V above VCC at %.2f us from the command: Ls*di/dt %.0f V '
         '(%.2f kA/us), diode %.1f V' % (mo['Vpk'] - DS['VCC'], 1e6*(ro['t'][kp] - 1e-6), -DS['Ls']*slope[kp], -slope[kp]/1e9,
                                         ro['vD'][kp]))
    val.update({'off.dV': '%.0f' % (mo['Vpk'] - DS['VCC']), 'off.t_pk': '%.2f' % (1e6*(ro['t'][kp] - 1e-6)),
                'off.LsdI_pk': '%.0f' % (-DS['Ls']*slope[kp]), 'off.didt_max': '%.2f' % (-slope.min()/1e9),
                'off.t_vcc': '%.2f' % (1e6*(cross(ro['t'], ro['vce'], DS['VCC'], +1) - 1e-6))})
    chk_true('td(on) %.3f us, below the maximum of the datasheet (%.2f us)' % (mn['td_on'], DS['td_on_max']), mn['td_on'] < DS['td_on_max'])
    chk_true('tr %.3f us, below the maximum of the datasheet (%.2f us)' % (mn['tr'], DS['tr_max']), mn['tr'] < DS['tr_max'])
    chk('Eon(10 %) [J]: low, no conductivity modulation at turn-on', mn['Eon10'], DS['Eon10'], 0.20*DS['Eon10'])
    chk('Eon [J]: low, as above', mn['Eon'], DS['Eon'], 0.20*DS['Eon'])
    info('turn-on: peak of ic, di/dt of the diode (75-25 %)', '%.0f A, %.2f kA/us' % (mn['Ipk'], mn['didt']))
    rn = run['on']
    val.update({'on.v_i90': '%.0f' % np.interp(mn['t_i90'], rn['t'], rn['vce']),
                'on.t_pk': '%.2f' % (1e6*(rn['t'][int(np.argmax(rn['ic']))] - 1e-6))})
    print('   the diode (diode_rr with the set of the module)')
    chk('Irr [A]', mn['Irr'], DS['Irr'], 0.03*DS['Irr'])
    chk('Qrr(10 %) [uC]', mn['Qrr10'], DS['Qrr10'], 0.10*DS['Qrr10'])
    chk('Qrr [uC]', mn['Qrr'], DS['Qrr'], 0.10*DS['Qrr'])
    chk('trr [us]', mn['trr'], DS['trr'], 0.10*DS['trr'])
    chk('Erec(10 %) [J]: high, the diode is not the subject of this check', mn['Erec10'], DS['Erec10'], 0.25*DS['Erec10'])
    chk('Erec [J]: high, as above', mn['Erec'], DS['Erec'], 0.25*DS['Erec'])
    print('   what sets the times: closed forms of the gate loop against the run')
    VG = DS['VGE']
    Rt = DS['RGoff'] + p['Rg']
    vpl = p['Vth'] + math.sqrt(2*DS['IC']/p['Kp'])                 # gate voltage that carries IC in saturation
    tau1 = Rt*(p['Cge'] + p['Cgc0'])                               # on state: vge > 0, vgc > 0
    v90 = (0.9*VG*Rt + VG*p['Rg'])/DS['RGoff']                     # chip voltage with 90 % of VGE at the terminals
    t_g90 = tau1*math.log(2*VG/(v90 + VG))
    t_pl = tau1*math.log(2*VG/(vpl + VG))
    q_m = q.f(vpl, xo[1], 0.0)[3] - q.f(vpl, DS['VCC'], 0.0)[3]    # Miller charge of the rise of vce
    i_pl = (vpl + VG)/Rt                                           # gate current on the plateau
    td_est = t_pl + q_m/i_pl - t_g90
    info('turn-off: gate from %g V to the plateau at %.2f V' % (VG, vpl),
         'tau = (RG + Rg)*(Cge + Cgc0) = %.1f us: %.2f us after the command' % (1e6*tau1, 1e6*t_pl))
    info('turn-off: Miller charge from vce = %.2f V to %g V' % (xo[1], DS['VCC']),
         '%.2f uC; with the gate current of the plateau, %.3f A: %.2f us' % (1e6*q_m, i_pl, 1e6*q_m/i_pl))
    chk('td(off) = plateau reached + Miller charge/current - 90 % of VGE [us]', 1e6*td_est, mo['td_off'], 0.03*mo['td_off'])
    q_ds = (DS['td_off']*1e-6 - (t_pl - t_g90))*i_pl
    info('Miller charge that gives the td(off) of the datasheet', '%.2f uC (plateau of the gate charge curve: about 2.4 uC,'
         % (1e6*q_ds))
    info('', 'which would give a td(off) of %.1f us)' % (1e6*(t_pl - t_g90 + 2.4e-6/i_pl)))
    val['est.td_qg24'] = '%.1f' % (1e6*(t_pl - t_g90 + 2.4e-6/i_pl))
    val['off.Etail'] = '%.2f' % (mo['Eoff'] - mo['Eoff10'])
    val['off.t_tail'] = '%.1f' % (1e6*(mo['t_i02'] - mo['t_i10']))
    c_hv = p['Cge'] + float(cap_gc(p, -DS['VCC']))
    tau2 = Rt*c_hv                                                 # after the rise of vce: Cge alone, nearly
    vg_i = lambda x: p['Vth'] + math.sqrt(2*x*DS['IC']/p['Kp'])
    tf_est = tau2*math.log((vg_i(0.9) + VG)/(vg_i(0.1) + VG))
    info('turn-off: gate from the plateau of 90 % to that of 10 % of IC', 'tau = (RG + Rg)*Cge = %.2f us: tf about %.2f us (run: %.2f us)'
         % (1e6*tau2, 1e6*tf_est, mo['tf']))
    Rn = DS['RGon'] + p['Rg']
    tau_n, tau_p = Rn*(p['Cgen'] + float(cap_gc(p, -DS['VCC']))), Rn*c_hv
    v10 = (0.1*VG*Rn - VG*p['Rg'])/DS['RGon']                      # chip voltage with 10 % of VGE at the terminals
    t_g10 = tau_n*math.log(2*VG/(VG - v10))
    t_i10 = tau_n*math.log(2.0) + tau_p*math.log(VG/(VG - vg_i(0.1/(1 - p['ftail']))))
    chk('td(on) from the two time constants of the gate, %.2f us below 0 V and %.2f us above [us]' % (1e6*tau_n, 1e6*tau_p),
        1e6*(t_i10 - t_g10), mn['td_on'], 0.06*mn['td_on'])
    kv = int(np.argmin(np.abs(run['off']['vce'] - 0.5*DS['VCC'])))
    info('turn-off: dv/dt at half of VCC, gate current over the Miller capacitance', '%.2f kV/us (run: %.2f kV/us)'
         % (i_pl/float(cap_gc(p, vpl - 0.5*DS['VCC']))/1e9, np.gradient(run['off']['vce'], run['off']['t'])[kv]/1e9))
    val.update({'est.vpl': '%.2f' % vpl, 'est.tau1': '%.1f' % (1e6*tau1), 'est.t_pl': '%.2f' % (1e6*t_pl),
                'est.t_g90': '%.2f' % (1e6*t_g90), 'est.qm': '%.2f' % (1e6*q_m), 'est.ipl': '%.2f' % i_pl,
                'est.tm': '%.2f' % (1e6*q_m/i_pl), 'est.td_off': '%.2f' % (1e6*td_est), 'est.qm_ds': '%.1f' % (1e6*q_ds),
                'est.tau2': '%.1f' % (1e6*tau2), 'est.tf': '%.2f' % (1e6*tf_est), 'est.tau_n': '%.2f' % (1e6*tau_n),
                'est.tau_p': '%.2f' % (1e6*tau_p), 'est.td_on': '%.2f' % (1e6*(t_i10 - t_g10)),
                'est.dvdt': '%.2f' % (i_pl/float(cap_gc(p, vpl - 0.5*DS['VCC']))/1e9),
                'off.dvdt_half': '%.2f' % (np.gradient(run['off']['vce'], run['off']['t'])[kv]/1e9)})
    print('   the delays with the levels of VGE taken on the swing of the gate voltage instead of from 0 V')
    lv_off, lv_on = -DS['VGE'] + 0.9*2*DS['VGE'], -DS['VGE'] + 0.1*2*DS['VGE']
    td_sw = 1e6*(mo['t_i90'] - cross(run['off']['t'], run['off']['vge'], lv_off, -1))
    info('td(off) from %g V (90 %% of the swing) instead of %g V' % (lv_off, 0.9*DS['VGE']),
         '%.2f us instead of %.2f us (%+.0f %%)' % (td_sw, mo['td_off'], 100*(td_sw/mo['td_off'] - 1)))
    val['swing.td_off'] = '%.2f' % td_sw
    val['swing.td_off.dev'] = '%.0f' % abs(100*(td_sw/mo['td_off'] - 1))
    td_sw = 1e6*(mn['t_i10'] - cross(run['on']['t'], run['on']['vge'], lv_on, +1))
    info('td(on) from %g V (10 %% of the swing) instead of %g V' % (lv_on, 0.1*DS['VGE']),
         '%.2f us instead of %.2f us (%+.0f %%)' % (td_sw, mn['td_on'], 100*(td_sw/mn['td_on'] - 1)))
    val['swing.td_on'] = '%.2f' % td_sw
    val['swing.td_on.dev'] = '%.0f' % abs(100*(td_sw/mn['td_on'] - 1))
    print('   charge and energy over the %g us of the run' % (T_END*1e6))
    for kind in ('off', 'on'):
        r = run[kind]
        dqg = r['qg'][-1] - r['qg'][0]
        chk('turn-%s: integral of the gate current less the change of qg [uC]' % kind, 1e6*(r['Qg'][-1] - dqg), 0.0, 1e-6)
        info('turn-%s: change of the gate charge' % kind, '%.5f uC' % (1e6*dqg))
        dW = q.stored_energy(r['vgi'][-1], r['vce'][-1]) - q.stored_energy(r['vgi'][0], r['vce'][0])
        chk('turn-%s: energy at the terminals less heat less stored energy [mJ]' % kind,
            1e3*(r['Et'][-1] - r['Eh'][-1] - dW), 0.0, 1e-3)
        info('turn-%s: at the terminals, heat, stored' % kind, '%.5f J, %.5f J, %.3f mJ' % (r['Et'][-1], r['Eh'][-1], 1e3*dW))
        chk_true('turn-%s: dissipated power never negative (minimum %.3g W)' % (kind, r['p'].min()), r['p'].min() >= 0.0)
        ta, tb = (mo['t_v10'], mo['t_i02']) if kind == 'off' else (mn['t_i10'], mn['t_v02'])
        ha, hb = np.interp(ta, r['t'], r['Eh']), np.interp(tb, r['t'], r['Eh'])
        e_def = (mo['Eoff'] if kind == 'off' else mn['Eon'])
        info('turn-%s: heat before, inside and after the interval of E%s' % (kind, kind),
             '%.3f J, %.3f J, %.3f J: the heat of the run is %.1f %% more than E%s'
             % (ha, hb - ha, r['Eh'][-1] - hb, 100*(r['Eh'][-1]/e_def - 1), kind))
        val.update({kind + '.heat_pre': '%.3f' % ha, kind + '.heat_win': '%.3f' % (hb - ha),
                    kind + '.heat_post': '%.3f' % (r['Eh'][-1] - hb), kind + '.heat_more': '%.2f' % (r['Eh'][-1] - e_def),
                    kind + '.heat_more.pc': '%.1f' % (100*(r['Eh'][-1]/e_def - 1))})
        val[kind + '.dqg'] = '%.2f' % (1e6*dqg)
        val[kind + '.heat'] = '%.3f' % r['Eh'][-1]
        val[kind + '.Et'] = '%.3f' % r['Et'][-1]
        val[kind + '.dW'] = '%.1f' % (1e3*dW)
    for k in OFF_KEYS + ('dvdt', 'didt'):
        val['off.' + k] = '%.4g' % mo[k]
    for k in ON_KEYS + ('didt',):
        val['on.' + k] = '%.4g' % mn[k]
    for k in ('t_g90', 't_i90', 't_i10', 't_v10', 't_i02'):      # instants of the definitions, from the command
        val['off.' + k] = '%.3f' % (1e6*(mo[k] - 1e-6))
    for k in ('t_g10', 't_i10', 't_i90', 't_v10', 't_v02', 't_0', 't_q02'):
        val['on.' + k] = '%.3f' % (1e6*(mn[k] - 1e-6))
    for k in ('td_off', 'tf', 'Eoff10', 'Eoff'):              # model against datasheet, per cent
        val['dev.' + k] = pct(100*(mo[k]/DS[k] - 1))
    val.update({'on.Esum': '%.1f' % (mn['Eon'] + mn['Erec']), 'ds.Esum': '%.1f' % (DS['Eon'] + DS['Erec']),
                'dev.Esum': pct(100*((mn['Eon'] + mn['Erec'])/(DS['Eon'] + DS['Erec']) - 1))})
    for k in ('Eon10', 'Eon', 'Irr', 'Qrr10', 'Qrr', 'trr', 'Erec10', 'Erec'):
        val['dev.' + k] = pct(100*(mn[k]/DS[k] - 1))
    val['off.ic0'], val['off.vce0'], val['off.itl0'] = '%.0f' % xo[0], '%.3f' % xo[1], '%.1f' % xo[5]
    val['on.ic0'], val['on.vce0'], val['on.vD0'] = '%.2f' % (1e3*xn[0]), '%.1f' % xn[1], '%.3f' % ref['on']['vD0']
    if q1 is None:
        print('   the first version igbt_dyn in the same test: no ../+igbt_dyn/igbt_dyn.ssc, not checked')
    elif quick:
        print('   the first version igbt_dyn in the same test: skipped (--quick)')
    else:
        print('   the first version igbt_dyn in the same test, against igbt_dyn_2 with Vk = 0 and Cgen = Cge (step %g ns)'
              % (2e9*H_REF))
        q0 = Igbt(S, Vk=0.0, Cgen=p['Cge'])
        for kind, mfun, keys in (('off', m_off, OFF_KEYS), ('on', m_on, ON_KEYS)):
            dp1, dp0 = Dpt(q1, d, kind), Dpt(q0, d, kind)
            m1, m0 = mfun(dp1.run(T_END, 2*H_REF), dp1), mfun(dp0.run(T_END, 2*H_REF), dp0)
            dev = {k: abs(m0[k]/m1[k] - 1) for k in keys}
            kw = max(dev, key=dev.get)
            chk('turn-%s: worst relative difference of the values (%s)' % (kind, kw), dev[kw], 0.0, 5e-3)
            first = keys[0]
            info('   igbt_dyn, turn-%s' % kind, fmt(m1, keys[:6]))
            info('   igbt_dyn_2 with Vk = 0, Cgen = Cge', fmt(m0, keys[:6]))
            val['old.%s.dev' % kind] = '%.2f' % (100*dev[kw])
            val['old.%s.%s' % (kind, first)] = '%.4g' % m1[first]
            val['new0.%s.%s' % (kind, first)] = '%.4g' % m0[first]

    # ------------------------------------------------------------------------------------------ E
    part('E')
    qg_run = None
    if quick:
        print('E. gate charge test: skipped (--quick)')
    else:
        IG, T_FAST = 0.5, 5e-9
        print('E. gate charge test: %g A into the gate from %g V, %g V, %g A; diode without stored charge'
              % (IG, -DS['VGE'], DS['VCC'], DS['IC']))
        fast = dict(FWD, tau=T_FAST, TM=T_FAST, Is=FWD['Is']*FWD['tau']/(FWD['tau'] + FWD['TM'])*2)
        dp = Dpt(q, Diode(read_ssc(dpath), **fast), 'on', Ig=IG)
        qg_run = dp.run(1e-6 + 13.5e-6/IG, 4e-9)
        Qg, vgi = 1e6*qg_run['Qg'], qg_run['vgi']
        Q0 = float(np.interp(0.0, vgi, Qg))
        Q15 = float(np.interp(15.0, vgi, Qg))
        chk('charge from -15 V to 0 V [uC]', Q0, DS['gate_charge'][1][0], 0.03*DS['gate_charge'][1][0])
        kv = np.where((qg_run['vce'] < 0.9*DS['VCC']) & (qg_run['vce'] > 0.1*DS['VCC']))[0]
        v_pl = float(np.mean(vgi[kv]))
        chk('voltage of the plateau, vce from 90 %% to 10 %% [V]: Vth + sqrt(2*IC/Kp) = %.2f V'
            % (p['Vth'] + math.sqrt(2*DS['IC']/p['Kp'])), v_pl, 10.9, 0.5)
        k1 = int(np.argmax(vgi > v_pl - 0.3))
        k2 = len(vgi) - 1 - int(np.argmax(vgi[::-1] < v_pl + 0.3))
        q_pl = float(Qg[k2] - Qg[k1])
        info('length of the plateau', 'model %.2f uC, datasheet about 2.4 uC: the Miller law is the effective one' % q_pl)
        info('total charge from -15 V to +15 V', 'model %.2f uC, datasheet %.1f uC (%+.0f %%)'
             % (Q15, 1e6*DS['QG'], 100*(Q15/(1e6*DS['QG']) - 1)))
        chk('the same from the charge law, qg(15 V, VCEsat) - qg(-15 V, VCC) [uC]', Q15,
            1e6*(q.qg(15.0, q.vce_at(15.0, DS['IC'])) - q.qg(-15.0, qg_run['vce'][0])), 0.02)
        for Q_ds, v_ds in DS['gate_charge'][2:]:
            info('   vge at %.2f uC' % Q_ds, 'model %6.2f V, datasheet %5.2f V' % (float(np.interp(Q_ds, Qg, vgi)), v_ds))
        val['qg0'] = '%.2f' % Q0
        val['qg15'] = '%.2f' % Q15
        val['vpl'] = '%.2f' % v_pl
        val['qpl'] = '%.1f' % q_pl
        val['qg.dev'] = '%+.0f' % (100*(Q15/(1e6*DS['QG']) - 1))

    # ------------------------------------------------------------------------------------------ F
    be = {'off': {}, 'on': {}}
    bev = {}
    berun = {}
    part('F')
    print('F. fixed step, backward Euler (the Simscape local solver): charges as states, and C(v)*dv/dt')
    for kind, mfun in (('off', m_off), ('on', m_on)):
        dp = Dpt(q, d, kind)
        for h in H_TEST if quick else H_BE:
            if kind == 'on' and h > 500e-9:
                continue
            r = dp.run(T_END, h, 'be')
            be[kind][h] = mfun(r, dp)
            be[kind][h]['dqg'] = 1e6*(r['qg'][-1] - r['qg'][0])
            be[kind][h]['qerr'] = 1e6*(r['Qg'][-1] - (r['qg'][-1] - r['qg'][0]))
            berun[kind, h, 'Q'] = r
            if kind == 'off' and not quick and h <= 500e-9:
                rv = dp.run(T_END, h, 'be', 'V')
                bev[h] = mfun(rv, dp)
                bev[h]['qerr'] = 1e6*(rv['Qg'][-1] - (q.qg(rv['vgi'][-1], rv['vce'][-1]) - q.qg(rv['vgi'][0], rv['vce'][0])))
                berun[kind, h, 'V'] = rv
    tol_be = {10e-9: (0.001, 0.02, 0.002), 100e-9: (0.005, 0.10, 0.006), 250e-9: (0.01, 0.25, 0.012),
              500e-9: (0.05, 0.60, 0.05), 1e-6: (0.12, 2.0, 0.05)}
    print('   turn-off, charges as states:  td(off) us, tf us, Eoff(10 %) J, Eoff J, peak V, heat J')
    for h in sorted(be['off']):
        print('     %5g ns  %s' % (h*1e9, '  '.join('%8.5g' % be['off'][h][k] for k in OFF_KEYS)))
    print('     reference %s' % '  '.join('%8.5g' % mo[k] for k in OFF_KEYS))
    for h in sorted(be['off']):
        t1, t2, t3 = tol_be[h]
        m = be['off'][h]
        chk('%g ns: td(off) [us]' % (h*1e9), m['td_off'], mo['td_off'], t1*mo['td_off'])
        chk('%g ns: tf [us]' % (h*1e9), m['tf'], mo['tf'], t2*mo['tf'])
        chk('%g ns: Eoff [J]' % (h*1e9), m['Eoff'], mo['Eoff'], t3*mo['Eoff'])
        chk('%g ns: integral of ig less the change of qg [uC]' % (h*1e9), m['qerr'], 0.0, 1e-8)
    print('   turn-on, charges as states:  td(on) us, tr us, Eon(10 %) J, Eon J, peak A, Irr A, Qrr(10 %) uC, Qrr uC, trr us,')
    print('                                Erec(10 %) J, Erec J, heat J')
    for h in sorted(be['on']):
        print('     %5g ns  %s' % (h*1e9, '  '.join('%7.5g' % be['on'][h][k] for k in ON_KEYS)))
    print('     reference %s' % '  '.join('%7.5g' % mn[k] for k in ON_KEYS))
    tol_on = {10e-9: (0.005, 0.002, 0.025), 100e-9: (0.05, 0.01, 0.10), 250e-9: (0.10, 0.02, 0.16), 500e-9: (0.2, 0.04, 0.3)}
    for h in sorted(be['on']):
        t1, t2, t3 = tol_on[h]
        m = be['on'][h]
        chk('%g ns: td(on) [us]' % (h*1e9), m['td_on'], mn['td_on'], t1*mn['td_on'])
        chk('%g ns: Eon [J]' % (h*1e9), m['Eon'], mn['Eon'], t2*mn['Eon'])
        chk('%g ns: Irr [A]' % (h*1e9), m['Irr'], mn['Irr'], t3*mn['Irr'])
        chk('%g ns: integral of ig less the change of qg [uC]' % (h*1e9), m['qerr'], 0.0, 1e-8)
    if bev:
        print('   turn-off with the capacitances as C(v)*dv/dt:  td(off) us, tf us, Eoff(10 %) J, Eoff J, peak V, heat J, charge error uC')
        for h in sorted(bev):
            print('     %5g ns  %s  %8.3g' % (h*1e9, '  '.join('%8.5g' % bev[h][k] for k in OFF_KEYS), bev[h]['qerr']))
        for h in (100e-9, 250e-9):
            eq_, ev_ = abs(be['off'][h]['td_off'] - mo['td_off']), abs(bev[h]['td_off'] - mo['td_off'])
            chk_true('%g ns: error of td(off) %.3f us with the charges, %.3f us with C(v)*dv/dt' % (h*1e9, eq_, ev_), ev_ > 5*eq_)
            chk_true('%g ns: C(v)*dv/dt loses %.2f uC of the %.2f uC of the gate' % (h*1e9, abs(bev[h]['qerr']), abs(mo['dqg'])),
                     abs(bev[h]['qerr']) > 1e-2*abs(mo['dqg']))
    adv = {}
    if not quick:
        # a fixed-step run has the command of the end of the step: the commutation starts one step early
        t_half = cross(run['off']['t'], run['off']['vce'], 0.5*DS['VCC'], +1)
        print('   turn-off, advance on the reference when vce passes VCC/2 [us]: charges as states, C(v)*dv/dt')
        for h in sorted(be['off']):
            adv[h] = [1e6*(t_half - cross(berun['off', h, f_]['t'], berun['off', h, f_]['vce'], 0.5*DS['VCC'], +1))
                      if ('off', h, f_) in berun else math.nan for f_ in ('Q', 'V')]
            print('     %5g ns  %8.3f  %8.3f' % (h*1e9, adv[h][0], adv[h][1]))
        for h in (100e-9, 250e-9):
            chk('%g ns: advance of the block, in steps (the command acts one step early)' % (h*1e9),
                adv[h][0]/(h*1e6), 1.0, 0.2)
    for h in adv:
        val['be%d.off.adv' % round(h*1e9)] = '%.2f' % adv[h][0]
        if np.isfinite(adv[h][1]):
            val['bev%d.off.adv' % round(h*1e9)] = '%.2f' % adv[h][1]
    for h in sorted(be['off']):
        for k in OFF_KEYS:
            val['be%d.off.%s' % (round(h*1e9), k)] = '%.4g' % be['off'][h][k]
            if h in bev:
                val['bev%d.off.%s' % (round(h*1e9), k)] = '%.4g' % bev[h][k]
        if h in bev:
            val['bev%d.off.qerr' % round(h*1e9)] = '%.2f' % bev[h]['qerr']
    for h in sorted(be['on']):
        for k in ON_KEYS:
            val['be%d.on.%s' % (round(h*1e9), k)] = '%.4g' % be['on'][h][k]
    for h in sorted(be['off']):                  # differences from the reference, per cent
        for k in ('td_off', 'tf', 'Eoff', 'Vpk'):
            val['be%d.off.%s.dev' % (round(h*1e9), k)] = pct(100*(be['off'][h][k]/mo[k] - 1))
            if h in bev:
                val['bev%d.off.%s.dev' % (round(h*1e9), k)] = pct(100*(bev[h][k]/mo[k] - 1))
        if h in bev:
            val['bev%d.off.td_ratio' % round(h*1e9)] = '%.0f' % (abs(bev[h]['td_off'] - mo['td_off'])
                                                                  / abs(be['off'][h]['td_off'] - mo['td_off']))
    for h in sorted(be['on']):
        for k in ('td_on', 'tr', 'Eon', 'Irr', 'Qrr', 'Erec'):
            val['be%d.on.%s.dev' % (round(h*1e9), k)] = pct(100*(be['on'][h][k]/mn[k] - 1))

    # ------------------------------------------------------------------------------------------ G
    part('G')
    trend = {}
    if quick:
        print('G. trends away from the datasheet point: skipped (--quick)')
    else:
        print('G. trends away from the datasheet point (model at 25 degC, curves of the datasheet at 125 and 150 degC:')
        print('   ratios to the value at the datasheet point)')

        def one(kind, T=T_END, **kw):
            dp = Dpt(q, d, kind, **kw)
            return (m_off if kind == 'off' else m_on)(dp.run(T, 4e-9, 'bdf2'), dp)

        ic_list = [x for x, _ in DS['Eoff_IC']]
        e_off = {i: one('off', I0=i)['Eoff'] for i in ic_list}
        e_on = {i: one('on', I0=i)['Eon'] for i in ic_list}
        ds_eoff, ds_eon = dict(DS['Eoff_IC'])[1000.0], dict(DS['Eon_IC'])[1000.0]
        ds_td, ds_tf = dict(DS['tdoff_IC'])[1000.0], dict(DS['tf_IC'])[1000.0]
        ds_eoff_rg, ds_eon_rg = DS['Eoff_RG'][0][1], DS['Eon_RG'][0][1]
        print('     IC [A]     Eoff J  ratio  datasheet     Eon J  ratio  datasheet')
        for (i, eo), (_, en) in zip(DS['Eoff_IC'], DS['Eon_IC']):
            print('     %6g   %8.3f  %5.2f  %5.2f      %8.3f  %5.2f  %5.2f' % (
                i, e_off[i], e_off[i]/e_off[1000.0], eo/ds_eoff, e_on[i], e_on[i]/e_on[1000.0], en/ds_eon))
        trend['ic'] = (ic_list, e_off, e_on)
        for i, eo in DS['Eoff_IC']:
            if i != 1000.0:
                chk('Eoff at %g A over Eoff at 1000 A' % i, e_off[i]/e_off[1000.0], eo/ds_eoff, 0.15*eo/ds_eoff)
        info('Eon at 2000 A over Eon at 1000 A', 'model %.2f, datasheet %.2f: too steep (limit of the model)'
             % (e_on[2000.0]/e_on[1000.0], dict(DS['Eon_IC'])[2000.0]/ds_eon))
        tdo = {i: one('off', I0=i, T=26e-6) for i, _ in DS['tdoff_IC']}
        print('     IC [A]   td(off) us  ratio  datasheet     tf us  ratio  datasheet')
        for (i, td_), (_, tf_) in zip(DS['tdoff_IC'], DS['tf_IC']):
            print('     %6g   %8.3f  %5.2f  %5.2f      %8.3f  %5.2f  %5.2f' % (
                i, tdo[i]['td_off'], tdo[i]['td_off']/tdo[1000.0]['td_off'], td_/ds_td, tdo[i]['tf'],
                tdo[i]['tf']/tdo[1000.0]['tf'], tf_/ds_tf))
        trend['td'] = tdo
        chk_true('td(off) falls with the current, as in the datasheet', tdo[100.0]['td_off'] > tdo[1000.0]['td_off'] > tdo[2000.0]['td_off'])
        info('tf at 100 A', 'model %.2f us (%.2f of the value at 1000 A), datasheet %.2f of it: opposite trend (limit of the model)'
             % (tdo[100.0]['tf'], tdo[100.0]['tf']/tdo[1000.0]['tf'], dict(DS['tf_IC'])[100.0]/ds_tf))
        rg_off = {r_: one('off', Rgx=r_, T=34e-6) for r_, _ in DS['Eoff_RG']}
        print('     RG(off) [Ohm]  Eoff J  ratio  datasheet   td(off) us')
        for r_, e_ in DS['Eoff_RG']:
            print('     %6g      %8.3f  %5.2f  %5.2f     %8.3f' % (r_, rg_off[r_]['Eoff'], rg_off[r_]['Eoff']/rg_off[39.0]['Eoff'],
                                                                  e_/ds_eoff_rg, rg_off[r_]['td_off']))
        trend['rgoff'] = rg_off
        info('Eoff at 78 Ohm over Eoff at 39 Ohm', 'model %.2f, datasheet %.2f: too steep (limit of the model)'
             % (rg_off[78.0]['Eoff']/rg_off[39.0]['Eoff'], dict(DS['Eoff_RG'])[78.0]/ds_eoff_rg))
        rg_on = {r_: one('on', Rgx=r_) for r_, _ in DS['Eon_RG']}
        print('     RG(on) [Ohm]   Eon J   ratio  datasheet')
        for r_, e_ in DS['Eon_RG']:
            print('     %6g      %8.3f  %5.2f  %5.2f' % (r_, rg_on[r_]['Eon'], rg_on[r_]['Eon']/rg_on[4.3]['Eon'], e_/ds_eon_rg))
        trend['rgon'] = rg_on
        for r_, e_ in DS['Eon_RG'][1:]:
            chk('Eon at %g Ohm over Eon at 4.3 Ohm' % r_, rg_on[r_]['Eon']/rg_on[4.3]['Eon'], e_/ds_eon_rg, 0.10*e_/ds_eon_rg)
        val['trend.eoff2000'] = '%.2f' % (e_off[2000.0]/e_off[1000.0])
        val['trend.eoff500'] = '%.2f' % (e_off[500.0]/e_off[1000.0])
        val['trend.eon2000'] = '%.2f' % (e_on[2000.0]/e_on[1000.0])
        val['trend.eon500'] = '%.2f' % (e_on[500.0]/e_on[1000.0])
        val['trend.eoff78'] = '%.2f' % (rg_off[78.0]['Eoff']/rg_off[39.0]['Eoff'])
        val['trend.eon86'] = '%.2f' % (rg_on[8.6]['Eon']/rg_on[4.3]['Eon'])
        val['trend.td100'] = '%.2f' % tdo[100.0]['td_off']
        val['trend.td2000'] = '%.2f' % tdo[2000.0]['td_off']
        val['trend.tf100'] = '%.2f' % tdo[100.0]['tf']
        val['trend.tf2000'] = '%.2f' % tdo[2000.0]['tf']
        val['trend.ds.eoff2000'] = '%.2f' % (dict(DS['Eoff_IC'])[2000.0]/ds_eoff)
        val['trend.ds.eoff500'] = '%.2f' % (dict(DS['Eoff_IC'])[500.0]/ds_eoff)
        val['trend.ds.eon2000'] = '%.2f' % (dict(DS['Eon_IC'])[2000.0]/ds_eon)
        val['trend.ds.eon500'] = '%.2f' % (dict(DS['Eon_IC'])[500.0]/ds_eon)
        val['trend.ds.eoff78'] = '%.2f' % (dict(DS['Eoff_RG'])[78.0]/ds_eoff_rg)
        val['trend.ds.eon86'] = '%.2f' % (dict(DS['Eon_RG'])[8.6]/ds_eon_rg)
        val['trend.td100r'] = '%.2f' % (tdo[100.0]['td_off']/tdo[1000.0]['td_off'])
        val['trend.td2000r'] = '%.2f' % (tdo[2000.0]['td_off']/tdo[1000.0]['td_off'])
        val['trend.tf100r'] = '%.2f' % (tdo[100.0]['tf']/tdo[1000.0]['tf'])
        val['trend.tf2000r'] = '%.2f' % (tdo[2000.0]['tf']/tdo[1000.0]['tf'])
        val['trend.ds.td100r'] = '%.2f' % (dict(DS['tdoff_IC'])[100.0]/ds_td)
        val['trend.ds.td2000r'] = '%.2f' % (dict(DS['tdoff_IC'])[2000.0]/ds_td)
        val['trend.ds.tf100r'] = '%.2f' % (dict(DS['tf_IC'])[100.0]/ds_tf)
        val['trend.ds.tf2000r'] = '%.2f' % (dict(DS['tf_IC'])[2000.0]/ds_tf)
        val['trend.td78'] = '%.1f' % rg_off[78.0]['td_off']

    # ------------------------------------------------------------------------------------------ H
    part('H')
    print('H. reference values for test_igbt_dyn_2.m (us, J, V, A, uC): variable step, and backward Euler')
    lines = []
    for kind, keys, extra in (('off', OFF_KEYS, ('dqg', 'ic0', 'vce0', 'itl0')), ('on', ON_KEYS, ('dqg', 'ic0', 'vce0', 'vD0'))):
        lines.append('ref.%s.var = struct(%s);' % (kind, ', '.join("'%s', %.6g" % (k, ref[kind][k]) for k in keys + extra)))
        for h in H_TEST:
            lines.append('ref.%s.be%d = struct(%s);' % (kind, round(h*1e9), ', '.join("'%s', %.6g" % (k, be[kind][h][k])
                                                                                      for k in keys + ('dqg',))))
    for s_ in lines:
        print(wrap_matlab(s_, '    '))
    for kind, keys in (('off', OFF_KEYS), ('on', ON_KEYS)):
        for name, m in (('var', ref[kind]),) + tuple(('be%d' % round(h*1e9), be[kind][h]) for h in H_TEST):
            for k in keys + ('dqg',):
                val['tab.%s.%s.%s' % (name, kind, k)] = '%.6g' % m[k]
    tpath = os.path.join(folder, 'test_igbt_dyn_2.m')
    if os.path.exists(tpath):
        with open(tpath, encoding='utf-8') as f:
            ttext = ' '.join(f.read().replace('...', ' ').split())
        missing = [s_ for s_ in lines if ' '.join(s_.split()) not in ttext]
        chk_true('test_igbt_dyn_2.m has these %d statements' % len(lines), not missing)
        for s_ in missing:
            print('      not in the test: ' + s_[:60] + ' ...')

    # ------------------------------------------------------------------------------------------ I
    part('I')
    libpath = os.path.join(up, 'igbt_dyn_2_lib.slx')
    if args and not os.path.exists(libpath):
        print('I. the library igbt_dyn_2_lib.slx: none next to %s, not checked' % folder)
    else:
        print('I. the library igbt_dyn_2_lib.slx (written by ssc_build) against igbt_dyn_2.ssc')
        try:
            lib = read_library(libpath)
        except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError) as err:
            lib = None
            print('      %s: %s' % (type(err).__name__, err))
        if chk_true('the library can be read: ../igbt_dyn_2_lib.slx', lib is not None):
            names = sorted(f[:-4] for f in os.listdir(folder) if f.endswith('.ssc'))
            chk_true('one block for each component: %s' % ', '.join(names), sorted(lib) == ['igbt_dyn_2.' + n for n in names])
            blk = lib.get('igbt_dyn_2.igbt_dyn_2')
            if chk_true('igbt_dyn_2.igbt_dyn_2: block in the library', blk is not None):
                side = list(S['sides'].values())
                ports = (side.count('left') + side.count('top'), side.count('right') + side.count('bottom'))
                chk_true('name of the block; ports: %d left or top, %d right or bottom' % ports,
                         blk['name'] == S['title'] and blk['ports'] == ports)
                diff = library_differences(S, blk)
                chk_true('%d parameters with defaults and units, %d variables with a target, %d observed'
                         % (len(S['par']), len(S['var']), len(S['observe'])), not diff)
                for s_ in diff:
                    print('      ' + s_)
                chk_true('description of the block: the header of the file (%d characters)' % len(S['desc']),
                         blk['desc'] == S['desc'])

    if figdir:
        val['nchk'], val['nfail'] = '%d' % nchk, '%d' % nfail
        for k, n in part_counts():
            val['nchk.%s' % k] = '%d' % n
        write_figures(figdir, q, d, run, ref, start, qg_run, berun, trend, val, q1)
        print('figures: tables and values written to %s' % figdir)

    print('%d checks, %d failed' % (nchk, nfail))
    print('ALL CHECKS PASSED' if nfail == 0 else 'SOME CHECKS FAILED')
    return 1 if nfail else 0


def write_figures(figdir, q, d, run, ref, start, qg_run, berun, trend, val, q1=None):
    """Tables of the figures of the note (pgfplots) and the numbers quoted in its text."""
    p = q.p
    os.makedirs(figdir, exist_ok=True)
    out = lambda name: os.path.join(figdir, name)
    # static characteristics
    v = np.linspace(0.0, 6.0, 241)
    gates = (9.0, 10.0, 11.0, 12.0, 13.0, 15.0, 20.0)
    write_table(out('output.dat'), ['vce'] + ['ic%g' % g for g in gates], [v] + [q.all(g, v)['ich0'] + q.all(g, v)['ilk'] for g in gates])
    write_table(out('output_ds.dat'), ['vce', 'ic'], list(zip(*DS['out'])))
    if q1 is not None:                       # around the origin at 15 V, with the first version
        v = np.linspace(-0.5, 3.5, 161)
        write_table(out('origin.dat'), ['vce', 'ic', 'ic_first'], [v, q.all(15.0, v)['ich0'] + q.all(15.0, v)['ilk'],
                                                                   q1.all(15.0, v)['ich0']])
    g = np.linspace(6.0, 14.0, 161)
    write_table(out('transfer.dat'), ['vge', 'ic'], [g, q.all(g, g)['ich0']])
    write_table(out('transfer_ds.dat'), ['vge', 'ic'], list(zip(*DS['transfer'])))
    # capacitances against vce at vge = 0 (above 0 V for the gate), in nF
    v = np.logspace(-1, np.log10(4000.0), 185)
    cgc, cce = cap_gc(p, -v), cap_ce(p, v)
    write_table(out('caps.dat'), ['vce', 'cies', 'coes', 'cres', 'cce'], [v, 1e9*(p['Cge'] + cgc), 1e9*(cce + cgc), 1e9*cgc, 1e9*cce])
    write_table(out('caps_ds.dat'), ['vce', 'cies', 'coes', 'cres', 'cce'],
                [[c[0] for c in DS['caps']], [c[1] for c in DS['caps']], [c[2] for c in DS['caps']], [c[3] for c in DS['caps']],
                 [c[2] - c[3] for c in DS['caps']]])
    # gate charge
    if qg_run is not None:
        Qg, vgi = 1e6*qg_run['Qg'], qg_run['vgi']
        m = (Qg >= 0) & (vgi <= 20.5)
        k = np.nonzero(m)[0][thin([vgi[m]], 1e-3)]
        write_table(out('gate_charge.dat'), ['qg', 'vge'], [Qg[k], vgi[k]])
        write_table(out('gate_charge_ds.dat'), ['qg', 'vge'], list(zip(*DS['gate_charge'])))
    # waveforms of the double pulse test, time in us from the command
    for kind, t1, t2 in (('off', 5.5e-6, 11.5e-6), ('on', 0.5e-6, 5.5e-6)):
        r = run[kind]
        t = r['t'] - 1e-6
        m = (t >= t1) & (t <= t2)
        cols = [r[k][m] for k in ('vce', 'ic', 'vgi', 'vge', 'ig', 'iD', 'vD', 'itl', 'p')]
        k = thin(cols, 5e-4)
        write_table(out('%s.dat' % kind), ['t', 'vce', 'ic', 'vgi', 'vge', 'ig', 'iD', 'vD', 'itl', 'p'],
                    [1e6*t[m][k]] + [c[k] for c in cols])
        tm = np.arange(t1, t2 + 1e-12, (t2 - t1)/12)        # coarse table for the marks
        write_table(out('%s_marks.dat' % kind), ['t', 'vce', 'ic', 'vgi', 'vge', 'ig', 'iD', 'vD', 'itl', 'p'],
                    [1e6*tm] + [np.interp(tm, t, r[k_]) for k_ in ('vce', 'ic', 'vgi', 'vge', 'ig', 'iD', 'vD', 'itl', 'p')])
    # whole turn-off: gate voltage with the delay and the plateau
    r = run['off']
    t = r['t'] - 1e-6
    m = (t >= -0.5e-6) & (t <= 14e-6)
    names = ('vce', 'ic', 'vgi', 'vge', 'ig', 'itl')
    cols = [r[k][m] for k in names]
    k = thin(cols, 5e-4)
    write_table(out('off_whole.dat'), ['t'] + list(names), [1e6*t[m][k]] + [c[k] for c in cols])
    tm = np.arange(-0.5e-6, 14e-6 + 1e-12, 0.75e-6)          # coarse table for the marks
    write_table(out('off_whole_marks.dat'), ['t'] + list(names), [1e6*tm] + [np.interp(tm, t, r[k_]) for k_ in names])
    # backward Euler, every sample
    for (kind, h, form), r in sorted(berun.items()):
        if kind == 'off' and h in (100e-9, 250e-9):
            t = r['t'] - 1e-6
            m = (t >= 5.5e-6 - 1e-12) & (t <= 11.5e-6 + 1e-12)
            write_table(out('off_be%d%s.dat' % (round(h*1e9), '' if form == 'Q' else '_v')), ['t', 'vce', 'ic', 'vgi'],
                        [1e6*t[m], r['vce'][m], r['ic'][m], r['vgi'][m]])
    # trends
    if trend:
        ic_list, e_off, e_on = trend['ic']
        write_table(out('trend_ic.dat'), ['ic', 'eoff', 'eoff_ds', 'eon', 'eon_ds'],
                    [ic_list, [e_off[i]/e_off[1000.0] for i in ic_list], [e/dict(DS['Eoff_IC'])[1000.0] for _, e in DS['Eoff_IC']],
                     [e_on[i]/e_on[1000.0] for i in ic_list], [e/dict(DS['Eon_IC'])[1000.0] for _, e in DS['Eon_IC']]])
        ii = [i for i, _ in DS['tdoff_IC']]
        tdo = trend['td']
        write_table(out('trend_td.dat'), ['ic', 'td', 'td_ds', 'tf', 'tf_ds'],
                    [ii, [tdo[i]['td_off']/tdo[1000.0]['td_off'] for i in ii], [x/dict(DS['tdoff_IC'])[1000.0] for _, x in DS['tdoff_IC']],
                     [tdo[i]['tf']/tdo[1000.0]['tf'] for i in ii], [x/dict(DS['tf_IC'])[1000.0] for _, x in DS['tf_IC']]])
        rr = [r_ for r_, _ in DS['Eoff_RG']]
        write_table(out('trend_rgoff.dat'), ['rg', 'eoff', 'eoff_ds'],
                    [rr, [trend['rgoff'][r_]['Eoff']/trend['rgoff'][39.0]['Eoff'] for r_ in rr],
                     [e/DS['Eoff_RG'][0][1] for _, e in DS['Eoff_RG']]])
        rr = [r_ for r_, _ in DS['Eon_RG']]
        write_table(out('trend_rgon.dat'), ['rg', 'eon', 'eon_ds'],
                    [rr, [trend['rgon'][r_]['Eon']/trend['rgon'][4.3]['Eon'] for r_ in rr],
                     [e/DS['Eon_RG'][0][1] for _, e in DS['Eon_RG']]])
    with open(out('values.tex'), 'w') as f:
        f.write('% numbers of the note, written by check_igbt_dyn_2.py --figures: do not edit\n')
        for k in sorted(val):
            f.write('\\expandafter\\def\\csname igv@%s\\endcsname{%s}\n' % (k, val[k]))


if __name__ == '__main__':
    sys.exit(main())
