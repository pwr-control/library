# test — test bench of the 27 bridges

| File                                   | Content                                                                                    |
|----------------------------------------|--------------------------------------------------------------------------------------------|
| `test_semiconductors_bridges.slx`      | model: the 27 bridges in 27 test cells, in five groups driven by the five PWM modulators of `../../modulators` |
| `test_semiconductors_bridges_param.m`  | script that creates the struct `tb` (modulation, dc link, load, solver, device data)        |
| `test_semiconductors_bridges_run.m`    | script that simulates the model (two runs) and checks every bridge; prints a PASS/FAIL table and plots |

## What the model contains

The root holds a `Clock` and five group subsystems, one per modulator: `modulator_hb` (the three
two-level half bridges), `modulator_1ph` (two-level full bridges), `modulator_3ph` (two-level
three-phase bridges), `modulator_1ph3L` (T-type and NPC full bridges, and the T-type and NPC half
bridges through a Bus Selector on `gate_cmds_ph1`) and `modulator_3ph3L` (T-type and NPC
three-phase bridges). Each group
contains `phase = 0`, its sine modulation at `tb.f_out` with index `tb.m_amp` (as `m ∈ [−1, 1]`
for the single-phase modulators, as duty cycles `0.5 + 0.5·m` for the half-bridge and three-phase
modulators), the modulator with `f = tb.fpwm`, `dead_time = tb.dead_time`, `tc = tb.tc`, gate
levels `tb.gate_on` / `tb.gate_off`, and the test cells it drives. Comment out a group (right
click → *Comment Out*) to skip its bridges.

Each test cell `test_<bridge>` holds one bridge instance with its mask set from `tb.ideal`,
`tb.igbt` or `tb.mos`, a dc supply (one `tb.Vdc` source for the two-level full and three-phase
bridges; two `tb.Vdc/2` sources with the midpoint connected to `np` for the three-level bridges and
used as return for the half bridges), a series R-L load (`tb.load`, star connected with floating
star point for the three-phase bridges), a current and a voltage sensor, a *Solver
Configuration* with local Backward Euler solver at `tb.tc` and fixed-cost iterations
(`tb.nonlin_iter` for the two-level cells, `tb.nonlin_iter_ttype` = 20 for the three-level cells,
T-type and NPC, see
the solver notes of the folder README), an *Electrical Reference*, and three
*To Workspace* blocks (`<bridge>_i`, `<bridge>_u`, `<bridge>_m`, sample time `tb.ts_log`).

Logged quantities: half bridges `i` and `u` of the leg against the dc midpoint; full bridges the
differential load current and voltage; three-phase bridges the phase-u current and the
line-to-line voltage u–v.

## Running it

MATLAB path: `semiconductors_bridges` with its subfolders, `../../modulators`,
`../../../foundation/pwr_electronics` (`bridges_ssc_lib.slx` and the package `+bridges_ssc`, the
power stages of the bridges) and `../../../foundation/semiconductors` (packages `+igbt_simple_2th`,
`+mos_simple_2th`); all are there when the repository is on the path with its subfolders.

```matlab
test_semiconductors_bridges_run
```

The model with the 27 bridges is over the limit of a MATLAB Home licence (at most 1000 nonvirtual
blocks per model, counted at compile time together with the blocks that Simscape adds for each
physical network), so the script runs it twice: first with the three-level groups commented out
(`modulator_hb`, `modulator_1ph`, `modulator_3ph`, 9 bridges), then with the two-level groups
commented out (`modulator_1ph3L`, `modulator_3ph3L`, 18 bridges). It restores the comment state of
the groups at the end, also after an error, and leaves the model unmodified.

The script prints, for every bridge, the expected and simulated fundamental of load current
and voltage (tolerance 6 %, which covers dead time and device drops), the total mean losses
(clamp diodes included) and the maximum junction temperature rise over the last fundamental period,
and a verdict:

| Topology            | Expected fundamentals (`m = tb.m_amp`, `Z = |R + jωL|`)                 |
|---------------------|--------------------------------------------------------------------------|
| half bridge         | `U1 = m·Vdc/2` (vs midpoint), `I1 = U1/Z`                                |
| full bridge         | `U1 = m·Vdc`, `I1 = U1/Z`                                                |
| three-phase bridge  | `U1(line) = √3·m·Vdc/2`, `I1 = (m·Vdc/2)/Z`                              |

The 2th bridges pass when, in addition, the total losses are positive and finite and at least
one junction temperature rises. With the default `tb`, 800 V, 0.8 modulation index and a
2 Ω / 2 mH load, the load currents are about 150 A (half and three-phase) and 300 A (full
bridge), within the ratings of the default devices. Three fundamental periods (60 ms) at
`tc = 1 µs` take a few minutes (about 10 minutes for the two runs on a desktop PC: 1 minute for
the two-level groups, 8 to 10 for the three-level ones); comment out the groups that are not needed
to go faster.

