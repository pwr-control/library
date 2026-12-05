# full_bridge — two legs, single-phase output

Nine libraries, one masked block each (same name as the file). Interface and mask parameters are
described in the folder [README](../README.md); this page gives what is specific to the full
bridge.
Each block holds the Simscape language component of the same name of
[`foundation/pwr_electronics/+bridges_ssc`](../../../foundation/pwr_electronics/+bridges_ssc)
(the cells of the column "Devices", connected as below) and a MATLAB Function for
the bus `m`; the libraries are built by
[`../update_semiconductors_bridges.m`](../update_semiconductors_bridges.m).

| Library                           | Devices                                   | dc ports (left)            | ac ports (right)      |
|-----------------------------------|-------------------------------------------|----------------------------|-----------------------|
| `full_bridge_two_level_ideal_switch`        | 4 × Foundation switch + diode + snubber    | `udc(+)`, `udc(-)`         | `uac(+)`, `uac(-)`    |
| `full_bridge_two_level_mos_simple_2th`      | 4 × `mos_simple_2th` + thermal network     | `udc(+)`, `udc(-)`         | `uac(+)`, `uac(-)`    |
| `full_bridge_two_level_igbt_simple_2th`     | 4 × `igbt_simple_2th` + thermal network    | `udc(+)`, `udc(-)`         | `uac(+)`, `uac(-)`    |
| `full_bridge_three_level_ttype_ideal_switch`  | 8 × Foundation switch + diode + snubber    | `udc(+)`, `np`, `udc(-)`   | `uac(+)`, `uac(-)`    |
| `full_bridge_three_level_ttype_mos_simple_2th`| 8 × `mos_simple_2th` + thermal network     | `udc(+)`, `np`, `udc(-)`   | `uac(+)`, `uac(-)`    |
| `full_bridge_three_level_ttype_igbt_simple_2th`| 8 × `igbt_simple_2th` + thermal network   | `udc(+)`, `np`, `udc(-)`   | `uac(+)`, `uac(-)`    |
| `full_bridge_three_level_npc_ideal_switch`    | 8 × Foundation switch + diode + snubber, 4 × clamp diode + snubber | `udc(+)`, `np`, `udc(-)` | `uac(+)`, `uac(-)` |
| `full_bridge_three_level_npc_mos_simple_2th`  | 8 × `mos_simple_2th` + thermal network, 4 × clamp diode + thermal network | `udc(+)`, `np`, `udc(-)` | `uac(+)`, `uac(-)` |
| `full_bridge_three_level_npc_igbt_simple_2th` | 8 × `igbt_simple_2th` + thermal network, 4 × clamp diode + thermal network | `udc(+)`, `np`, `udc(-)` | `uac(+)`, `uac(-)` |

## Two-level

```
udc(+) ──┬──┤ Q1 ├──┬── uac(+)      ┌──┤ Q3 ├──┬── uac(-)
         │          │               │          │
udc(-) ──┴──┤ Q2 ├──┘               └──┤ Q4 ├──┘
```

Leg `uac(+)`: Q1 upper, Q2 lower; leg `uac(-)`: Q3 upper, Q4 lower. Gate bus `gate_cmd_Q1..Q4`
from `single_phase_pwm_modulator` (`m ∈ [−1, 1]`, leg 1 duty `(1 + m)/2`, leg 2 duty `(1 − m)/2`),
differential output fundamental `m·Vdc`.

## T-type

Two T-type legs (Q1..Q4 on `uac(+)`, Q5..Q8 on `uac(-)`), each wired as in
[`../half_bridge/README.md`](../half_bridge/README.md): Q1/Q5 from `udc(+)`, Q4/Q8 to `udc(-)`,
Q2/Q6 collector on `np` and Q3/Q7 collector on the leg output, common emitter. Gate bus from
`single_phase_three_levels_PWM_modulator`: `gate_cmds_ph1.cmd_gate_Q1..Q4` → Q1..Q4,
`gate_cmds_ph2.cmd_gate_Q1..Q4` → Q5..Q8 (`m12 ∈ [−1, 1]`, leg 2 receives `−m12`; differential
output fundamental `m·Vdc`; with `m12 = [m; m_cm]` both legs get the common-mode offset `m_cm`, which
moves charge between the two halves of the DC link, see [`../../README.md`](../../README.md)).

## NPC

Two NPC legs (Q1..Q4 and clamp diodes D1, D2 on `uac(+)`; Q5..Q8 and D3, D4 on `uac(-)`), each
wired as in [`../half_bridge/README.md`](../half_bridge/README.md): Q1/Q5 from `udc(+)` to the
upper inner node, Q2/Q6 from it to the leg output, Q3/Q7 from the leg output to the lower inner
node, Q4/Q8 from it to `udc(-)`; D1/D3 from `np` to the upper inner node, D2/D4 from the lower
inner node to `np`. Same gate bus and output as the T-type full bridge.

## Measurement bus

`m` carries, per device k = 1..4 (two-level) or 1..8 (T-type and NPC), the elements listed in the
folder README, then for the NPC bridges the elements of the clamp diodes D1..D4.
