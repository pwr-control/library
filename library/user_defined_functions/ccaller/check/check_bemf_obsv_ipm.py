#!/usr/bin/env python3
"""Checks of bemf_obsv_ipm: the observer bemf_obsv for a machine with ld != lq, with the start by injection.

The C code of the library is compiled with gcc and called through its C Caller functions. Around it, also in C
(bemf_obsv_ipm_drive.c): machine with constant ld and lq, inverter, measurement of the currents with resolution, noise,
offset and error of gain, current control at 50 Hz, speed control on omega_pu_hat_flt. The inverter is its mean voltage with
the error of the dead time; where "switches" is written it is the bridge with carrier, dead time and diodes.

Machine: 288 kW, 15 r/min, 120 poles; base 439.3 V, 437.0 A (peak of a phase), 94.25 rad/s. rs 0.0485, ld 0.320 pu;
    version 1   lq 0.432 pu, ld/lq 0.74
    version 2   lq 0.767 pu, ld/lq 0.42
Inverters, both with 1070 V of DC link:
    IGBT        4 kHz, sampling time 125 us, dead time 3 us, injection at 500 Hz
    SiC         10 kHz, sampling time 50 us, dead time 1.5 us, injection at 1 kHz
Tuning, the same everywhere: see params(). Amplitude of the injection 0.8 pu (version 1), 0.4 pu (version 2).

  A. with ld = lq, without injection and with fb_compensation = 0 the outputs are those of bemf_obsv, bit by bit;
  B. start from standstill at 12 angles of the rotor, 1 pu of load at standstill, 0.3 pu, reversal to -0.3 pu: with the mean
     voltage of the inverter and with the switches, machine alone (0.21 s to the rated speed) and with a turbine (4.5 s);
  C. start with the rotor already turning, 0.05 to 1 pu in the two directions (switches): the angle when it becomes known, the
     angle after it, the current while the observer looks at the back-EMF;
  D. constant speed from 0 to 1 pu: error of speed and angle, with 1 pu of load in the two directions (switches) and without
     load (mean voltage: with the switches and no current the dead time hides the back-EMF);
  E. constant speed 0.3 pu, 1 pu of load, one wrong value at a time: error of the angle with fb_compensation = 1 and 0;
  F. random runs with the switches: wrong rs (30 %), ld and lq (10 %), psi_m (5 %), dead time compensated from 0 to 100 %,
     noise, offset, inertia, friction, two speeds and two loads;
  G. hard starts: active load, large friction, rotor locked for 2 s, first angle at 90 degrees from the magnets;
  H. through zero speed at the largest torque (switches): steps of the reference from 1 to -1 pu and back, 0 and 0.15 pu;
  I. what it cannot do: a speed imposed from outside below 0.05 pu, where north and south cannot be told apart;
  J. more saliency, less flux and more fb_p (ld 0.3, lq 1.2, psi_m 0.7 pu, fb_p 0.4), motor and generator: the angle given back
     by fb_compensation must not make the PLL unstable;
  K. start from standstill with fb_p from 0.05 to 1;
  L. the observer alone while it looks for a rotor that turns: no current and, between the reference of the voltage and the voltage
     of the machine, a constant error of 0.05 pu in any direction. It is that of the dead time of the SiC inverter when the offset
     of the sensors keeps the currents of the three phases away from zero.

Run:  python3 check_bemf_obsv_ipm.py      (gcc and numpy, 75 s with 4 processors)
The output is kept in check_bemf_obsv_ipm_output.txt.
"""
import ctypes as ct
import math
import multiprocessing as mp
import pathlib
import subprocess
import sys
import tempfile

import numpy as np

CC = pathlib.Path(__file__).resolve().parent.parent
SOURCES = ['check/bemf_obsv_ipm_drive.c'] + ['src/%s.c' % f for f in (
    'bemf_obsv', 'bemf_obsv_simulink', 'bemf_obsv_ipm', 'bemf_obsv_ipm_simulink')]