The model was generated by `../tools/generate_test_model.py`. First results (2026-10-31, Davide):
the two-level cells pass with 5 nonlinear iterations (three-phase IGBT 2.6 kW and 17.6 K, MOSFET
374 W and 9.1 K at 148 A); the T-type MOSFET cell stopped at 0.9 ms with the junction temperature
below 0 K with 5 nonlinear iterations; it passes with 10, 20 and 50 (default 20).

### Results with the Simscape language bridges (2026-12-05, MATLAB R2026b)

Since rev. 03 of the bridges (one Simscape component + one MATLAB Function per block) the whole
model, five groups and 18 bridges, runs in one simulation with a MATLAB Home licence (at most 1000
nonvirtual blocks); with the former Simulink cells it exceeded the limit and had to be run one
group at a time. 18 of 18 PASS, wall time 544 s:

| Bridge                                              | I1 [A] | U1 [V] | Ploss [W] | ΔTj max [K] |
|-----------------------------------------------------|-------:|-------:|----------:|------------:|
| `half_bridge_two_level_ideal_switch`                | 148.1  | 311.8  |           |             |
| `half_bridge_two_level_igbt_simple_2th`             | 147.5  | 310.5  |   864.9   |   17.71     |
| `half_bridge_two_level_mos_simple_2th`              | 148.0  | 311.6  |   123.3   |    8.02     |
| `half_bridge_three_level_ttype_ideal_switch`        | 147.9  | 304.8  |           |             |
| `half_bridge_three_level_ttype_igbt_simple_2th`     | 147.0  | 303.1  |   894.3   |    9.41     |
| `half_bridge_three_level_ttype_mos_simple_2th`      | 147.7  | 304.5  |   149.0   |    4.62     |
| `full_bridge_two_level_ideal_switch`                | 295.9  | 623.2  |           |             |
| `full_bridge_two_level_igbt_simple_2th`             | 294.5  | 620.3  |  3565.8   |   36.45     |
| `full_bridge_two_level_mos_simple_2th`              | 295.6  | 622.6  |   608.7   |   19.71     |
| `full_bridge_three_level_ttype_ideal_switch`        | 295.4  | 608.9  |           |             |
| `full_bridge_three_level_ttype_igbt_simple_2th`     | 293.6  | 605.0  |  3729.0   |   19.85     |
| `full_bridge_three_level_ttype_mos_simple_2th`      | 295.0  | 607.9  |   743.6   |   11.78     |
| `three_phase_bridge_two_level_ideal_switch`         | 148.1  | 540.2  |           |             |
| `three_phase_bridge_two_level_igbt_simple_2th`      | 147.5  | 537.9  |  2593.7   |   17.56     |
| `three_phase_bridge_two_level_mos_simple_2th`       | 148.0  | 539.8  |   373.8   |    8.10     |
| `three_phase_bridge_three_level_ttype_ideal_switch` | 147.8  | 527.5  |           |             |
| `three_phase_bridge_three_level_ttype_igbt_simple_2th` | 147.0 | 524.6 |  2686.4   |    9.36     |
| `three_phase_bridge_three_level_ttype_mos_simple_2th`  | 147.7 | 526.9 |   450.1   |    4.64     |

Expected fundamentals: 152.6 A / 320.0 V (half bridge), 305.3 A / 640.0 V (full bridge), 152.6 A /
554.3 V line-to-line (three-phase bridge). Against the former Simulink bridges, run group by group
on the same day, all values are equal to the printed digits except the temperature rise of two
MOSFET bridges: the two-level half bridge went from 43426 K to 8.02 K and the two-level
three-phase bridge from 9.14 K to 8.10 K. The former cells left the snubber and the
sample-and-hold / switching-energy states of the devices free at t = 0, and the initialization
picked non-physical values for them (about 1e8 W of loss at t = 0 in the half bridge); the new
cells start them from high-priority targets. The three-level rows of this table were obtained with
the three-level modulators before their correction of 2026-12-05 (see the next section).

### Results with the NPC bridges and the corrected three-level modulators (2026-12-05, MATLAB R2026b)

27 of 27 PASS in the two runs (about 1 minute for the two-level groups, 10 for the three-level ones).
The two-level bridges give the values of the table above. The three-level bridges, T-type and NPC,
with the three-level modulators corrected in this revision (see below):

