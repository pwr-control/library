# semiconductors_bridges — switching cells and bridges

Masked Simulink/Simscape blocks of the converter power stages, one block per `.slx` file. The
folder holds exactly one family of bridges with one interface, all built by
[`update_semiconductors_bridges.m`](update_semiconductors_bridges.m):

|                        | half bridge                                   | full bridge                                   | three-phase bridge                                          |
|------------------------|-----------------------------------------------|-----------------------------------------------|-------------------------------------------------------------|
| two-level, ideal switch | `half_bridge/half_bridge_two_level_ideal_switch`        | `full_bridge/full_bridge_two_level_ideal_switch`        | `three_phase_bridge/three_phase_bridge_two_level_ideal_switch`        |
| two-level, MOSFET       | `half_bridge/half_bridge_two_level_mos_simple_2th`      | `full_bridge/full_bridge_two_level_mos_simple_2th`      | `three_phase_bridge/three_phase_bridge_two_level_mos_simple_2th`      |
| two-level, IGBT         | `half_bridge/half_bridge_two_level_igbt_simple_2th`     | `full_bridge/full_bridge_two_level_igbt_simple_2th`     | `three_phase_bridge/three_phase_bridge_two_level_igbt_simple_2th`     |
| T-type, ideal switch    | `half_bridge/half_bridge_three_level_ttype_ideal_switch`  | `full_bridge/full_bridge_three_level_ttype_ideal_switch`  | `three_phase_bridge/three_phase_bridge_three_level_ttype_ideal_switch`  |
| T-type, MOSFET          | `half_bridge/half_bridge_three_level_ttype_mos_simple_2th`| `full_bridge/full_bridge_three_level_ttype_mos_simple_2th`| `three_phase_bridge/three_phase_bridge_three_level_ttype_mos_simple_2th`|
| T-type, IGBT            | `half_bridge/half_bridge_three_level_ttype_igbt_simple_2th`| `full_bridge/full_bridge_three_level_ttype_igbt_simple_2th`| `three_phase_bridge/three_phase_bridge_three_level_ttype_igbt_simple_2th`|
| NPC, ideal switch       | `half_bridge/half_bridge_three_level_npc_ideal_switch`    | `full_bridge/full_bridge_three_level_npc_ideal_switch`    | `three_phase_bridge/three_phase_bridge_three_level_npc_ideal_switch`    |
| NPC, MOSFET             | `half_bridge/half_bridge_three_level_npc_mos_simple_2th`  | `full_bridge/full_bridge_three_level_npc_mos_simple_2th`  | `three_phase_bridge/three_phase_bridge_three_level_npc_mos_simple_2th`  |
| NPC, IGBT               | `half_bridge/half_bridge_three_level_npc_igbt_simple_2th` | `full_bridge/full_bridge_three_level_npc_igbt_simple_2th` | `three_phase_bridge/three_phase_bridge_three_level_npc_igbt_simple_2th` |