W_B, U_B, I_B, U_DC = 94.248, 439.34, 436.99, 1070.0
# the members of drive_t, in the order of bemf_obsv_ipm_drive.c
NAMES = '''rs ld lq psi_m omega_bez t_a friction coulomb theta_0 omega_0 ts u_max u_dead i_knee steps t_dead i_lsb i_noise
i_offset i_gain c_rs c_ld c_lq c_psi_m omega_c kp ki i_max c_dead o_rs o_ld o_lq o_psi_m fb_p_1 p_1 fb_p_2 p_2 k_omega
k_theta comp_omega fb_comp fcut hf_voltage hf_frequency hf_pll_omega omega_hf_1 omega_hf_2 i_q_push m_scale u_dc
filtered'''.split()
INVERTERS = {'IGBT': (4e3, 3e-6, 500.0), 'SiC': (10e3, 1.5e-6, 1000.0)}
ALL = [(v, inv) for v in (1, 2) for inv in INVERTERS]
W, W_HAT, W_FLT, ERR, I_D, I_Q, TORQUE, STATE, WEIGHT = range(9)
RUN = 3
lib = None


class Drive(ct.Structure):
    _fields_ = [(n, ct.c_double) for n in NAMES]


def load(path):
    global lib
    lib = ct.CDLL(path)
    d, i, f = (np.ctypeslib.ndpointer(t, flags='C') for t in (float, np.int32, np.float32))
    lib.drive_run.argtypes = [ct.POINTER(Drive), ct.c_int, d, d, d, i, d]
    lib.drive_run.restype = None
    lib.listen_run.argtypes = [ct.POINTER(Drive), ct.c_double, ct.c_double, d]
    lib.listen_run.restype = None
    lib.compare_run.argtypes = [f, ct.c_int, f]


def pll(ts, w1=W_B, w2=4*W_B):
    """kalman_omega and kalman_theta for two real poles, as the function di_obs of the models: w1, w2 in rad/s."""
    p1, p2 = math.exp(-w1*ts), math.exp(-w2*ts)
    l1 = 2 - (p1 + p2)
    return (p1*p2 - 1 + l1)/ts, l1


def params(version, inverter, switches=False, **change):
    """Machine, inverter, control and observer. change: o_* and c_* are the values that observer and control believe."""
    f, dead, hf = INVERTERS[inverter]
    ts, lost = 0.5/f, U_DC*dead*f/U_B
    k_omega, k_theta = pll(ts)
    d = dict(
        rs=0.0485, ld=0.3197, lq={1: 0.4322, 2: 0.7668}[version], psi_m=1.0, omega_bez=W_B, t_a=0.214, friction=0.0, coulomb=0.0,
        theta_0=0.0, omega_0=0.0, ts=ts, u_max=U_DC/math.sqrt(3)/U_B, u_dead=0.0 if switches else lost, i_knee=0.02,
        steps=32 if switches else 0, t_dead=dead if switches else 0.0, i_lsb=0.513/I_B, i_noise=0.003, i_offset=0.002,
        i_gain=0.005, omega_c=2*math.pi*50, kp=5.0, ki=30.0, i_max=1.35, c_dead=lost,
        # observer
        fb_p_1=0.2, p_1=0.0, fb_p_2=0.2, p_2=0.0, k_omega=k_omega, k_theta=k_theta, comp_omega=2*W_B*ts, fb_comp=1.0, fcut=20.0,
        hf_voltage={1: 0.8, 2: 0.4}[version], hf_frequency=hf, hf_pll_omega=60.0, omega_hf_1=0.1, omega_hf_2=0.2, i_q_push=0.5,
        m_scale=1/U_B, u_dc=U_DC, filtered=1.0)
    d.update(change)
    for k in ('rs', 'ld', 'lq', 'psi_m'):
        d.setdefault('c_' + k, d[k])
        d.setdefault('o_' + k, d[k])
    return d


def run(d, t_end, speed=None, current=0.0, load_=0.0, locked=0.0):
    """speed (None: current i_s instead) and load: a number or ([times], [values]); locked: seconds from the start."""
    n = int(round(t_end/d['ts']))
    t = np.arange(n)*d['ts']

    def signal(x):
        return np.interp(t, *x) if isinstance(x, tuple) else np.full(n, float(x))
    out = np.zeros((n, 12))
    lib.drive_run(ct.byref(Drive(**d)), n, signal(np.nan if speed is None else speed), signal(current), signal(load_),
                  (t < locked).astype(np.int32), out)
    return t, out


