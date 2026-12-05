# half_bridge — one leg, two-level, T-type and NPC

Nine libraries, one masked block each (same name as the file). Interface and mask parameters are
described in the folder [README](../README.md); this page gives what is specific to the half
bridge.
Each block holds the Simscape language component of the same name of
[`foundation/pwr_electronics/+bridges_ssc`](../../../foundation/pwr_electronics/+bridges_ssc)
(the cells of the column "Devices", connected as below) and a MATLAB Function for
the bus `m`; the libraries are built by
[`../update_semiconductors_bridges.m`](../update_semiconductors_bridges.m).

| Library                           | Devices                                   | dc ports (left)            | ac port (right) |
|-----------------------------------|-------------------------------------------|----------------------------|-----------------|
| `half_bridge_two_level_ideal_switch`        | 2 × Foundation switch + diode + snubber    | `udc(+)`, `udc(-)`         | `u`             |
| `half_bridge_two_level_mos_simple_2th`      | 2 × `mos_simple_2th` + thermal network     | `udc(+)`, `udc(-)`         | `u`             |
| `half_bridge_two_level_igbt_simple_2th`     | 2 × `igbt_simple_2th` + thermal network    | `udc(+)`, `udc(-)`         | `u`             |
| `half_bridge_three_level_ttype_ideal_switch`  | 4 × Foundation switch + diode + snubber    | `udc(+)`, `np`, `udc(-)`   | `u`             |
| `half_bridge_three_level_ttype_mos_simple_2th`| 4 × `mos_simple_2th` + thermal network     | `udc(+)`, `np`, `udc(-)`   | `u`             |
| `half_bridge_three_level_ttype_igbt_simple_2th`| 4 × `igbt_simple_2th` + thermal network   | `udc(+)`, `np`, `udc(-)`   | `u`             |
| `half_bridge_three_level_npc_ideal_switch`    | 4 × Foundation switch + diode + snubber, 2 × clamp diode + snubber | `udc(+)`, `np`, `udc(-)` | `u` |
| `half_bridge_three_level_npc_mos_simple_2th`  | 4 × `mos_simple_2th` + thermal network, 2 × clamp diode + thermal network | `udc(+)`, `np`, `udc(-)` | `u` |
| `half_bridge_three_level_npc_igbt_simple_2th` | 4 × `igbt_simple_2th` + thermal network, 2 × clamp diode + thermal network | `udc(+)`, `np`, `udc(-)` | `u` |

## Two-level leg

```
udc(+) ──┤ Q1 ├──┬── u
                 │
udc(-) ──┤ Q2 ├──┘        Q1 collector on udc(+), Q2 collector on u
```

Gate bus: `gate_cmd_Q1`, `gate_cmd_Q2` — the output of `half_bridge_PWM_generator_with_TRGO`
(`../modulators`), whose input `m` is the duty cycle of Q1 (0..1). Output voltage referred to the
dc midpoint: fundamental `(2·d − 1)·Vdc/2`.

## T-type leg

```
udc(+) ──┤ Q1 ├──────┬── u
                     │
np ──┤ Q2 ├──┤ Q3 ├──┤        Q2 collector on np, Q3 collector on u, emitters in common
                     │
udc(-) ──┤ Q4 ├──────┘        Q4 collector on u
```

States: P = Q1 + Q2, O = Q2 + Q3, N = Q3 + Q4. Gate bus: `cmd_gate_Q1..Q4`, i.e. the sub-bus
`gate_cmds_ph1` of `single_phase_three_levels_PWM_modulator` (select it with a Bus Selector, as
done in the test bench); `m12 ∈ [−1, 1]`, output fundamental `m·Vdc/2` referred to `np`.

## NPC leg (neutral point clamped)

```
udc(+) ──┤ Q1 ├──┬── x1 ──┤ Q2 ├──┬── u
                 │                │
np ────▶|── D1 ──┘                │      D1: anode on np, cathode on x1
np ────|◀── D2 ──┐                │      D2: anode on x2, cathode on np
                 │                │
udc(-) ──┤ Q4 ├──┴── x2 ──┤ Q3 ├──┘
```

Q1 collector on `udc(+)`, Q2 collector on the upper inner node x1, Q3 collector on `u`, Q4
collector on the lower inner node x2; D1 and D2 are the clamp diodes. States as in the T-type leg:
P = Q1 + Q2 (`u` = `udc(+)`), O = Q2 + Q3 (`u` = `np`, through D1 and Q2 for a positive output
current, through Q3 and D2 for a negative one), N = Q3 + Q4 (`u` = `udc(-)`); every device and
clamp diode blocks Vdc/2. Same gate bus as the T-type leg (`cmd_gate_Q1..Q4`, sub-bus
`gate_cmds_ph1` of `single_phase_three_levels_PWM_modulator`) and same output fundamental. The
three-level modulators switch one complementary pair at a time with dead time (Q1/Q3 with Q2 on in
the positive half wave, Q2/Q4 with Q3 on in the negative one) and never go directly between P and
N, which is what the NPC leg needs: the outer device of a half always turns off before the inner
one (true since the correction of the three-level modulators of 2026-12-05).

Where the losses go differs from the T-type leg. For a positive output current in the positive
half wave the commutation is between Q1 and the clamp diode D1 (with Q2 conducting all the time),
in the T-type leg between Q1 and the diode of Q3 (through Q2); for a negative current in the
positive half wave between Q3 (with D2) and the diodes of Q1 and Q2. Every commutated device blocks
Vdc/2, the T-type outer devices Vdc; the NPC current goes through two devices in the P and N
states, the T-type one through one.

## Measurement bus

`m` carries, per device k = 1..2 (two-level) or 1..4 (T-type and NPC), the elements listed in the
folder README (`switch_current_Qk`, `switch_voltage_Qk` for the ideal switch; `igbt_*_Qk` /
`mosfet_*_Qk` and `diode_*_Qk` for the 2th devices), then for the NPC bridges, per clamp diode
k = 1..2, `clamp_current_Dk`, `clamp_voltage_Dk` (ideal switch) and in the 2th bridges also
`clamp_ploss_Dk`, `clamp_JH_temp_Dk`, `clamp_HA_temp_Dk`.
