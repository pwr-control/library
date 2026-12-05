# bridges_ssc — power stages of the semiconductors_bridges blocks (Simscape language)

Package `+bridges_ssc`, folder `foundation/pwr_electronics`. Rev. 00, 2026-12-05.

The 18 masked bridges of [`masked_models/semiconductors_bridges`](../../../masked_models/semiconductors_bridges)
(half / full / three-phase bridge × two-level / three-level T-type × ideal switch / `mos_simple_2th` /
`igbt_simple_2th`) each hold **one Simscape block** of this package, the whole power stage, plus a
MATLAB Function for the measurements. This package has two layers:

| Layer | Files | Written by |
|-------|-------|------------|
| switch cells, sub-package `+cells` | `ideal_switch_cell.ssc`, `igbt_simple_2th_cell.ssc`, `mos_simple_2th_cell.ssc` | hand |
| bridges, package root | 18 files `<topology>_<two_level\|three_level_ttype>_<family>.ssc`, one per masked block, same name | `update_semiconductors_bridges.m` |

**Do not edit the 18 bridge files**: they are written by
[`update_semiconductors_bridges.m`](../../../masked_models/semiconductors_bridges/update_semiconductors_bridges.m)
from the cells (their parameter sections are copied) and from the topology rules in that function.
Change a cell or the function, then rebuild.

## Switch cells (`+cells`)

One switching device with everything that the former Simulink cell `Qk` held: device, antiparallel
diode, RC snubber, thermal network and measurements. Ports: two electrical nodes (`C`/`E` or
`D`/`S`), the gate input `g` and the measurement output `M`, both dimensionless.

| Cell | Members | `M` |
|------|---------|-----|
| `ideal_switch_cell` | Foundation *Controlled Switch* (`R_closed = Ron`, `G_open` 1e-8 S, `Threshold = Vth`), *Diode* (piecewise linear, `Vf`, `Rd`, 1e-8 S) antiparallel, *Capacitor* with series resistance as RC snubber (`Csn`, `Rsn`), *Current Sensor* on `C` | [2x1]: current C → E (switch + snubber − diode) [A], voltage C − E [V] |
| `igbt_simple_2th_cell` | `igbt_simple_2th.igbt_simple_2th` (gate through a PS gain of 1 V: the command is in volts), RC snubber, per die (`Ht` IGBT, `Hd` diode) junction mass `Cth_j`, `Rth_jh`, heatsink mass `m_hs·c_hs`, `Rth_ha`, ambient source `Tamb`, two absolute temperature sensors | [9x1]: IGBT current [A], voltage C − E [V], IGBT losses [W], IGBT junction and heatsink temperature [K], diode current [A] (negative when the diode conducts), diode losses [W], diode junction and heatsink temperature [K] |
| `mos_simple_2th_cell` | `mos_simple_2th.mos_simple_2th` (gate compared with `G_th`), RC snubber, the same two thermal networks | [9x1]: as the IGBT cell, with the channel current D → S (negative in synchronous rectification) and the forward diode current (positive when the diode conducts); with `two_die = 0` the diode losses go to the transistor die |

The temperatures leave the cells as absolute values; the MATLAB Function of the masked block turns
them into the differences junction − heatsink and heatsink − ambient of the bus `m`. Parameters are
in the units of the masks (mOhm, mJ, µs, degC for `Tamb` / `Tj_ref` through
`Conversion = absolute`), so the masked blocks pass their variables through unchanged.

**Initial state.** Every state that is not fixed by the circuit has a high-priority target: snubber
capacitors discharged, sample-and-hold, blocking-voltage and switching-energy states of the devices
at their defaults (0, `vbl` = 600 V for the MOSFET), thermal masses at `Tamb`. With these left free,
as they were in the former Simulink cells, the initialization of a stiff bridge can pick
non-physical values: the first test run of the MOSFET half bridge started with kA in the snubbers
and −1.7e12 J in a switching-energy state and stopped after one step with a junction below 0 K; the
same effect gave the 43426 K junction rise of the former Simulink MOSFET half bridge in the test
bench.

## Bridge components (package root)

Composite components: an array of cells `Q(1..n)` (`for k = 1:n components ... end`) with all cell
parameters passed through, the gate vector `G` split onto the cells, the topology connections and
the cell outputs concatenated into `M` (`[Q(1).M; ...; Q(n).M]`).

| Port | Kind | Notes |
|------|------|-------|
| `dcp` (`udc(+)`), `np` (T-type only), `dcm` (`udc(-)`) | electrical, left | dc terminals |
| `u` / `acp`, `acm` (`uac(+)`, `uac(-)`) / `u`, `v`, `w` | electrical, right | ac terminals of half / full / three-phase bridge |
| `G` | input [n x 1], dimensionless | gate commands Q1..Qn |
| `M` | output [n·2 or n·9 x 1], dimensionless | the outputs of Q1, then Q2, ... |

Device numbering as in the masked bridges: two-level legs Q(2j−1) upper (collector on `udc(+)`),
Q(2j) lower; T-type legs Q1 `udc(+)` → ac, Q2 `np` → common emitter, Q3 ac → common emitter, Q4
ac → `udc(-)`, then Q5..Q8, Q9..Q12 for the next legs. The header of each file lists its devices.

## Build

From MATLAB, in `masked_models/semiconductors_bridges`:

```matlab
update_semiconductors_bridges          % bridge .ssc files, ssc_build bridges_ssc, the 18 libraries
update_semiconductors_bridges('ssc')   % only the .ssc files and bridges_ssc_lib.slx
```

`ssc_build bridges_ssc` (run from `foundation/pwr_electronics`, done by the function) needs
`foundation/semiconductors` on the path for `igbt_simple_2th` and `mos_simple_2th`. It writes
`bridges_ssc_lib.slx` next to the package; the masked bridges link its blocks (found by
`ComponentPath`, not by the block name). Commit the `.ssc` files, `bridges_ssc_lib.slx` and the 18
libraries together.

## Block count

A masked bridge holds 5 nonvirtual blocks whatever the topology and the device family (the
Simscape block, the Simulink-PS and PS-Simulink converters, the MATLAB Function and the S-Function
inside it); the former
Simulink bridges, one subsystem of Simscape and Simulink blocks per device, held from 14 (two-level
ideal half bridge) to 228 (T-type three-phase bridge with 2th devices), 1620 for the 18 bridges
together (counted with `find_system(..., 'Virtual', 'off')` on 2026-12-05). The test bench with all
18 bridges now fits in one run of a MATLAB Home licence (at most 1000 nonvirtual blocks per
model).