def result(t, x, last=0.5):
    """Time of the start, largest speed before it, largest error of the angle after it [deg]; over the last part of the run
    mean error and half of its range [deg], mean error of the speed [pu]. The start: start_state is RUN to the end."""
    wait = np.nonzero(x[:, STATE] != RUN)[0]
    k = wait[-1] + 1 if len(wait) else 0
    if k >= len(t):
        return dict(start=np.inf, moved=np.abs(x[:, W]).max(), worst=np.inf, mean=np.inf, ripple=np.inf, dw=np.inf)
    e = np.degrees(x[:, ERR])
    end = t >= t[-1] - last
    return dict(start=t[k], moved=np.abs(x[:k + 1, W]).max(), worst=np.abs(e[min(k + int(0.05/t[1]), len(t) - 1):]).max(),
                mean=e[end].mean(), ripple=0.5*np.ptp(e[end]), dw=(x[end, W_HAT] - x[end, W]).mean())


# ---------------------------------------------------------------------------- the runs: (section, case, arguments)
def job(a):
    kind, case, arg = a
    return kind, case, globals()['run_' + kind](*arg)


def run_A(seed):
    """Samples with outputs different from bemf_obsv, for random parameters and signals: a turning voltage and noise."""
    r = np.random.default_rng(seed)
    n, ts = 1500, float(r.choice([125e-6, 50e-6, 250e-6]))
    k_omega, k_theta = pll(ts, r.uniform(0.5, 2)*W_B, r.uniform(2, 6)*W_B)
    p = [ts, r.uniform(0, 0.5), r.uniform(0, 0.2), r.uniform(0, 0.5), r.uniform(0, 0.2), r.uniform(50, 800), r.uniform(0.5, 2),
         r.uniform(0, 0.1), r.uniform(0.1, 0.8), r.uniform(0.5, 1.2), k_omega, k_theta, r.uniform(0, 0.1), r.uniform(0.5, 50),
         r.uniform(0.5, 1.5)]
    a = r.uniform(-1, 1)*p[5]*ts*np.arange(n) + r.uniform(-3, 3)
    b = a + r.uniform(-1, 1)
    x = np.stack([np.cos(a), np.sin(a), 0.5*np.cos(b), 0.5*np.sin(b)], 1) + 0.05*r.normal(size=(n, 4))
    return lib.compare_run(np.array(p, np.float32), n, x.astype(np.float32).ravel().copy())


def run_B(v, inv, switches, t_a, theta):
    s = max(t_a, 0.5)
    t = np.cumsum([0, 1.2, 0.8, 0.4*s, 0.5, 0.8*s, 1.0])
    d = params(v, inv, switches, t_a=t_a, theta_0=theta)
    return result(*run(d, t[-1], (t, [0, 0, 0, 0.3, 0.3, -0.3, -0.3]), load_=([0, 0.999, 1.0, 99], [0, 0, 1, 1])))


def run_C(v, inv, w, theta):
    """known: error of the angle when start_state becomes RUN; i_0: largest current while it is 0."""
    t, x = run(params(v, inv, True, theta_0=theta, omega_0=w, t_a=4.5), 1.2, w)
    k = np.argmax(x[:, STATE] == RUN)
    return dict(result(t, x), known=np.degrees(x[k, ERR]), i_0=np.hypot(x[:, I_D], x[:, I_Q])[x[:, STATE] == 0].max())


def run_D(v, inv, w, load_):
    """Means over whole turns of the magnets, at least 1 s: offset and gain of the sensors give an error that turns with them."""
    turn = 2*np.pi/(W_B*w) if w else 1.0
    last = turn*math.ceil(1/turn - 1e-9)
    return result(*run(params(v, inv, load_ != 0, theta_0=1.0, t_a=0.5), 3.2 + last, ([0, 0.6, 1.6, 9], [0, 0, w, w]),
                       load_=([0, 1.7, 1.8, 9], [0, 0, load_, load_])), last)