| Bridge                                              | I1 [A] | U1 [V] | Ploss [W] | ΔTj max [K] |
|-----------------------------------------------------|-------:|-------:|----------:|------------:|
| `half_bridge_three_level_ttype_ideal_switch`        | 150.2  | 314.7  |           |             |
| `half_bridge_three_level_ttype_igbt_simple_2th`     | 149.4  | 313.0  |   546.1   |    9.57     |
| `half_bridge_three_level_ttype_mos_simple_2th`      | 150.1  | 314.5  |    93.3   |    4.23     |
| `half_bridge_three_level_npc_ideal_switch`          | 150.1  | 314.4  |           |             |
| `half_bridge_three_level_npc_igbt_simple_2th`       | 148.9  | 312.0  |   618.9   |    9.51     |
| `half_bridge_three_level_npc_mos_simple_2th`        | 149.2  | 312.5  |   266.5   |   11.80     |
| `full_bridge_three_level_ttype_ideal_switch`        | 300.2  | 628.8  |           |             |
| `full_bridge_three_level_ttype_igbt_simple_2th`     | 298.3  | 624.9  |  2346.5   |   20.22     |
| `full_bridge_three_level_ttype_mos_simple_2th`      | 299.8  | 628.0  |   530.2   |   11.06     |
| `full_bridge_three_level_npc_ideal_switch`          | 299.7  | 627.7  |           |             |
| `full_bridge_three_level_npc_igbt_simple_2th`       | 297.0  | 622.2  |  2719.0   |   20.06     |
| `full_bridge_three_level_npc_mos_simple_2th`        | 297.7  | 623.7  |  1257.2   |   23.67     |
| `three_phase_bridge_three_level_ttype_ideal_switch` | 150.2  | 544.8  |           |             |
| `three_phase_bridge_three_level_ttype_igbt_simple_2th` | 149.3 | 541.8 |  1637.1   |    9.52     |
| `three_phase_bridge_three_level_ttype_mos_simple_2th`  | 150.1 | 544.4 |   281.3   |    4.25     |
| `three_phase_bridge_three_level_npc_ideal_switch`   | 150.0  | 544.2  |           |             |
| `three_phase_bridge_three_level_npc_igbt_simple_2th` | 148.9 | 540.0  |  1854.7   |    9.46     |
| `three_phase_bridge_three_level_npc_mos_simple_2th`  | 149.1 | 540.9  |   803.9   |   11.86     |

All three-level bridges are within 2.8 % of the expected fundamentals, the two-level ones within
3.5 % (each dead time costs a step of the full dc voltage in a two-level leg, half of it in a
three-level leg). The NPC 2th bridges give about 0.3 % less voltage than the T-type ones (two
devices in series in the P and N states).

Loss split of the half bridges over the last period, transistor / diode die in W (the MOSFET
bridges have the body diode in the transistor die, `two_die_m = 0`):

| Half bridge    | Q1           | Q2           | Q3           | Q4           | clamps D1 + D2 | total |
|----------------|--------------|--------------|--------------|--------------|---------------:|------:|
| T-type IGBT    | 173.7 / 1.2  | 27.4 / 70.7  | 27.2 / 70.6  | 174.0 / 1.3  |              – | 546.1 |
| NPC IGBT       | 172.5 / 1.1  | 65.0 / 0.1   | 64.8 / 0.1   | 172.9 / 1.2  |          141.2 | 618.9 |
| T-type MOSFET  | 31.4         | 15.5         | 14.9         | 31.5         |              – |  93.3 |
| NPC MOSFET     | 31.3         | 14.9         | 14.8         | 31.4         |          174.0 | 266.5 |

The outer devices switch the same current at the same voltage in both legs. The clamp diodes of
the NPC take over the free-wheeling and recovery of the diodes of Q2/Q3 of the T-type (71 W per
diode with the IGBT data in both), and the NPC inner IGBTs conduct in P or N and in O, the T-type
ones only in O (+38 W each). With the MOSFET defaults the clamp diodes have the data of the SiC
body diode (knee 4.5 V) and carry the O-state current that the T-type leg carries in the two
synchronous channels: +174 W, which is the conduction loss of the clamp diodes. With the data of
the clamp diodes of an actual NPC module the difference changes accordingly. The full and
three-phase bridges split in the same way.

**Three-level modulators corrected in this revision** (found with this test bench, checked with
the modulators alone at constant modulation). `single_phase_three_levels_PWM_modulator` and
`three_phase_three_levels_PWM_modulator` switched the inner device of the active half wave off for
one sample (1 µs, the dead time here) at every carrier peak (Q2, m > 0) or valley (Q3, m < 0): the
dead time moves the comparator threshold of the inner device to 1 − dead_time·f (dead_time·f),
inside the range of the carrier, also when the other device of the pair never turns on. With a
positive current in the positive half wave the leg went O → N → O once per PWM period: Q2 turned
off and on again at full current and the diode of Q4 recovered (Q3 and the diode of Q1 in the
negative half wave), with a −Vdc/2 pulse of 1 µs per period in the output voltage. Now a device is
kept on while the other device of its pair cannot turn on in the carrier period (see the
[modulators](../../README.md#modulators)). With the former modulators (same bridges, same day) the
half bridges gave T-type IGBT 894.3 W (Q1 170.8 / 51.5, Q2 156.5 / 68.3, Q3 156.6 / 68.2, Q4
171.0 / 51.4), NPC IGBT 967.0 W (Q2 and Q3 193.4 / 1.2 each, clamps 136.3), T-type MOSFET 149.0 W
and NPC MOSFET 308.3 W, and about 3 % less voltage (for example 304.8 V instead of 314.7 V for the
T-type ideal-switch half bridge): the 51 W of the diodes of Q1 and Q4 and about 130 W per inner
IGBT came from the extra commutations.