The block inside each library has the same name as the file. It holds one Simscape language
component, `bridges_ssc.<name>` of
[`foundation/pwr_electronics/+bridges_ssc`](../../foundation/pwr_electronics/+bridges_ssc), with the
whole power stage (all switch cells, clamp diodes, snubbers and thermal networks), and one MATLAB
Function for the measurements; see [Inside a block](#inside-a-block). Three device families:

- **ideal switch** — Simscape Foundation *Switch* (controlled switch) with an antiparallel
  piecewise-linear *Diode* and an RC snubber. Fast, no losses; it measures current and voltage of
  every device.
- **mos_simple_2th** — the loss-oriented MOSFET component
  [`foundation/semiconductors/+mos_simple_2th`](../../foundation/semiconductors/+mos_simple_2th)
  (resistive bidirectional channel, PWL diode, switching energies scaled from one datasheet
  point, two thermal ports), one junction-heatsink-ambient thermal network per die.
- **igbt_simple_2th** — the IGBT component
  [`foundation/semiconductors/+igbt_simple_2th`](../../foundation/semiconductors/+igbt_simple_2th)
  (knee + slope conduction, Eon/Eoff/Err scaled from one datasheet point, two thermal ports),
  same thermal network.

The NPC bridges add two clamp diodes per leg: piecewise-linear diodes with the diode data and
snubber of the switch cells in the ideal switch bridges, loss-oriented diodes (knee + slope,
recovery energy scaled from one datasheet point) with their own thermal network in the 2th
bridges (mask group *Clamp diodes*, [below](#clamp-diodes-of-the-npc-2th-bridges)).

The bridges need `foundation/pwr_electronics` on the MATLAB path (`bridges_ssc_lib.slx` and the
package `+bridges_ssc`) and, for the 2th families, `foundation/semiconductors` (packages
`+igbt_simple_2th`, `+mos_simple_2th`); both are there when the repository is on the path with its
subfolders. The 27 bridges use nothing from MathWorks beyond Simscape Foundation. The 23 legacy
models in the folder root (Simscape Electrical devices, see
[below](#legacy-models-in-the-folder-root)) are kept for now because the models of
`modelization-and-control` still link them; the new names carry `two_level` /
`three_level_ttype` / `three_level_npc` so that none of them collides with a legacy file.

Folder layout:

```
semiconductors_bridges/
├── half_bridge/          9 libraries + README (device numbering, ports)
├── full_bridge/          9 libraries + README
├── three_phase_bridge/   9 libraries + README
├── private/              code of the MATLAB Function blocks (bridge_meas_ideal.m, bridge_meas_2th.m,
│                         bridge_meas_2th_npc.m)
├── test/                 test_semiconductors_bridges.slx + param/run scripts + README
├── tools/                Python generator of the test model
├── update_semiconductors_bridges.m   builds the 27 bridge components and the 27 libraries
└── *.slx                 23 legacy models (unchanged, to be removed once modelization-and-control
                          has been moved to the new bridges)

foundation/pwr_electronics/
├── +bridges_ssc/         the 27 bridge components (written by update_semiconductors_bridges.m)
│   └── +cells/           the three switch cells, the two clamp diode cells of the NPC bridges and
│                         the clamp diode device clamp_diode_th (written by hand)
└── bridges_ssc_lib.slx   built by ssc_build bridges_ssc, linked by the 27 libraries
```

## Common interface

### Ports

| Port            | Kind                 | Side  | Notes                                                                 |
|-----------------|----------------------|-------|-----------------------------------------------------------------------|
| `gate_commands` | Simulink bus in      | left  | from the PWM modulators of [`../modulators`](../modulators), see below |
| `m`             | Simulink bus out     | right | measurements, flat bus, element names below                           |
| `udc(+)`        | electrical           | left  | LConn1                                                                 |
| `np`            | electrical           | left  | LConn2, three-level (T-type, NPC) only: dc-link midpoint (neutral point) |
| `udc(-)`        | electrical           | left  | LConn2 (two-level) or LConn3 (three-level)                            |
| `u` / `uac(+)`, `uac(-)` / `u`, `v`, `w` | electrical | right | ac terminals: RConn1.. (half / full / three-phase)        |

No dc-link capacitor is included: connect the dc terminals to a source or to the dc link
blocks of [`../dclinks`](../dclinks) (`dclink_for_two_levels`, `dclink_for_three_levels`, whose
midpoint goes to `np`).

### Device numbering and gate commands

Two-level legs: the upper device (collector/drain on `udc(+)`) has the odd number, the lower
one the even number. T-type legs have four devices numbered Q1..Q4, Q5..Q8, Q9..Q12 in leg order:

| T-type device | Position                                          | Leg state when on       |
|---------------|---------------------------------------------------|-------------------------|
| Q1            | `udc(+)` → midpoint (collector on `udc(+)`)       | P (with Q2)             |
| Q2            | `np` → common emitter (collector on `np`)         | O (with Q3)             |
| Q3            | midpoint → common emitter (collector on midpoint) | O (with Q2)             |
| Q4            | midpoint → `udc(-)` (collector on midpoint)       | N (with Q3)             |

Q2 and Q3 are in anti-series with common emitter (source); Q2 is on the `np` side. The same
convention is used by `foundation/pwr_electronics/+ideal_bridges`, by the three-level modulators
(Q1/Q3 and Q2/Q4 complementary) and by `afe_single_phase_ttype`.

NPC legs have four devices in series from `udc(+)` to `udc(-)`, numbered as the T-type devices
(Q1..Q4, Q5..Q8, Q9..Q12 in leg order), and two clamp diodes per leg, D1..D2 for the first leg,
D3..D4 for the second, D5..D6 for the third:

| NPC element | Position                                                   | Leg state when on       |
|-------------|------------------------------------------------------------|-------------------------|
| Q1          | `udc(+)` → upper inner node x1 (collector on `udc(+)`)     | P (with Q2)             |
| Q2          | x1 → ac terminal (collector on x1)                         | P (with Q1), O (with Q3) |
| Q3          | ac terminal → lower inner node x2 (collector on the ac terminal) | O (with Q2), N (with Q4) |
| Q4          | x2 → `udc(-)` (collector on x2)                            | N (with Q3)             |
| D1 (odd)    | `np` → x1 (anode on `np`)                                  | O, positive output current (with Q2) |
| D2 (even)   | x2 → `np` (cathode on `np`)                                | O, negative output current (with Q3) |

The states are those of the T-type leg (P = Q1 + Q2, O = Q2 + Q3, N = Q3 + Q4), so the NPC
bridges read the same gate bus as the T-type bridges and are driven by the same modulators. The
three-level modulators never go directly between P and N and switch one complementary pair at a
time, so the outer device of a half always turns off before the inner one, as the NPC leg needs
(since their correction of 2026-12-05: before it, above |m| = 1 − `dead_time·f` Q1 and Q2 turned
off in the same sample at the carrier peak, see the [modulators](../README.md#modulators)).
Commutations and loss distribution: [half_bridge README](half_bridge/README.md#npc-leg-neutral-point-clamped).

| Bridge                        | Modulator (`../modulators`)                              | Bus elements read from `gate_commands`                                        |
|-------------------------------|----------------------------------------------------------|-------------------------------------------------------------------------------|
| `half_bridge_two_level_*`     | `half_bridge_PWM_generator_with_TRGO`                    | `gate_cmd_Q1`, `gate_cmd_Q2`                                                  |
| `full_bridge_two_level_*`     | `single_phase_pwm_modulator`                             | `gate_cmd_Q1..Q4` (Q1/Q2 leg `uac(+)`, Q3/Q4 leg `uac(-)`)                    |
| `three_phase_bridge_two_level_*` | `three_phase_pwm_modulator`                           | `gate_cmd_Q1..Q6` (Q1/Q2 u, Q3/Q4 v, Q5/Q6 w)                                 |
| `half_bridge_three_level_{ttype,npc}_*` | `single_phase_three_levels_PWM_modulator`, sub-bus `gate_cmds_ph1` | `cmd_gate_Q1..Q4`                                    |
| `full_bridge_three_level_{ttype,npc}_*` | `single_phase_three_levels_PWM_modulator`      | `gate_cmds_ph1.cmd_gate_Q1..Q4` → Q1..Q4, `gate_cmds_ph2.cmd_gate_Q1..Q4` → Q5..Q8 |
| `three_phase_bridge_three_level_{ttype,npc}_*` | `three_phase_three_levels_PWM_modulator` | `gate_cmds_phu/phv/phw.cmd_gate_Q1..Q4` → Q1..Q4 / Q5..Q8 / Q9..Q12        |

The gate commands are the voltages produced by the modulators (`pos_cmd_gate` / `neg_cmd_gate`,
typically +15 / −10 V). The ideal switch closes when the command is above `Vth`, the MOSFET when
it is above `G_th` (default 0.5, so 0/1 logic works as well), the IGBT reads the command in volts
against `Vth_gate_m` with the hysteresis `Vth_gate_hyst_m`.

### Measurement bus `m`

Flat bus, one group of elements per device k:

| Family            | Elements per device k                                                                                                              |
|-------------------|------------------------------------------------------------------------------------------------------------------------------------|
| ideal switch      | `switch_current_Qk` [A], `switch_voltage_Qk` [V]                                                                                   |
| igbt_simple_2th   | `igbt_current_Qk` [A], `igbt_voltage_Qk` [V], `igbt_ploss_Qk` [W], `igbt_JH_temp_Qk` [K], `igbt_HA_temp_Qk` [K], `diode_current_Qk` [A], `diode_ploss_Qk` [W], `diode_JH_temp_Qk` [K], `diode_HA_temp_Qk` [K] |
| mos_simple_2th    | as above with `mosfet_` instead of `igbt_`                                                                                         |

The NPC bridges continue, after the devices, with one group of elements per clamp diode k:

| Family            | Elements per clamp diode k                                                                                                         |
|-------------------|------------------------------------------------------------------------------------------------------------------------------------|
| ideal switch      | `clamp_current_Dk` [A], `clamp_voltage_Dk` [V]                                                                                     |
| igbt_simple_2th, mos_simple_2th | `clamp_current_Dk` [A], `clamp_voltage_Dk` [V], `clamp_ploss_Dk` [W], `clamp_JH_temp_Dk` [K], `clamp_HA_temp_Dk` [K]  |

Conventions: the ideal switch current is the terminal current from collector to emitter
(negative when the diode conducts); for the 2th devices `*_current` is the transistor current
(outputs `it` of the components; the MOSFET channel current is negative in synchronous
rectification) and `diode_current` the diode current (output `id`): for `igbt_simple_2th` it is
the diode share of the collector-emitter current, **negative** when the diode conducts, for
`mos_simple_2th` the forward diode current, positive when it conducts; `*_voltage` is the
collector-emitter (drain-source) voltage; `*_ploss` is the dissipated power of the die (output
`Pt` / `Pd` of the component, already averaged by `time_constant_ploss_m`); `*_JH_temp` is the
junction-to-heatsink temperature difference and `*_HA_temp` the heatsink-to-ambient one, both in
kelvin (add them to `Tambient_m` for the junction temperature). `clamp_current_Dk` is the forward
current of the clamp diode (anode to cathode, positive when it conducts), `clamp_voltage_Dk` its
reverse voltage (cathode − anode, positive when it blocks); `clamp_ploss`, `clamp_JH_temp` and
`clamp_HA_temp` as for the device dies.

### Inside a block

```
gate_commands → Bus Selector → Mux → gates (Simulink-PS) → G ─┐
                                                              ▼
udc(+), [np], udc(-) ══════════ power_stage ══════════ u / uac(+), uac(-) / u, v, w
                     Simscape component bridges_ssc.<name>
                                                              │
m ← Bus Creator ← Demux ← MATLAB Function ← meas (PS-Simulink) ← M
```

- **`power_stage`**: one block, a library link to `bridges_ssc_lib/<name>`; every parameter of
  the component is set to the mask variable of the same meaning (table below), in the units of the
  mask. The component is an array of switch cells `Q(1..n)` (and, in the NPC bridges, an array
  of clamp diode cells `D(1..2·legs)`) connected by the topology; each switch cell
  (`foundation/pwr_electronics/+bridges_ssc/+cells`) holds what the subsystem `Qk` of the former
  Simulink bridges held:
  - **ideal switch**: Foundation *Controlled Switch* (R_closed = `Rds_on`, threshold `Vth`,
    1e-8 S open), antiparallel PWL *Diode* (`Vdon_diode`, `Rdon_diode`, Goff = 1e-8 S), *Capacitor*
    with series resistance as RC snubber (`Csnubber`, `Rsnubber`), current sensor on the
    collector;
  - **2th devices**: the component (`igbt_simple_2th` takes the gate command in volts), the RC
    snubber and, for each thermal port (`Ht` transistor die, `Hd` diode die),

    ```
    H ──┬── Cj = JunctionTermalMass_m ──┐
        └── Rth_JH ──┬── C_hs = mass_heatsink_m·specific_heat_m
                     └── Rth_HA ── Tambient_m
    ```

    with absolute temperature sensors on the junction and on the heatsink. Each die has its own
    heatsink mass and `Rth_HA`: for N dies on one heatsink of mass M and resistance R_HA use
    `mass_heatsink_m = M/N` and `rth_*_HA_m = N·R_HA`. The mass parameters are per die, the
    junction mass is given in J/K (`JunctionTermalMass_m`) and converted internally.

  The clamp diode cells of the NPC bridges are, for the ideal switch bridges,
  `+cells/ideal_clamp_diode_cell` (Foundation PWL *Diode* with `Vdon_diode`, `Rdon_diode`,
  Goff = 1e-8 S, the RC snubber of the switch cells and a current sensor) and, for the 2th bridges,
  `+cells/clamp_diode_th_cell`: the device `+cells/clamp_diode_th` (knee + slope conduction,
  recovery energy scaled from `Err_clamp_m` at the reference current and voltage of the switch
  mask, charged when the commutation reverse biases the diode and turned into power with
  `time_constant_ploss_m`), the RC snubber and the same thermal network as a device die, with
  `rth_clamp_JH_m`, `rth_clamp_HA_m`.

  The component output `M` holds, per device, current and voltage (ideal switch) or the nine
  quantities of the bus with absolute temperatures (2th), then, per clamp diode, current and
  voltage (ideal switch) or the five quantities of the bus with absolute temperatures (2th),
  dimensionless in SI units.
- **MATLAB Function** (`bridge_meas_ideal`, `bridge_meas_2th`, `bridge_meas_2th_npc`, code in
  [`private/`](private)): passes the ideal switch measurements through; for the 2th bridges turns
  the absolute temperatures into the differences junction − heatsink (`*_JH_temp`) and heatsink −
  ambient (`*_HA_temp`, with the mask parameter `Tambient_m`), for the NPC 2th bridges those of the
  clamp diodes too. Inherited sample time.
- **Demux + Bus Creator**: one named element per measurement, the bus `m` of the former bridges.

Each bridge counts 5 nonvirtual blocks, whatever the topology and the family (the former Simulink
bridges: 14 to 228, 1620 for the 18). A MATLAB Home licence allows at most 1000 nonvirtual blocks
per model, and at compile time it also counts the blocks that Simscape adds for each physical
network (about ten per network): the test bench with 18 bridges ran in one simulation, with the 27
bridges it is over the limit, so it runs in two simulations (two-level groups, three-level groups).

All states that the circuit does not fix start from high-priority targets: snubbers discharged,
sample-and-hold and switching-energy states of the devices at their defaults, thermal masses at
`Tambient_m`. Left free, as in the former Simulink cells, the initialization could pick
non-physical values (kA in the snubbers, 1e12 J in a switching-energy state): that was the
cause of the 43426 K junction rise of the former MOSFET half bridge in the test bench.

### Solver settings

As in the models of `modelization-and-control`: a *Solver Configuration* per network with *Use
local solver* on, Backward Euler, sample time equal to the modulator `tc` (1 µs for 10 kHz PWM),
fixed-cost iterations on; global solver ode23tb.

**Nonlinear iterations.** 3–5 are enough for the two-level bridges, where one diode turns on per
commutation. In a T-type leg a commutation flips two diodes within one step: for a positive output
current at the P→O transition the third-quadrant diode D3 (through Q2) and the outer diode D4 both
see a hugely negative voltage in the first evaluation and turn on, then D4 turns off again; the
same happens with D1 and D2 for a negative current at O→N. The if/else branches of the devices are
re-evaluated inside the fixed-cost nonlinear iterations, so with 5 iterations the step is accepted
with inconsistent modes and kA of spurious current flow through a diode for one step. The
ideal-switch and IGBT cells do not stop on it (the IGBT events use absolute values), but the step
is wrong for every family; `mos_simple_2th` turns the negative held diode current into a negative
recovery energy and the junction temperature of the die falls below 0 K ("Temperature must be
greater than absolute zero" from the junction *Thermal Mass*, about 1 ms into the simulation).
**Use 20 nonlinear iterations for the T-type bridges** (verified with the test bench on
2026-10-31: 10, 20 and 50 pass, 5 fails; 20 keeps a margin for the steps in which two legs
commutate together) or switch fixed-cost off. The *Mode iterations* setting (default 2) did not
need to change. The test bench uses the same 20 iterations for the NPC bridges (all three-level
cells read `tb.nonlin_iter_ttype`).

## Mask parameters

### Ideal switch bridges

| Parameter    | Component parameter | Meaning                                                  | Unit | Default |
|--------------|---------------------|----------------------------------------------------------|------|---------|
| `Rds_on`     | `Ron`               | on-state resistance of the switch                         | Ohm  | 1.85e-3 |
| `Vdon_diode` | `Vf`                | diode forward voltage                                     | V    | 0.35    |
| `Rdon_diode` | `Rd`                | diode on-state resistance                                 | Ohm  | 1.85e-3 |
| `Csnubber`   | `Csn`               | RC snubber capacitance                                    | F    | 6e-9    |
| `Rsnubber`   | `Rsn`               | RC snubber resistance                                     | Ohm  | 3e3     |
| `Vth`        | `Vth`               | gate threshold (switch closed when the command is above it) | –  | 7.5     |

"Component parameter" is the parameter of the Simscape component `bridges_ssc.<name>` (and of its
cells) that the mask variable sets.

### igbt_simple_2th bridges (defaults: Infineon FF450R17ME4 at 125 °C)

| Parameter               | Component parameter | Meaning                                              | Unit  | Default |
|-------------------------|---------------------|------------------------------------------------------|-------|---------|
| `vce_sat_m`             | `Vce_sat`           | collector-emitter on-state voltage (knee)            | V     | 0.96    |
| `rce_on_m`              | `Ron`               | on-state series resistance (slope)                   | mOhm  | 3.05    |
| `v_gamma_m`             | `Vf`                | diode forward voltage (knee)                         | V     | 0.90    |
| `rd_on_m`               | `Rd`                | diode series resistance (slope)                      | mOhm  | 2.15    |
| `Gce_off_m`             | `Goff`              | off-state conductance                                | 1/Ohm | 1e-6    |
| `Vth_gate_m`            | `Vth`               | gate-emitter threshold voltage                       | V     | 5.8     |
| `Vth_gate_hyst_m`       | `Vhyst`             | half hysteresis band of the switching events         | V     | 0.85    |
| `Eon_m`, `Eoff_m`, `Err_m` | `Eon_ref`, `Eoff_ref`, `Err_ref` | switching energies at `Ic_ref_m`, `Vdc_ref_m` | mJ | 135, 155, 110 |
| `Ic_ref_m`, `Vdc_ref_m` | `Ic_ref`, `Vdc_ref` | reference current and voltage of the energies        | A, V  | 450, 900 |
| `Vblock_Errf_m`         | `V_rr_th`           | blocking detection level for the Err event           | V     | 50      |
| `time_constant_edge_m`  | `tau_s`             | sample & hold time constant (≪ on-time)              | us    | 1       |
| `time_constant_ploss_m` | `tau_p`             | loss averaging time constant (2–5 × Tsw)             | us    | 200     |
| `Csnubber_m`, `Rsnubber_m` | `Csn`, `Rsn`     | RC snubber across each device (numerical)            | F, Ohm | 12e-12, 2200 |
| `rth_switch_JH_m`, `rth_switch_HA_m` | `Rth_jh_t`, `Rth_ha_t` | thermal resistances of the IGBT die  | K/W   | 0.093, 0.05 |
| `rth_diode_JH_m`, `rth_diode_HA_m` | `Rth_jh_d`, `Rth_ha_d` | thermal resistances of the diode die   | K/W   | 0.152, 0.05 |
| `JunctionTermalMass_m`  | `Cth_j`             | junction thermal mass of each die                    | J/K   | 0.81    |
| `Tambient_m`            | `Tamb`              | ambient temperature (also initial temperature)       | degC  | 40      |
| `mass_heatsink_m`, `specific_heat_m` | `m_hs`, `c_hs` | heatsink mass per die and specific heat      | kg, J/(K kg) | 1, 900 |

The parameter names are those of the IGBT cells already used in the `modelization-and-control`
models (`afe_inv_psm_param`), so the existing `param.*.igbt` structs map one to one.

### mos_simple_2th bridges (defaults: Wolfspeed CAB450M12XM3)

| Parameter               | Component parameter | Meaning                                                      | Unit  | Default |
|-------------------------|---------------------|--------------------------------------------------------------|-------|---------|
| `rds_on_m`              | `Rds_on`            | on-state resistance at `Tj_ref_m`                            | mOhm  | 2.6     |
| `alpha_R_m`             | `alpha_R`           | Rds_on temperature coefficient (0 = no electrothermal loop)  | 1/K   | 0       |
| `Tj_ref_m`              | `Tj_ref`            | reference junction temperature of Rds_on                     | degC  | 125     |
| `Roff_m`                | `Roff`              | off-state resistance                                         | Ohm   | 1e7     |
| `v_gamma_m`, `rd_on_m`  | `Vf`, `Rd`          | diode knee voltage and differential resistance               | V, mOhm | 4.5, 0.185 |
| `two_die_m`             | `two_die`           | 1 = separate diode die (losses to Hd), 0 = body diode (to Ht) | –    | 0       |
| `G_th_m`                | `G_th`              | gate threshold                                               | –     | 0.5     |
| `Eon_m`, `Eoff_m`, `Err_m` | `Eon_ref`, `Eoff_ref`, `Err_ref` | switching energies at `Ic_ref_m`, `Vdc_ref_m`     | mJ    | 24, 8, 1.1 |
| `Ic_ref_m`, `Vdc_ref_m` | `Iref`, `Vref`      | reference current and voltage of the energies                | A, V  | 450, 600 |
| `ki_m`, `kv_m`          | `ki`, `kv`          | current and voltage exponents of the energy scaling          | –     | 1, 1    |
| `Vth_off_m`, `Vth_on_m` | `Vth_off`, `Vth_on` | turn-off/recovery and turn-on detection thresholds           | V     | 50, 25  |
| `V_sm_m`                | `V_sm`              | smoothing width of the blocking detector                     | V     | 10      |
| `time_constant_edge_m`  | `tau_s`             | sample-and-hold time constant (≪ dead time)                  | us    | 0.1     |
| `tau_v_m`               | `tau_v`             | blocking voltage estimator time constant                     | us    | 10      |
| `time_constant_ploss_m` | `tau_p`             | energy-to-power lag (2–5 × Tsw)                              | us    | 200     |
| `i_eps_m`               | `i_eps`             | current smoothing                                            | A     | 1e-3    |
| `Csnubber_m`, `Rsnubber_m` and the eight thermal parameters | as for the IGBT bridges | as for the IGBT bridges (`rth_*_JH_m` 0.116 K/W, `JunctionTermalMass_m` 0.2 J/K) | | |

With `two_die_m = 0` the diode outputs of `m` stay at zero and the diode thermal parameters are
unused (the port `Hd` is still connected, as the component requires).

### Clamp diodes of the NPC 2th bridges

The NPC ideal switch bridges have no parameters of their own (the clamp diodes take
`Vdon_diode`, `Rdon_diode`, `Csnubber`, `Rsnubber`). The NPC 2th bridges add the group *Clamp
diodes*:

| Parameter         | Component parameter | Meaning                                                   | Unit | Default IGBT | Default MOSFET |
|-------------------|---------------------|-----------------------------------------------------------|------|--------------|----------------|
| `v_gamma_clamp_m` | `Vf_cl`             | clamp diode forward voltage (knee)                        | V    | 0.90         | 4.5            |
| `rd_on_clamp_m`   | `Rd_cl`             | clamp diode series resistance (slope)                     | mOhm | 2.15         | 0.185          |
| `Err_clamp_m`     | `Err_cl`            | recovery energy at `Ic_ref_m`, `Vdc_ref_m`                | mJ   | 110          | 1.1            |
| `rth_clamp_JH_m`  | `Rth_jh_cl`         | thermal resistance junction-heatsink of the clamp die     | K/W  | 0.152        | 0.116          |
| `rth_clamp_HA_m`  | `Rth_ha_cl`         | thermal resistance heatsink-ambient of the clamp die      | K/W  | 0.05         | 0.05           |

The defaults are the free-wheeling (IGBT) or body (MOSFET) diode of the switches: replace them
with the data of the clamp diodes of the module. The other clamp diode data come from the switch
mask: reference current and voltage of the energies (`Ic_ref_m`, `Vdc_ref_m`), exponents (`ki_m`,
`kv_m` for the MOSFET, 1 for the IGBT), blocking detection level (`Vblock_Errf_m` / `Vth_off_m`),
`time_constant_edge_m`, `time_constant_ploss_m`, off-state conductance (`Gce_off_m` /
1/`Roff_m`), snubber, `JunctionTermalMass_m`, heatsink and `Tambient_m`. The recovery energy is
charged when the diode goes from conduction to blocking, with the current held while it was
conducting (time constant `time_constant_edge_m`) and the blocking voltage it reaches.

## Test bench

[`test/test_semiconductors_bridges.slx`](test) instantiates the 27 bridges, each with its dc
supply, R-L load, sensors and local solver, in five groups, one per modulator (`modulator_hb`,
`modulator_1ph`, `modulator_3ph`, `modulator_1ph3L`, `modulator_3ph3L`; the three-level groups
drive the T-type and the NPC bridges); a group holds the modulation sources, the modulator and the
test cells it drives, so a whole group can be commented out to shorten a run.
`test_semiconductors_bridges_run.m` simulates it in two runs (the two-level groups, then the
three-level groups: all 27 bridges together are over the block limit of a Home licence) and checks
the fundamental of the load current and voltage of every bridge against the modulation, plus
losses and temperature rises of the 2th bridges. See [`test/README.md`](test/README.md).

## Building the libraries

The 27 libraries, the 27 bridge components and `bridges_ssc_lib.slx` are built in MATLAB by
[`update_semiconductors_bridges.m`](update_semiconductors_bridges.m), from this folder:

```matlab
update_semiconductors_bridges          % bridge .ssc files, ssc_build bridges_ssc, the 27 libraries
update_semiconductors_bridges('ssc')   % only the bridge .ssc files and bridges_ssc_lib.slx
update_semiconductors_bridges('slx')   % only the 27 libraries (bridges_ssc_lib.slx already built)
```

The function holds the mask tables (names, prompts, defaults, groups, the component parameter fed
by each mask variable) and the topology rules; it writes the bridge components from the cells in
`foundation/pwr_electronics/+bridges_ssc/+cells` (the parameter sections of the switch cells are
copied; the clamp diode cells are set from them and from the group *Clamp diodes*),
compiles the package and builds each library from scratch with the Simulink API (`add_block`, the
`MATLABFunctionConfiguration` of the MATLAB Function, `Simulink.Mask`). To change a default, a
prompt or a measurement, edit the function or the cell and run it again; do not edit the bridge
`.ssc` files or the libraries by hand. Commit the `.ssc` files, `bridges_ssc_lib.slx` and the
libraries together. The test model is written by the Python scripts in [`tools/`](tools)
(`python3 tools/generate_test_model.py`), see the [tools README](tools/README.md).

## Legacy models in the folder root

Before October 2026 the folder held 23 models that mixed four device technologies (Foundation
ideal switch, Simscape Electrical IGBT/MOSFET/Diode with thermal ports, `igbt_simple`) and five
topologies. They are **kept unchanged in the folder root** because about 20 models of
`modelization-and-control` link them (table in the next section); they will be removed once
those models have been moved to the new bridges. Do not use them for new work. Correspondence:

| Legacy file                                                         | Devices                                                                | New bridge                                                      |
|---------------------------------------------------------------------|------------------------------------------------------------------------|-----------------------------------------------------------------|
| `full_bridge_ideal_switch.slx`                                      | Foundation switch + diode + snubber                                    | `full_bridge/full_bridge_two_level_ideal_switch`                |
| `three_phase_inverter_ideal_switch_based_model.slx`                 | Foundation switch + diode + snubber                                    | `three_phase_bridge/three_phase_bridge_two_level_ideal_switch`  |
| `full_bridge_three_level_ttype_ideal_switch_based_model.slx`        | Foundation switch + diode (dc ports on the right)                      | `full_bridge/full_bridge_three_level_ttype_ideal_switch`        |
| `three_phase_three_level_ttype_inverter_ideal_switch_based_model.slx` | Foundation switch + diode (dc ports on the right)                    | `three_phase_bridge/three_phase_bridge_three_level_ttype_ideal_switch` |
| `full_bridge_igbt_based_with_thermal_model.slx`                     | Simscape Electrical `IGBT (Ideal, Switching)`                          | `full_bridge/full_bridge_two_level_igbt_simple_2th`             |
| `full_bridge_igbt_based_with_advanced_thermal_model.slx`            | Simscape Electrical IGBT + Diode with reverse recovery                 | `full_bridge/full_bridge_two_level_igbt_simple_2th`             |
| `full_bridge_mosfet_based_with_thermal_model.slx`, `_zvs`           | Simscape Electrical `MOSFET (Ideal, Switching)`                        | `full_bridge/full_bridge_two_level_mos_simple_2th`              |
| `three_phase_inverter_igbt_based_with_thermal_model.slx`            | Simscape Electrical IGBT                                               | `three_phase_bridge/three_phase_bridge_two_level_igbt_simple_2th` |
| `three_phase_inverter_igbt_advanced_thermal_model.slx`              | Simscape Electrical IGBT + Diode                                       | `three_phase_bridge/three_phase_bridge_two_level_igbt_simple_2th` |
| `three_phase_inverter_mosfet_based_with_thermal_model.slx`, `_zvs`  | Simscape Electrical MOSFET                                             | `three_phase_bridge/three_phase_bridge_two_level_mos_simple_2th` |
| `three_phase_inverter_with_igbt_simple.slx`                         | `igbt_simple` (single thermal port)                                    | `three_phase_bridge/three_phase_bridge_two_level_igbt_simple_2th` |
| `full_bridge_three_level_ttype_igbt_based_model.slx`                | Simscape Electrical IGBT                                               | `full_bridge/full_bridge_three_level_ttype_igbt_simple_2th`     |
| `full_bridge_three_level_ttype_mosfet_based_model.slx`              | Simscape Electrical MOSFET                                             | `full_bridge/full_bridge_three_level_ttype_mos_simple_2th`      |
| `three_phase_inverter_three_level_ttype_igbt_based_model.slx`       | Simscape Electrical IGBT + Diode                                       | `three_phase_bridge/three_phase_bridge_three_level_ttype_igbt_simple_2th` |
| `full_bridge_three_level_npc_{ideal_switch,igbt,mosfet}_based_model.slx` | Foundation switch + diode, Simscape Electrical IGBT / MOSFET, Foundation PWL clamp diodes without losses (not linked by any model) | `full_bridge/full_bridge_three_level_npc_{ideal_switch,igbt_simple_2th,mos_simple_2th}` |
| `vienna_rectifier_ideal_switch_based_model.slx`                     | Vienna rectifier, outside the matrix                                   | none                                                            |
| `full_bridge_diode_rectifier.slx`, `three_phase_diode_rectifier.slx`, `three_phase_diode_rectifier_with_thermal_model.slx` | passive rectifiers, outside the matrix | none (gate a bridge off, or the diodes of `foundation/semiconductors`) |

New with the matrix: the nine half bridges, the T-type MOSFET three-phase bridge, the NPC
three-phase bridges and all the `*_2th` versions (the NPC 2th bridges also compute the losses and
temperatures of the clamp diodes).

### Moving the models of `modelization-and-control`

Nothing breaks now: the legacy libraries are still on the path. The models that link them, from
a scan of the repository on 2026-10-31, are:

| Legacy library                                               | Linking models                                                                                                                                                                                                                 |
|--------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `full_bridge_ideal_switch`                                   | battery_single_phase_inverter/ps_full_bridge, dcdc_zvs_full_bridge, ps_25V_12kA_r, ps_isop_rail, ps_isop_rail_bid, single_phase_inverter (+ `_param`), single_phase_dab, single_phase_cllc (+ `_param`)                       |
| `three_phase_inverter_ideal_switch_based_model`              | afe_inv_loopback, afe_inv_psm (+ `_param`), afe_inv_psm_n, afe_inv_psm (for_home), inv_im (+ `_param`), inv_psm, afe_inv_psm_with_hf_models, mpc_psm, ps_25V_12kA_r, three_phase_dab, grid_afe_n                              |
| `three_phase_inverter_igbt_advanced_thermal_model`, `three_phase_inverter_mosfet_based_with_thermal_model`, `three_phase_inverter_igbt_based_with_thermal_model` | the same afe_inv_psm / inv_im / inv_psm / mpc_psm / ps_25V_12kA_r / three_phase_dab / grid_afe_n family (thermal variants)                           |
| `full_bridge_mosfet_based_with_thermal_model` (+ `_zvs`), `full_bridge_igbt_based_with_thermal_model`, `full_bridge_igbt_based_with_advanced_thermal_model` | dcdc_zvs_full_bridge, ps_25V_12kA_r, single_phase_inverter (+ `_param`), single_phase_dab, single_phase_cllc (+ `_param`)                   |
| `full_bridge_three_level_ttype_{ideal_switch,mosfet}_based_model` | single_phase_afe_ttype, single_phase_ttype_inverter (+ `_param`)                                                                                                                                                          |
| `three_phase_three_level_ttype_inverter_ideal_switch_based_model`, `three_phase_inverter_three_level_ttype_igbt_based_model` | afe_dq_ttype, afe_inv_ttype_psm, mpc_ttype_psm                                                                                                                 |
| `full_bridge_diode_rectifier`, `three_phase_diode_rectifier` (+ `_with_thermal_model`) | dcdc_zvs_full_bridge, ps_isop_rail, ps_isop_rail_bid, single_phase_inverter (+ `_param`), single_phase_ttype_inverter (+ `_param`)                                               |
| `vienna_rectifier_ideal_switch_based_model`                  | vienna_rectifier                                                                                                                                                                                                               |

What changes when a model is moved to the new bridges: the library and block names (table
above); for the T-type bridges the dc ports
are now on the left (`udc(+)`, `np`, `udc(-)`) and the ac ports on the right; the `m` bus
element names (`switch_*` instead of `ideal_switch_*`, flat `igbt_*_Qk` / `mosfet_*_Qk` /
`diode_*_Qk` instead of `module_k.*`); the thermal mask parameters follow the `igbt_simple_2th`
cell set (`vce_sat_m`, `Eon_m` in mJ, ...) instead of the Simscape Electrical set (`Vce_sat_m`,
`Eon_m` in J, `Irr_m`, `Lstray_module_m`, `Cies_m`, `tc_m`, `DThs_init_m`). Models that only
need an ideal bridge can alternatively use the single-component bridges of
`foundation/pwr_electronics/+ideal_bridges`.

## Revision history

| Rev. | Date       | Notes                                                                                   |
|------|------------|-----------------------------------------------------------------------------------------|
| 01   | 2026-10-31 | 18 generated libraries in three subfolders, test bench, this README                      |
| 02   | 2026-10-31 | Names `*_two_level_*` / `*_three_level_ttype_*`; the 23 legacy models stay in the folder root; test grouped per modulator; T-type cells with 20 nonlinear iterations (`tb.nonlin_iter_ttype`), solver notes |
| 03   | 2026-12-05 | Each block = one Simscape language component (`foundation/pwr_electronics/+bridges_ssc`) + one MATLAB Function, built by `update_semiconductors_bridges.m`; same masks, ports and bus `m`. High-priority initial targets for snubbers, device and thermal states (the former MOSFET half bridge started from non-physical values). The test bench with all 18 bridges fits in one run of a MATLAB Home licence. Python bridge generator removed (the test-model generator stays) |
| 04   | 2026-12-05 | NPC bridges `*_three_level_npc_*` (9 libraries): clamp diode cells in `+bridges_ssc/+cells`, mask group *Clamp diodes* for the 2th families, `bridge_meas_2th_npc`; same gate bus and modulators as the T-type bridges. Libraries laid out as in the hand-edited `full_bridge_two_level_ideal_switch` (7ecb2dc). Test bench with 27 bridges in two runs (Home licence block limit) |