def run_E(v, inv, wrong, fb_comp):
    d = params(v, inv, theta_0=1.0, t_a=0.5, fb_comp=fb_comp)
    for k, x in wrong.items():
        for who in (('c_', 'o_') if k != 'dead' else ('c_',)):
            d[who + k] = d[who + k]*x
    return result(*run(d, 4.0, ([0, 0.6, 1.2, 9], [0, 0, 0.3, 0.3]), load_=([0, 1.3, 1.4, 9], [0, 0, 1, 1])), last=1.0)


def run_F(v, inv, seed):
    r = np.random.default_rng(seed)
    d = params(v, inv, True, theta_0=r.uniform(-np.pi, np.pi), t_a=0.214*(5/0.214)**r.uniform(), friction=r.uniform(0, 0.1),
               i_noise=r.uniform(0, 0.01), i_offset=r.uniform(-0.005, 0.005), i_gain=r.uniform(-0.01, 0.01))
    for k, x in (('rs', 0.3), ('ld', 0.1), ('lq', 0.1), ('psi_m', 0.05)):
        d['c_' + k] = d['o_' + k] = d[k]*(1 + r.uniform(-x, x))
    d['c_dead'] *= r.uniform()
    w, load_ = r.uniform(-1, 1, 2), r.uniform(-0.9, 0.9, 2)
    s = 2*max(d['t_a'], 0.3)
    t = np.cumsum([0, 1.5, s*abs(w[0]), 1.0, s*abs(w[1] - w[0]), 1.5])
    return result(*run(d, t[-1], (t, [0, 0, w[0], w[0], w[1], w[1]]),
                       load_=([0, 1.0, 1.01, t[3], t[3] + 0.01, 99], [0, 0, load_[0], load_[0], load_[1], load_[1]])))


def run_G(v, inv, change, load_, locked):
    t = 2.0 + locked + 2*max(change.get('t_a', 0.5), 0.5)
    return result(*run(params(v, inv, **change), t, ([0, 1.0 + locked, t - 1.0, t], [0, 0, 0.2, 0.2]), load_=load_, locked=locked))


def run_H(v, inv, t_a, w1, w2, load_):
    t, x = run(params(v, inv, True, theta_0=1.0, t_a=t_a), 4.0, ([0, 1.0, 1.001, 2.5, 2.501, 99], [0, 0, w1, w1, w2, w2]),
               load_=([0, 1.9, 1.901, 99], [0, 0, load_, load_]))
    k = t > 2.45
    return dict(result(t[k] - t[k][0], x[k]), rate=np.abs(np.diff(x[k, W])).max()/t[1])


def run_I(v, inv, w, theta):
    t, x = run(params(v, inv, theta_0=theta, omega_0=w, t_a=1e6, coulomb=0.0), 2.0)
    r = result(t, x)
    return dict(r, known=x[-1, STATE] == RUN, right=abs(r['mean']) < 30)


def run_J(w, load_):
    d = params(2, 'IGBT', ld=0.3, lq=1.2, psi_m=0.7, fb_p_1=0.4, fb_p_2=0.4, theta_0=1.0, t_a=1.0)
    return result(*run(d, 5.0, ([0, 1.0, 1.8, 9], [0, 0, w, w]), load_=([0, 2.0, 2.5, 9], [0, 0, load_, load_])), last=1.0)


def run_K(v, inv, fb_p, theta):
    return result(*run(params(v, inv, fb_p_1=fb_p, fb_p_2=fb_p, theta_0=theta, t_a=0.5), 3.5, ([0, 2.0, 2.6, 9], [0, 0, 0.3, 0.3])))


def run_L(inv, w, theta, angle):
    out = np.zeros(4)
    d = params(2, inv, theta_0=theta, omega_0=w)
    lib.listen_run(ct.byref(Drive(**d)), 0.05*math.cos(angle), 0.05*math.sin(angle), out)
    return dict(turning=out[0] == RUN, known=np.degrees(out[2]), dw=out[3])


