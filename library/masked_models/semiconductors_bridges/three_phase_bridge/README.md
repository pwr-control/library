# three_phase_bridge — three legs

Nine libraries, one masked block each (same name as the file). Interface and mask parameters are
described in the folder [README](../README.md); this page gives what is specific to the
three-phase bridge.
Each block holds the Simscape language component of the same name of
[`foundation/pwr_electronics/+bridges_ssc`](../../../foundation/pwr_electronics/+bridges_ssc)
(the cells of the column "Devices", connected as below) and a MATLAB Function for
the bus `m`; the libraries are built by
[`../update_semiconductors_bridges.m`](../update_semiconductors_bridges.m).

| Library                                  | Devices                                   | dc ports (left)            | ac ports (right) |
|------------------------------------------|-------------------------------------------|----------------------------|------------------|
| `three_phase_bridge_two_level_ideal_switch`        | 6 × Foundation switch + diode + snubber    | `udc(+)`, `udc(-)`         | `u`, `v`, `w`    |
| `three_phase_bridge_two_level_mos_simple_2th`      | 6 × `mos_simple_2th` + thermal network     | `udc(+)`, `udc(-)`         | `u`, `v`, `w`    |
| `three_phase_bridge_two_level_igbt_simple_2th`     | 6 × `igbt_simple_2th` + thermal network    | `udc(+)`, `udc(-)`         | `u`, `v`, `w`    |
| `three_phase_bridge_three_level_ttype_ideal_switch`  | 12 × Foundation switch + diode + snubber   | `udc(+)`, `np`, `udc(-)`   | `u`, `v`, `w`    |
| `three_phase_bridge_three_level_ttype_mos_simple_2th`| 12 × `mos_simple_2th` + thermal network    | `udc(+)`, `np`, `udc(-)`   | `u`, `v`, `w`    |
| `three_phase_bridge_three_level_ttype_igbt_simple_2th`| 12 × `igbt_simple_2th` + thermal network  | `udc(+)`, `np`, `udc(-)`   | `u`, `v`, `w`    |
| `three_phase_bridge_three_level_npc_ideal_switch`    | 12 × Foundation switch + diode + snubber, 6 × clamp diode + snubber | `udc(+)`, `np`, `udc(-)` | `u`, `v`, `w` |
| `three_phase_bridge_three_level_npc_mos_simple_2th`  | 12 × `mos_simple_2th` + thermal network, 6 × clamp diode + thermal network | `udc(+)`, `np`, `udc(-)` | `u`, `v`, `w` |
| `three_phase_bridge_three_level_npc_igbt_simple_2th` | 12 × `igbt_simple_2th` + thermal network, 6 × clamp diode + thermal network | `udc(+)`, `np`, `udc(-)` | `u`, `v`, `w` |

## Two-level

Legs u (Q1 upper, Q2 lower), v (Q3, Q4), w (Q5, Q6). Gate bus `gate_cmd_Q1..Q6` from
`three_phase_pwm_modulator`, whose input bus `m_uvw` has the duty cycles `mu`, `mv`, `mw`
(0..1) of the upper devices. Phase-to-midpoint fundamental `(2·d − 1)·Vdc/2`.

## T-type

Legs u (Q1..Q4), v (Q5..Q8), w (Q9..Q12), each wired as in
[`../half_bridge/README.md`](../half_bridge/README.md) (Q1 from `udc(+)`, Q4 to `udc(-)`, Q2
collector on `np`, Q3 collector on the leg output, common emitter). Gate bus from
`three_phase_three_levels_PWM_modulator`: `gate_cmds_phu.cmd_gate_Q1..Q4` → Q1..Q4,
`gate_cmds_phv.*` → Q5..Q8, `gate_cmds_phw.*` → Q9..Q12. Its input bus has the duty cycles
`mu(k)`, `mv(k)`, `mw(k)` (0..1), converted internally to `2·d − 1 ∈ [−1, 1]`; phase-to-`np`
fundamental `m·Vdc/2`.

## NPC

Legs u (Q1..Q4, clamp diodes D1, D2), v (Q5..Q8, D3, D4), w (Q9..Q12, D5, D6), each wired as in
[`../half_bridge/README.md`](../half_bridge/README.md) (Q1 from `udc(+)` to the upper inner node,
Q2 from it to the leg output, Q3 from the leg output to the lower inner node, Q4 from it to
`udc(-)`; the odd clamp diode from `np` to the upper inner node, the even one from the lower inner
node to `np`). Same gate bus and output as the T-type three-phase bridge.

## Measurement bus

`m` carries, per device k = 1..6 (two-level) or 1..12 (T-type and NPC), the elements listed in the
folder README, then for the NPC bridges the elements of the clamp diodes D1..D6.