WRONG = [('all the values right', {}), ('rs 20 % too low', dict(rs=0.8)), ('rs 20 % too high', dict(rs=1.2)),
         ('psi_m 5 % too low', dict(psi_m=0.95)), ('psi_m 5 % too high', dict(psi_m=1.05)),
         ('dead time not compensated', dict(dead=0.0)), ('lq 10 % too low', dict(lq=0.9)), ('lq 10 % too high', dict(lq=1.1))]
TURNING = (0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.5, 0.7, 1.0)
SLOW = (0.01, 0.03, 0.05, 0.07, 0.1)
SPEEDS = (0.0, 0.02, 0.05, 0.1, 0.15, 0.19, 0.25, 0.5, 0.75, 1.0)
STEPS = ((1.0, -1.0), (-1.0, 1.0), (1.0, 0.0), (1.0, 0.15))
ANGLES = np.arange(12)*np.pi/6
HARD = [('load 0.3 pu from the beginning, 4.5 s', dict(t_a=4.5), (0.3, -0.3), 0.0),
        ('load 0.1 pu from the beginning, 0.5 s', dict(t_a=0.5), (0.1, -0.1), 0.0),
        ('friction at standstill 0.3 pu', dict(t_a=0.5, coulomb=0.3), (0.0,), 0.0),
        ('rotor locked for 2 s', dict(t_a=0.5), (0.0,), 2.0),
        ('first angle at 90 degrees from the magnets', dict(t_a=0.5, i_noise=0.0, i_offset=0.0, i_gain=0.0), (0.0,), 0.0)]
FB_P = (0.05, 0.1, 0.4, 0.7, 1.0)
ALONE = {'0 to 0.17': (0.0, 0.1, 0.17), '0.23 to 0.4': (0.23, 0.3, 0.4), '0.5 to 1.3': (0.5, 0.7, 1.0, 1.3)}
N_A, N_F = 30, 20


def jobs():
    a = [('A', s, (s,)) for s in range(N_A)]
    for v, inv in ALL:
        a += [('B', (v, inv, sw, t_a), (v, inv, sw, t_a, th)) for sw, t_a in ((False, 0.214), (True, 0.214), (True, 4.5)) for th in ANGLES]
        a += [('C', (v, inv), (v, inv, s*w, th)) for w in TURNING for s in (1, -1) for th in ANGLES[::3] + 0.2]
        a += [('D', (v, inv, w), (v, inv, w, x)) for w in SPEEDS for x in (0.0, 1.0, -1.0)]
        a += [('E', (v, inv, name, c), (v, inv, wrong, c)) for name, wrong in WRONG for c in (1.0, 0.0)]
        a += [('F', (v, inv), (v, inv, s)) for s in range(N_F)]
        for name, change, loads, locked in HARD:
            th = ANGLES[::3] + 0.2 if 'first' not in name else 0.3 + np.pi/2*np.array([1, -1]) + 1e-3
            a += [('G', (v, inv, name), (v, inv, dict(change, theta_0=x), y, locked)) for x in th for y in loads]
        a += [('H', (v, inv, t_a), (v, inv, t_a, *w, x)) for t_a in (0.214, 1.0) for w in STEPS for x in (0.5, -0.5)]
        a += [('I', (v, inv, w), (v, inv, w, th)) for w in SLOW for th in ANGLES[::3] + 0.2]
        a += [('K', fb_p, (v, inv, fb_p, th)) for fb_p in FB_P for th in ANGLES[::3] + 0.2]
    a += [('L', (inv, k), (inv, s*w, th, y)) for inv in INVERTERS for k, x in ALONE.items() for w in x for s in (1, -1)
          for th in ANGLES[::2] + 0.1 for y in ANGLES[::2]]
    return a + [('J', x, (w, x)) for x in (1.0, -1.0) for w in (0.15, 0.2, 0.25, 0.3, 0.4)]


# ---------------------------------------------------------------------------- what comes out
failed = 0


def check(label, got, limit, fmt='%.3g'):
    """got must not be larger than the limit."""
    global failed
    ok = bool(got <= limit)
    failed += not ok
    print('   %-72s %9s   limit %-7s %s' % (label, fmt % got, fmt % limit, 'OK' if ok else 'FAIL'))


def main():
    with tempfile.TemporaryDirectory() as tmp:
        so = str(pathlib.Path(tmp)/'bemf_obsv_ipm.so')
        subprocess.run(['gcc', '-std=c99', '-O2', '-Wall', '-shared', '-fPIC', '-I', str(CC/'include'), '-o', so]
                       + [str(CC/f) for f in SOURCES] + ['-lm'], check=True)
        todo = jobs()
        with mp.Pool(initializer=load, initargs=(so,)) as pool:
            done = pool.map(job, todo, chunksize=2)
    r = {}
    for kind, case, x in done:
        r.setdefault((kind, case), []).append(x)

    def most(kind, case, what):
        return max(abs(x[what]) for x in r[kind, case])

    print('A. the same as bemf_obsv with ld = lq, hf_voltage = 0, fb_compensation = 0')
    check('outputs that differ, %d sets of parameters, %d samples' % (N_A, 1500*N_A), sum(r['A', s][0] for s in range(N_A)), 0, '%d')

    print('\nB. start from standstill at %d angles, 1 pu of load at standstill, 0.3 pu, -0.3 pu' % len(ANGLES))
    for v, inv, sw, t_a in [c for k, c in r if k == 'B']:
        c, name = (v, inv, sw, t_a), 'version %d %-4s %-8s %.1f s: ' % (v, inv, 'switches' if sw else 'mean', t_a)
        check(name + 'time of the start [s]', most('B', c, 'start'), 1.0, '%.2f')
        check(name + 'largest speed before it [pu]', most('B', c, 'moved'), 0.25 if t_a < 1 else 0.1, '%.2f')
        check(name + 'largest error of the angle after it [deg]', most('B', c, 'worst'), 12.0, '%.1f')

    print('\nC. rotor already turning, from -1 to 1 pu, 4 angles')
    for c in ALL:
        name = 'version %d %-4s ' % c
        check(name + 'error of the angle when it becomes known, %d runs [deg]' % len(r['C', c]), most('C', c, 'known'), 12.0, '%.1f')
        check(name + 'largest error from 50 ms later [deg]', most('C', c, 'worst'), 12.0, '%.1f')
        check(name + 'time of the start [s]', most('C', c, 'start'), 1.0, '%.2f')
        check(name + 'largest current in start_state 0 [pu]', most('C', c, 'i_0'), 0.3, '%.2f')

    print('\nD. constant speed, load 0 and +-1 pu: the largest of the three')
    print('   %-45s' % 'speed [pu]' + ''.join('%8g' % w for w in SPEEDS))
    for c in ALL:
        for what, fmt, name in (('dw', '%8.0e', 'speed, mean [pu]'), ('mean', '%8.2f', 'angle, mean [deg]'),
                                ('ripple', '%8.2f', 'angle, half of its range [deg]')):
            print('   version %d %-4s %-30s' % (*c, name) + ''.join(fmt % most('D', (*c, w), what) for w in SPEEDS))
    for name, speeds, top in (('injection alone, up to 0.05 pu', SPEEDS[:3], 3e-4), ('injection and flux, 0.1 to 0.19 pu', SPEEDS[3:6], 6e-4),
                              ('flux alone, from 0.25 pu', SPEEDS[6:], 1e-4)):
        check('mean error of the speed, %s [pu]' % name, max(most('D', (*c, w), 'dw') for c in ALL for w in speeds), top, '%.1e')
    check('mean error of the angle [deg]', max(most('D', (*c, w), 'mean') for c in ALL for w in SPEEDS), 0.6, '%.2f')
    check('half of the range of the angle [deg]', max(most('D', (*c, w), 'ripple') for c in ALL for w in SPEEDS), 6.0, '%.2f')

    print('\nE. 0.3 pu, 1 pu of load, one wrong value in observer and control: error of the angle [deg], fb_compensation 1 (0)')
    print('   %-28s' % '' + ''.join('   version %d %-4s' % c for c in ALL))
    for name, _ in WRONG:
        print('   %-28s' % name + ''.join('   %5.2f (%5.2f) ' % tuple(r['E', (*c, name, x)][0]['mean'] for x in (1.0, 0.0)) for c in ALL))
    for name, top in (('rs', 1.0), ('psi_m', 1.0), ('dead', 3.0), ('lq', 4.0)):
        check('largest with a wrong %s, fb_compensation 1 [deg]' % name, max(
            most('E', (*c, n, 1.0), 'mean') for c in ALL for n, x in WRONG if name in x), top, '%.2f')
    check('mean error of the speed in all these cases [pu]', max(most('E', c, 'dw') for k, c in r if k == 'E'), 2e-4, '%.1e')

    print('\nF. random runs with wrong values and switches, %d for each case' % N_F)
    for c in ALL:
        e = np.array([x['worst'] for x in r['F', c]])
        check('version %d %-4s largest error of the angle [deg], median %.1f' % (*c, np.median(e)), e.max(), 20.0, '%.1f')

    print('\nG. hard starts')
    for name, *_ in HARD:
        x = [y for c in ALL for y in r['G', (*c, name)]]
        check('%s: largest error, %d runs [deg]' % (name, len(x)), max(y['worst'] for y in x), 12.0, '%.1f')
        check('%s: time of the start [s]' % name, max(y['start'] for y in x), 3.0, '%.2f')

    print('\nH. through zero speed at the largest torque')
    for t_a in (0.214, 1.0):
        x = [y for c in ALL for y in r['H', (*c, t_a)]]
        check('%.1f s to the rated speed, up to %.0f pu/s: largest error, %d runs [deg]' % (t_a, max(y['rate'] for y in x), len(x)),
              max(y['worst'] for y in x), 20.0 if t_a < 1 else 12.0, '%.1f')

    print('\nI. speed imposed from outside: runs of %d in which the angle is known after 2 s' % (4*len(ALL)))
    for w in SLOW:
        x = [y for c in ALL for y in r['I', (*c, w)]]
        print('   %.2f pu: %d' % (w, sum(y['known'] for y in x)))
        check('of these, turned by 180 degrees', sum(y['known'] and not y['right'] for y in x), 0, '%d')

    print('\nJ. ld 0.3, lq 1.2, psi_m 0.7 pu, fb_p 0.4, load 1 pu, constant speed from 0.15 to 0.4 pu')
    for x, name in ((1.0, 'motor'), (-1.0, 'generator')):
        check('%s: largest error of the angle, %d runs [deg]' % (name, len(r['J', x])),
              max(abs(y['mean']) + y['ripple'] for y in r['J', x]), 5.0, '%.1f')

    print('\nK. start from standstill with other values of fb_p, then 0.3 pu: time of the start and largest error of the angle after it')
    for x in FB_P:
        check('fb_p %.2f: time of the start, %d runs [s]' % (x, len(r['K', x])), max(y['start'] for y in r['K', x]), 2.0, '%.2f')
        check('fb_p %.2f: largest error [deg]' % x, max(y['worst'] for y in r['K', x]), 12.0, '%.1f')

    print('\nL. the observer alone with a constant error of the voltage, 0.05 pu, and no current')
    for inv in INVERTERS:
        for k, speeds in ALONE.items():
            x = r['L', (inv, k)]
            if speeds[0] == 0.0:
                check('%-4s %s pu: runs of %d in which the rotor seems to turn' % (inv, k, len(x)), sum(y['turning'] for y in x), 0, '%d')
                continue
            check('%-4s %s pu: runs of %d in which it does not' % (inv, k, len(x)), sum(not y['turning'] for y in x), 0, '%d')
            check('%-4s %s pu: largest error of the angle [deg]' % (inv, k), max(abs(y['known']) for y in x), 6.0, '%.1f')
            check('%-4s %s pu: largest error of the speed [pu]' % (inv, k), max(abs(y['dw']) for y in x), 0.02, '%.3f')

    print('\n%s' % ('all the checks passed' if not failed else '%d checks FAILED' % failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
