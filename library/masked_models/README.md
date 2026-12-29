# Masked models — Simulink library blocks

Masked Simulink blocks, one per `.slx` file, ready to be dropped into a model. Three kinds of
implementation appear, and the description of each block says which one it is:

- **Simscape** — the block wraps Simscape Electrical elements or a custom component from
  [`../foundation`](../foundation);
- **Simulink** — plain blocks and MATLAB Function blocks;
- **C-Caller** — the block calls the C code in
  [`../user_defined_functions`](../user_defined_functions), so the simulated algorithm is the one
  that runs on the target.

Where an algorithm exists in both forms (filters, observers, PLLs), the two files sit side by side
and the `_cc` / `_ccaller` suffix marks the C version.

---

## `semiconductors_bridges`

Converter power stages. Since October 2026 one family of libraries, 27 since December 2026 (see
[`semiconductors_bridges/README.md`](semiconductors_bridges/README.md)): three topologies ×
two-level / three-level T-type / three-level NPC × three device families, in three subfolders.
Since December 2026
each block holds one Simscape language component with the whole power stage
(`foundation/pwr_electronics/+bridges_ssc`) and one MATLAB Function for the measurements; the
libraries are built by `semiconductors_bridges/update_semiconductors_bridges.m`.

| Subfolder             | Blocks (block name = file name)                                                                                                                                                              |
|-----------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `half_bridge/`        | `half_bridge_{two_level,three_level_ttype,three_level_npc}_{ideal_switch,mos_simple_2th,igbt_simple_2th}`                                                                                    |
| `full_bridge/`        | `full_bridge_{two_level,three_level_ttype,three_level_npc}_{ideal_switch,mos_simple_2th,igbt_simple_2th}`                                                                                    |
| `three_phase_bridge/` | `three_phase_bridge_{two_level,three_level_ttype,three_level_npc}_{ideal_switch,mos_simple_2th,igbt_simple_2th}`                                                                             |
| `test/`               | `test_semiconductors_bridges.slx` with the 27 bridges, parameter and check scripts (two runs with a Home licence)                                                                           |
| `tools/`              | Python generator of the test model                                                                                                                                                           |

Every block has the `gate_commands` bus inport (from the modulators below), the dc terminals on
the left (`udc(+)`, `np` for the three-level bridges, `udc(-)`), the ac terminals on the right and the
flat measurement bus `m`. Devices are either the Simscape Foundation ideal switch with PWL diode
and RC snubber, or the loss models `mos_simple_2th` / `igbt_simple_2th` of
[`../foundation/semiconductors`](../foundation/semiconductors) with a junction-heatsink-ambient
thermal network per die; the NPC bridges add two clamp diodes per leg (with losses and thermal
network in the 2th versions). All Simscape. The 23 earlier models (Simscape Electrical
IGBT/MOSFET/Diode blocks, the three earlier NPC full bridges, Vienna rectifier, passive rectifiers)
stay in the folder root until the models of `modelization-and-control` that link them have been
moved to the new bridges (correspondence table in the folder README). The T-type bridges need about
20 fixed-cost nonlinear iterations in the Solver Configuration (two diodes flip in one
commutation); the test bench uses 20 for the NPC bridges too. The NPC and T-type bridges read the
same gate bus and are driven by the same three-level modulators.

## `modulators`

PWM and gate-pattern generators, all plain Simulink with MATLAB Function blocks. Each provides a
global `TRGO` trigger output that synchronizes control sampling with the carrier; the mask exposes
the PWM frequency, the modulation clamp, the dead time, the gate levels, the solver step and the
double-update flag.

- Carrier-based two-level: `three_phase_pwm_modulator.slx`, `single_phase_pwm_modulator.slx`,
  `half_bridge_PWM_generator_with_TRGO.slx`.
- Carrier-based three-level: `three_phase_three_levels_PWM_modulator.slx`,
  `single_phase_three_levels_PWM_modulator.slx`. Per leg, `modulator_p` drives the pair Q1/Q3
  (positive half wave) and `modulator_n` the pair Q4/Q2 (negative half wave), each pair with dead
  time on both edges. A device is kept on while the other device of its pair cannot turn on in the
  carrier period: Q3 while m ≤ `dead_time·f` and Q2 while m ≥ −`dead_time·f` (the inner devices
  stay on over the other half wave and near the zero crossing), Q1 while m > 1 − `dead_time·f` and
  Q4 while m < −(1 − `dead_time·f`). Before the fix of 2026-12-05 the dead time switched the inner
  device of the active half wave (Q2 for m > 0, Q3 for m < 0) off for one sample at every carrier
  peak or valley, so that with the current in phase the leg went from O to N and back (O to P for
  m < 0) once per period, and for |m| > 1 − `dead_time·f` both devices of the conducting path
  turned off together.
  Input `m12` of `single_phase_three_levels_PWM_modulator`: a scalar `m` gives leg 1 = `m` and
  leg 2 = `−m` (as before); a two-element vector `[m; m_cm]` adds the common-mode offset `m_cm` to
  both legs (leg 1 = `m + m_cm`, leg 2 = `−m + m_cm`, MATLAB Function `leg_references` and one
  transfer function per leg). The bridge voltage stays `m·Vdc`, the time of each leg in the O state
  changes, and the current into the neutral point becomes `−2·m_cm·sign(m)·i_ac` (`i_ac` into
  leg 1, for |`m_cm`| < |`m`|): the actuator of a neutral-point balancing loop. Keep
  |`m`| + |`m_cm`| ≤ 1. Added 2026-12-05 for the buffer of `single_phase_afe` (modelization-and-control).
- Space vector: `SV_pattern_generator_with_global_TRGO.slx`.
- DAB phase shift: `dab_single_phase_pwm_modulator.slx`,
  `dab_single_phase_pwm_modulator_with_corrections.slx` (two extra correction inputs),
  `three_phase_dab_modulator.slx` (built from two space-vector generators).
- Resonant and soft switching: `full_bridge_zvs_pwm_modulator.slx` (plus a
  `.slx.r2025b` copy of the same model saved for MATLAB R2025b),
  `half_bridge_LLC_modulator.slx` (frequency control only),
  `resonant_llc_modulator.slx` (variable frequency and phase displacement).

## `controllers`

Discrete PI regulators for the converter loops, plain Simulink.

- `pi_ctrl.slx` — PI with feed-forward input and output clamping.
- `dq_vector_pi.slx` — two PI channels with a vector-length limiter on the output and anti-windup
  clip-release logic.

## `filters`

Signal conditioning for the control loops.

- `discrete_time_low_pass_filter.slx` — first-order discrete low pass (Simulink).
- `phase_shift_filter.slx` / `phase_shift_filter_ccaller.slx` — all-pass giving 90° at a chosen
  frequency, used to build the virtual dq frame in single phase.
- `moving_average_filter.slx` / `_cc` and `simple_moving_average_filter.slx` / `_cc` — moving
  average over a period derived from the measured pulsation (the non-simple one interpolates
  between the two sample counts bracketing the period).
- `sogi_quadrature_generator.slx` / `_ccaller.slx` — second-order generalized integrator producing
  the αβ quadrature pair.

## `observers`

- `first_harmonic_tracker.slx` / `_ccaller.slx` — resonant observer locking onto the fundamental
  of a scalar signal, used to clean the grid voltage.
- `linear_double_integrator_observer_ccaller.slx` — position/velocity observer on a double
  integrator (C-Caller).

## `phase_lock_loops`

- `single_phase_pll_park.slx` — single-phase PLL built on the phase-shift filter and a double
  integrator observer (Simulink).
- `single_phase_pll_sogi.slx` — the same with SOGI as orthogonal-signal generator.
- `three_phase_dqpll_ccaller.slx` — three-phase dq PLL in C, returning the estimated pulsation and
  phase, the ξ/η grid voltages and the PLL lock state.

## `transformations`

Reference-frame rotations as MATLAB Function blocks: `alpha_beta_to_dq.slx`,
`dq_to_alpha_beta.slx`.

## `dclinks`

DC-link capacitor banks in Simscape, with a pre-charge ramp (variable resistor) and a voltage
measurement subsystem publishing the bus `m`.

- `dclink_for_two_levels.slx` — single capacitor.
- `dclink_with_center_tap.slx` — two capacitors with a mid-point.
- `dclink_for_three_levels.slx` — split DC link with neutral-point terminals, per-half sensing and
  initial conditions.

## `electrical_machines`

Machines and transformers wrapping the custom Simscape components of
[`../foundation/electrical_machines`](../foundation/electrical_machines), with a measurement bus
output.

- `induction_machine.slx` — wraps `im_uvw_2`.
- `permanent_magnet_synchronous_machine.slx` — wraps `pmsm_uvw_with_harmonics`, with the 5th/7th
  harmonic of the magnet flux, initial speed and phase and position-sensor error in the mask. The
  parameter `pp` is the number of poles, not of pole pairs. The initial fluxes `psi_r_u_init`,
  `psi_r_v_init`, `psi_r_w_init` stay in the mask for the models that set them, but are not used any
  more: the component computes the flux of the magnets from the angle.
- `single_phase_transformer.slx`, `saturable_single_phase_transformer.slx` (explicit saturation
  model), `three_windings_transformer.slx`.
- `configurable_trafo.slx` — the configurable transformer `configurable_transformer`: one or two
  three-phase primaries (star or delta), secondary three-phase (star or delta, any clock number) or
  single-phase (turns distribution `ws`), on a three-limb core. The block is the Simscape component
  itself, so its dialog is the mask: the configuration is in dropdowns and the block shows only the
  ports of the chosen configuration (no measurement bus; the limb flux linkages are physical-signal
  outputs). Built by `update_configurable_trafo.m`; the library is not named
  `configurable_transformer` so that it does not shadow the package of the component.

## `electronic_components`

Gate-driver logic and operational amplifiers, each available as a transistor-level Simscape
circuit and as an equivalent Simulink model.

- `dead_time_generator_cmos_circuit.slx` — dead-time generator built from discrete CMOS gates with
  RC networks (Simscape).
- `dead_time_generator_cmos_simulink.slx` — same function with MATLAB Function blocks.
- `deadtime_with_minimum_pulse_generator.slx` — three variants of a dead-time plus
  minimum-pulse-rejection generator: CMOS circuit, state machine, and state machine with an extra
  time constant.
- `opamp.slx` — five transistor-level operational amplifier cores (BJT and MOS, with and without
  bias current, with output clamp).

## `semiconductor_devices`

Standalone MOSFET models with gate, drain and source terminals and a measurement bus.

- `simple_mosfet.slx` — conduction and body diode.
- `adv_mosfet.slx` — adds the capacitance set, switching energies, gate resistances and drain and
  source stray inductances.

## `metering`

- `threephase_voltage_current_measure.slx`, `dual_threephase_voltage_current_measure.slx` —
  pass-through voltage and current sensing for one or two three-phase sets.
- `power_meter_iec.slx` — positive- and negative-sequence voltages, currents and P/Q according to
  IEC, computed with six moving-average filters over a half grid period.

## `loads`

Passive three-phase loads in Simscape: `three_phase_rl_load.slx`, `three_phase_rlc_load.slx`,
`dual_RL_load.slx` (two independent sets, for open-winding machines).

## `power_supply_emulators`

Programmable three-phase sources with positive- and negative-sequence references in ξ/η
coordinates (Simulink). Each one also exists as a MATLAB Function copy (`_mfcn`) with the same
block name, mask and output bus and far fewer non-virtual blocks, see
[`power_supply_emulators/README.md`](power_supply_emulators/README.md).

- `three_phase_voltage_emulator.slx` — sequence references and nominal values.
- `three_phase_voltage_emulator_mfcn.slx` — the same block as one MATLAB Function (3 non-virtual
  blocks instead of 44).
- `three_phase_voltage_with_frt_emulator.slx` — adds scripted fault-ride-through events (dip
  depths per sequence, start and end times, ramp, phase shift), driven by the FRT settings from
  [`../setup_files`](../setup_files).
- `three_phase_voltage_with_frt_emulator_mfcn.slx` — the same block as one MATLAB Function and
  one Integrator for the LVRT filter states (4 non-virtual blocks instead of 123).

## `lithium_ion_batteries`

- `lithium_ion_battery.slx` — pack built on the `lithium_ion_cell` Simscape component with the
  analytical OCV curve and a Kalman SOC estimator; the mask exposes the OCV coefficients, the RC
  branch, the hysteresis, the initial SOC and the Kalman covariances.

## `pem_fuel_cell`

- `pem_fuel_cell.slx` — block `pem_fuel_cell`: a PEM fuel cell stack seen from its two terminals
  (`fc+`, `fc-`), built on the Simscape component `pemfc_stack.pemfc_stack` of
  [`../foundation/electrochemical`](../foundation/electrochemical). Reversible voltage at the stack
  temperature and gas pressures, activation, concentration and ohmic losses, double layer, dip and
  recovery of the gas pressures after a load step; constant temperature. Mask parameter `p`, one
  struct (`pem_fuel_cell/pem_fuel_cell_param_example.m`: a generic stack of 400 cells, 100 kW
  class; `pem_fuel_cell/pem_fuel_cell_fit.m` makes it from the points of a polarization curve,
  `pem_fuel_cell/pem_fuel_cell_curve.m` gives the steady-state curve of a struct). Output `m`
  (8×1: voltage, current, reversible voltage, losses, pressures, hydrogen consumed, heat; indices
  in `pem_fuel_cell/pem_fuel_cell_m_index.m`). Model, parameters, limits and test bench in
  [`pem_fuel_cell/README.md`](pem_fuel_cell/README.md); `pem_fuel_cell/update_pem_fuel_cell.m`
  builds the library once `pemfc_stack_lib.slx` has been built:

  ```matlab
  cd library/foundation/electrochemical
  ssc_build pemfc_stack
  cd ../../masked_models/pem_fuel_cell
  update_pem_fuel_cell
  ```

## `mechanical_components`

- `simple_flexible_shaft.slx` — two-inertia torsional shaft wrapping the `flexshaft` component.

## `main_blocks`

- `afe_inverter_ctrl.slx` — the complete grid-side control application assembled from the blocks
  above: PLLs, sequence extraction, current control, instantaneous power, islanding detection,
  FRT according to VDE 4110, phase acquisition and compensation, quantization and logging. Mixed
  MATLAB Function and C-Caller implementation.

## `grid_following`, `grid_forming`

Single-block AFEs: the two-level bridge with DC-link capacitor and LCL filter is the Simscape
component `afe_ssc.afe_two_level_lcl` of [`../foundation/pwr_electronics`](../foundation/pwr_electronics),
the whole control with the PWM is one MATLAB Function, so that one converter counts as a handful
of nonvirtual blocks. Mask parameter `p`, one numeric struct (`p.hw`, `p.pwm`, `p.ctrl`); physical
ports `ug_a/b/c` (AC, left) and `Udc(+)/Udc(-)` (DC, right), input `t_master`, outputs `m` (17×1
measurements in pu, `M` of `afe_two_level_lcl`; `m(15:17)` are the filter capacitor currents, added in
November 2026, so a Demux of `m` needs 17 outputs) and `ctrl_log`. Description and user guide: the note
[`../documentation/grid_forming_following_afe`](../documentation/grid_forming_following_afe), also the
Help of the two masks (the Help button opens `grid_forming_following_afe.pdf` if it is on the MATLAB path,
otherwise the copy on GitHub). Example parameter structures, 400 V, 250 kW, 50 Hz, 4 kHz with double
update: `grid_forming/grid_forming_param_example.m` and `grid_following/grid_following_param_example.m`,
`p = grid_forming_param_example(tc)` with `tc` the step of the Simscape local solver of the model (copy
the file next to the model, change the numbers, keep the field names). The Unit Delay of the measurements
runs at `p.pwm.tc` of the mask (until October 2026 it read `param.glb_time.tc` from the base workspace).

- `grid_following_dqctrl.slx` — grid follower: FHT-PLL, DC-link voltage loop, dq current loop. Master/slave
  for converters in parallel on one DC link (November 2026): input `sync` and output `sync_out`, both
  `[i_xi_ref; i_eta_ref]` in pu of `ibez`; with `p.ctrl.slave = 1` the block keeps its PLL, its current
  loops and its modulator and takes the current references of the master (`sync_out` of the master to
  `sync` of the slave), `i_xi_ref` limited to ±`ixi_lim`, with its DC-link PI at rest; a master (field
  absent or 0) ignores `sync`. With one DC-link loop per block only the sum of the currents is defined.
  The control code is inside the block.
- `grid_forming_dqctrl.slx` — grid former: free-running phase generator, voltage loop on the FHT
  positive sequence of the terminal voltage, dq current loop. Master/slave for converters sharing one
  load: input `sync` and output `sync_out`, both `[theta; i_xi_ref; i_eta_ref; i_xi_n_ref; i_eta_n_ref]`;
  with `p.ctrl.slave = 1` the block runs only its current loop, with the angle and the current
  references of the master (`sync_out` of the master to `sync` of the slave). Optional
  negative-sequence compensator for unbalanced loads (e.g. a single-phase load on a transformer),
  `p.ctrl.nsc_enable = 1`, off when absent or 0: PI on the negative sequence of the terminal voltage
  (FHT, negative frame) giving negative-sequence current references, tracked by a resonant term at
  `2*fgrid` in the current loop; master and slaves need the same value. The control code is
  `grid_forming/private/afe_dq_ctrl_pwm.m`; `grid_forming/update_grid_forming_dqctrl.m` loads it
  into the block and adds the two ports. References for the compensator (full citations in the header
  of `afe_dq_ctrl_pwm.m`):
  1. Fortescue, symmetrical components, Trans. AIEE 37, 1918.
  2. Rodríguez et al., positive/negative-sequence calculation from quadrature signals (DSOGI), IEEE PESC
     2006, doi:10.1109/PESC.2006.1712059.
  3. Song, Nam, dual current control in positive and negative synchronous frames, IEEE Trans. Ind.
     Electron. 46(5), 1999, doi:10.1109/41.793344.
  4. Rodríguez et al., decoupled double synchronous reference frame, IEEE Trans. Power Electron. 22(2),
     2007.
  5. Liserre, Teodorescu, Blaabjerg, PI plus resonant current controller in a rotating frame, IEEE Trans.
     Power Electron. 21(3), 2006, doi:10.1109/TPEL.2006.875566.
  6. Teodorescu et al., proportional-resonant controllers and filters, IEE Proc. Electr. Power Appl.
     153(5), 2006, doi:10.1049/ip-epa:20060008.
  7. Yepes et al., discretization of resonant controllers, IEEE Trans. Power Electron. 25(7), 2010.
  8. Savaghebi et al., voltage unbalance compensation with voltage-source inverters, IEEE Trans. Smart
     Grid 3(2), 2012, doi:10.1109/TSG.2011.2181432.
  9. Teodorescu, Liserre, Rodríguez, *Grid Converters for Photovoltaic and Wind Power Systems*,
     Wiley-IEEE Press, 2011.
- `grid_forming_dqctrl_delta.slx`, `grid_following_dqctrl_delta.slx` (November 2026) — the same two
  blocks (`grid_forming_dqctrl_delta_mod1`, `grid_following_dqctrl_delta_mod1`) with the filter
  capacitors in delta: power stage `afe_ssc.afe_two_level_lcl_delta`. Same ports, mask parameter `p`
  and Help, so a block can be swapped with its star version. `p.hw.Cf` and `p.hw.Rcf` keep their
  meaning (per-phase values of the star): the block puts `p.hw.Cf/3` and `3*p.hw.Rcf` in each delta
  branch, so the same `p` gives the same filter and the same control behaviour. `m(15:17)` are the
  currents of the three delta capacitors `[icf_ab; icf_bc; icf_ca]` (`icf_ab` from node a to node b;
  line a takes `m(15) - m(17)`). The control is not copied: each block holds a library link to the
  MATLAB Function of its star version, so a change of the control code (e.g. with
  `update_grid_forming_dqctrl.m`) applies to both. The two libraries are made by
  `grid_forming/tools/make_dqctrl_delta.py` (python3, no MATLAB) from the star libraries; run it again
  after a change of the ports, mask or layout of a star block.

## `pmsm_inverter`

Single-block inverter for a permanent magnet synchronous machine (November 2026), the machine-side
counterpart of the AFE blocks above: the power stage is the same Simscape component
`afe_ssc.afe_two_level_lcl` (two-level bridge, DC-link capacitor, LCL filter), only the control is new,
one MATLAB Function. The machine is not in the block: connect any machine model to `u`, `v`, `w`. Normal
case L filter: `p.hw.Rcf` very high (1e5 Ω) and the second inductor reduced to a small leakage
(`p.hw.Lls2` > 0); LC filter: `p.hw.Cf` with a real damping resistor `p.hw.Rcf`. Mask parameter `p`, one
numeric struct (`p.hw`, `p.pwm`, `p.ctrl`; `p.hw.ubez`, `p.hw.ibez` are the bases of the machine);
physical ports `Udc(+)/Udc(-)` (DC, left) and `u/v/w` (machine, right), inputs `t_master`, `ref`
(`[enable; reference]`) and `enc` (electrical rotor angle of an encoder, grounded without encoder),
outputs `m` (17×1 measurements in pu, as the AFE blocks) and `ctrl_log` (44×1, indices in
`pmsm_inverter/pmsm_inverter_log_index.m`). User guide, checks and differences from the study model in
[`pmsm_inverter/README.md`](pmsm_inverter/README.md), which is also the Help of the mask.

- `pmsm_inverter_dqctrl.slx` — block `pmsm_inverter_dqctrl_mod1`. Field-oriented control of
  `foundations_of_power_electronics/inv_psm` (pwr-control/modelization-and-control) with the issues found
  in its design check corrected. Angle from the encoder, a back-EMF (active flux) observer or a five-state
  extended Kalman filter, `p.ctrl.angle_src` 0/1/2 (all three always run and are logged); optional
  hand-over from the encoder at low speed (`p.ctrl.omega_th`); flying start (the observers lock on the
  terminal voltage while the gates are off). Torque reference, speed PI or torque curve of the speed
  (generator), `p.ctrl.mode` 0/1/2; MTPA; dq current loop with feed-forward; SVPWM with dead-time
  compensation. Example parameters, one 267 kW system of the wind generator of `inv_psm` (104 poles,
  1070 V, 4 kHz with double update): `[p, mach] = pmsm_inverter_param_example(tc)` (L filter) or
  `pmsm_inverter_param_example(tc, 'LC')`. The control code is `pmsm_inverter/private/pmsm_dq_ctrl_pwm.m`;
  `pmsm_inverter/update_pmsm_inverter_dqctrl.m` loads it into the block. The library was made without
  MATLAB by `pmsm_inverter/tools/make_pmsm_inverter_dqctrl.py` (python3) from `grid_forming_dqctrl.slx`.
  Test bench `pmsm_inverter/test/test_pmsm_inverter.slx` (DC source, inverter, library PMSM, shaft on a
  velocity source): `pmsm_inverter_test_run` runs and checks three cases (back-EMF observer and EKF on the
  torque curve with flying start, torque steps with the LC filter).

## `afe_uvw_ctrl`

AFE control in the uvw (per-phase) frame as MATLAB Function blocks (November 2026): the control
subsystems of `foundations_of_power_electronics/afe_uvw_three_phase` (pwr-control/modelization-and-control),
which take almost 1000 non-virtual blocks, rewritten as five masked blocks of 2 non-virtual blocks each,
with readable MATLAB code in `afe_uvw_ctrl/src/` and one parameter struct `p` for all of them
(`afe_uvw_ctrl_param_example.m`, the numbers of the model). All signals pu, angle and pulsation from the
PLL; the blocks inherit the sample time and must run once per `p.ts` (the triggered control subsystem of
the model, or a fixed-step discrete model). User guide, algorithms, parameter table and checks in
[`afe_uvw_ctrl/README.md`](afe_uvw_ctrl/README.md), which is also the Help of the masks.

- `afe_uvw_ctrl.slx` — blocks `grid_voltage_sequences` (Clarke, positive/negative frames, moving
  average over half a grid period that follows the measured pulsation), `frt_vde4110` (fault
  ride-through VDE-AR-N 4110: detection with voltage-rate observers and state machine, power limitation
  flag, reactive current references from the voltage change against the pre-fault averages),
  `grid_current_sequences_q_ctrl` (grid current sequences and three PI controllers with clamped
  integrators that give the stack current references), `current_ctrl_uvw` (one resonant PI
  `kp + ki*s/(s^2 + 2*delta*w*s + w^2)` per phase, forward Euler, vector limiter, zero-sequence PI) and
  `islanding_detector` (new: passive detection with under/over-voltage, under/over-frequency, ROCOF and
  5th/7th harmonic criteria, each with its on-delay, latched output). The code was checked without MATLAB
  against a Python twin of the model's block diagrams (`tools/check_afe_uvw_ctrl.py`: PIs, FRT and
  current control equal to 1e-13 with the same inputs, the averages differ only in the transients) and
  the library was written by `tools/make_afe_uvw_ctrl.py`. Test bench `afe_uvw_ctrl/test/test_afe_uvw_ctrl.slx`
  (the five blocks in the chain of the model, a test source with a dip and a frequency ramp, an RL
  plant): `afe_uvw_ctrl_test_run` runs it and the same functions in a MATLAB loop, 15 checks.

## `cllc_dcx`

Single-block CLLC-DCX (isolated resonant DC/DC stage, DC transformer), the DC/DC counterpart of the
AFE blocks above and the compact version of `sst_cllc_dcx.slx` of `pwr-control/solid-state-transformers`
(`theory_analysis_solid_state_transformer/sst_cllc_dcx_800V_800V_50kW`, 35 kHz variant in
`sst_cllc_dcx_790V_700V_50kW`): the power stage (DC chokes,
DC-link capacitors, two full bridges with optional `Coss`, symmetrical resonant tank, transformer with
magnetizing inductance and core-loss resistance) is the Simscape component
`cllc_ssc.cllc_dcx_single_phase` of [`../foundation/pwr_electronics`](../foundation/pwr_electronics), the
modulator, the two synchronous rectifiers and the control are one MATLAB Function. Mask parameter `p`,
one numeric struct (`p.hw` = parameters of the ssc block with the options as 0/1, `p.pwm`, `p.ctrl`;
`cllc_dcx/cllc_dcx_param_example.m` builds the one of the 800 V / 800 V, 50 kW, 50 kHz stage of the SST,
`cllc_dcx_param_example_35kHz.m` the one of the 790 V → 700 V, 35 kHz variant);
physical ports `dc1+`/`dc1-` (left, side 1) and `dc2+`/`dc2-` (right, side 2, galvanically separate: one
Electrical Reference per side), input `t_master`, outputs `m` (15×1 measurements in pu) and `ctrl_log`
(24×1, indices in `cllc_dcx/cllc_dcx_log_index.m`). Documented, with the sizing of the stage and the
bench of `solid-state-transformers`, in [`../documentation/cllc_dcx`](../documentation/cllc_dcx)
(`cllc_dcx.pdf`).

- `cllc_dcx.slx` — block `cllc_dcx_mod1`. Both bridges at 50 % duty, bridge 2 shifted by the angle
  `phi`; each bridge in PWM, as synchronous rectifier on the sign of the current entering its own
  midpoint (hysteresis `sr_i_off`..`sr_i_on`, body diodes in between) or off (diode rectifier):
  `p.ctrl.sr_mode_1/2`. `p.ctrl.mode` 0 = open-loop DCX at fixed ratio (`phi0`; the design use: bridge 1
  in PWM, bridge 2 synchronous rectifier, swap the two modes for power from side 2 to side 1), 1 =
  current loop (PI on the current rectified into the DC link of the regulated side `p.ctrl.side` →
  `phi`), 2 = voltage loop → current loop (cascade); the sign of `phi` follows the sign of the tank
  reactance at the switching frequency (inductive above resonance, capacitive below), computed from
  `p.hw` or given as `p.ctrl.phi_sign`. Optional frequency soft start (`p.pwm.f_start`, `p.pwm.t_soft`)
  and enable time (`p.pwm.t_enable`). The control reads period averages of the DC quantities, quantized
  with `adc_q`, through a Unit Delay of one `p.pwm.tc`. The control code is
  `cllc_dcx/private/cllc_dcx_ctrl_pwm.m`; `cllc_dcx/update_cllc_dcx.m` builds the library from scratch,
  or loads the source into the existing block, once `cllc_ssc_lib.slx` has been built:

  ```matlab
  cd library/foundation/pwr_electronics
  ssc_build cllc_ssc
  cd ../../masked_models/cllc_dcx
  update_cllc_dcx
  ```

## `afe_single_phase_ttype`

Single-block single-phase three-level T-type AFE, the single-phase counterpart of the AFE blocks
above and the compact version of `single_phase_inverter_modA/B` of `sst_cllc_ttype_inv.slx` of
`pwr-control/solid-state-transformers` (`theory_analysis_solid_state_transformer/sst_based_on_full_bridge_ttype_inverter/sst_single_phase_cllc_single_phase_ttype_inv`):
the power stage (split DC link with its neutral point, two T-type legs of four switch +
antiparallel-diode pairs, LC output filter) is the Simscape component
`afe_ttype_ssc.afe_single_phase_ttype` of [`../foundation/pwr_electronics`](../foundation/pwr_electronics),
the acquisitions, the single-phase PLL, the current loop, the optional DC-link voltage loop and the
three-level PWM are one MATLAB Function. Mask parameter `p`, one numeric struct (`p.hw` = parameters
of the ssc block, `p.pwm`, `p.ctrl`; `afe_single_phase_ttype/afe_single_phase_ttype_param_example.m`
builds the one of the 50 kW, 800 V, 4 kHz module of the SST bench); physical ports `a`/`b` (left, AC
terminals after the filter) and `dc+`/`dc-` (right, DC link), inputs `t_master` and `sync`, outputs
`m` (13×1 measurements in pu), `ctrl_log` (32×1, indices in
`afe_single_phase_ttype/afe_single_phase_ttype_log_index.m`) and `sync_out`.

- `afe_single_phase_ttype.slx` — block `afe_single_phase_ttype_mod1`. Control at 2 `fpwm` (double
  update) on the rising edge of the TRGO of the local carrier: Park PLL on the terminal voltage with
  the virtual quadrature component (low-passed ξ/η rotated back) and a double integrator observer
  giving the angle of the control; first harmonic tracker on the current (fundamental and quadrature,
  then dq); dq vector PI with clip flag and integrator release, outputs divided by the acquired DC-link
  voltage (feed-forward) before the vector-length limiter; `m` = α component of (m_d, m_q); leg u
  modulated with `m`, leg v with `-m`, each leg as `single_phase_three_levels_PWM_modulator` (neutral
  switch on, outer switch at the duty, dead time around both edges). `p.ctrl.mode` 0 = current
  references (`i_ref` from `t_ref` with the slew `i_ref_slew`, `iq_ref`; positive d current = power from
  the DC link to the AC side), 1 = DC-link voltage loop (PI with filtered reference and measurement →
  d current reference). `p.ctrl.slave = 1`: the block applies m_d, m_q of the master wired to `sync`
  with its own PLL angle (`sync_out` = `[theta_hat; m_d; m_q]`), the scheme of the two modules in
  series of the bench. Optional enable time (`p.pwm.t_enable`, PI pre-loaded with the terminal voltage
  at the enable instant) and Gaussian noise on the current sample (`p.ctrl.i_noise_std`). The control
  reads the measurements quantized with `adc_q` through a Unit Delay of one `p.pwm.tc`. The control
  code is `afe_single_phase_ttype/private/afe_sp_ttype_ctrl_pwm.m`;
  `afe_single_phase_ttype/update_afe_single_phase_ttype.m` builds the library from scratch, or loads
  the source into the existing block, once `afe_ttype_ssc_lib.slx` has been built:

  ```matlab
  cd library/foundation/pwr_electronics
  ssc_build afe_ttype_ssc
  cd ../../masked_models/afe_single_phase_ttype
  update_afe_single_phase_ttype
  ```

## `interleaved_buck_3legs`

Single-block three-leg interleaved buck converter, the non-isolated DC/DC counterpart of the blocks above
and the compact version of `interleaved_buck.slx` of `pwr-control/modelization-and-control`
(`foundations_of_power_electronics/interleaved_buck_converter`): the power stage (DC-link capacitor, three
buck legs of two switch + antiparallel-diode pairs with one inductor each, common output capacitor) is the
Simscape component `buck_ssc.interleaved_buck_3legs` of [`../foundation/pwr_electronics`](../foundation/pwr_electronics),
the acquisitions, the output voltage loop, the three per-leg current loops and the interleaved PWM are one
MATLAB Function. Mask parameter `p`, one numeric struct (`p.hw` = parameters of the ssc block, `p.pwm`,
`p.ctrl`; `interleaved_buck_3legs/interleaved_buck_3legs_param_example.m` builds the one of the 750 V → 400 V,
250 kW, 4 kHz converter of the model, whose `init_model.m` produces the same struct as `param.buck`);
physical ports `dc+`/`dc-` (left, DC input) and `out+`/`out-` (right, output; `out-` is the negative rail),
inputs `t_master` and `sync`, outputs `m` (10×1 measurements in pu), `ctrl_log` (30×1, indices in
`interleaved_buck_3legs/interleaved_buck_3legs_log_index.m`) and `sync_out`.

- `interleaved_buck_3legs.slx` — block `interleaved_buck_3legs_mod1`. Three triangle carriers shifted by
  2π/3 (the output sees 3 `fpwm`), control at the extremes of carrier 1 (double update, 2 `fpwm`), the
  current of each leg sampled at the extremes of its own carrier (average value of the leg current, no
  ripple on the sample) and the duties of legs 2 and 3 loaded at their own extremes (shadow registers), so
  that the three loops see the same plant with one extra control step on legs 2 and 3. Cascade: PI on the
  output voltage (reference ramped with `u_ref_slew`, output the total current reference limited at
  `i_lim`) → one PI per leg on the leg current with the reference `i_ref/3` (inherent current sharing; the
  per-leg factors `kL`, `kRL` of the power stage give mismatched legs) → duty of the leg in
  [`m_low`, `m_up`], upper switch on around the carrier bottom, lower switch complementary with the dead
  time. `p.ctrl.mode` 0 = output voltage loop, 1 = total current reference (`i_ref` from `t_ref` with the
  slew `i_ref_slew`). Optional enable time (`p.pwm.t_enable`). The control reads the measurements quantized
  with `adc_q` through a Unit Delay of one `p.pwm.tc`. Master/slave for modules in parallel on the same
  capacitors (November 2026): `sync` and `sync_out` are `[i_ref; enable]`, the total current reference in
  pu of `ibez` and the enable state; with `p.ctrl.slave = 1` the block runs its three leg current loops
  with the reference of the master (`sync_out` of the master to `sync` of every slave) while the master is
  enabled, limited at `i_lim`, with its voltage PI at rest and `ctrl_log(27) = 2`; a master (field absent
  or 0) ignores `sync`. With one voltage loop per module only the sum of the module currents is defined.
  Optional `p.ctrl.fc_u_meas` [Hz] (November 2026): first-order low-pass on `u_out` and `udc` before the
  acquisition, the anti-aliasing filter of the measurement chain (absent or 0: no filter); without it the
  voltage loop aliases the switching ripple that converters with another carrier leave on the same
  capacitors. The control code is
  `interleaved_buck_3legs/private/interleaved_buck_3legs_ctrl_pwm.m`;
  `interleaved_buck_3legs/update_interleaved_buck_3legs.m` builds the library from scratch, or loads the
  source into the existing block, once `buck_ssc_lib.slx` has been built:

  ```matlab
  cd library/foundation/pwr_electronics
  ssc_build buck_ssc
  cd ../../masked_models/interleaved_buck_3legs
  update_interleaved_buck_3legs
  ```

## `interleaved_boost_3legs`

Single-block three-leg interleaved boost converter, the boost version of `interleaved_buck_3legs` (same
hardware, power flow reversed: battery on the inductor side, load on the DC link) and the compact
version of `interleaved_boost.slx` of `pwr-control/modelization-and-control`
(`foundations_of_power_electronics/interleaved_boost_converter`): the power stage (input capacitor
across the battery, three boost legs of two switch + antiparallel-diode pairs with one inductor each
from the input to the leg midpoint, DC-link capacitor) is the Simscape component
`boost_ssc.interleaved_boost_3legs` of [`../foundation/pwr_electronics`](../foundation/pwr_electronics),
the acquisitions, the DC-link voltage loop, the three per-leg current loops and the interleaved PWM are
one MATLAB Function. Mask parameter `p`, one numeric struct (`p.hw` = parameters of the ssc block,
`p.pwm`, `p.ctrl`; `interleaved_boost_3legs/interleaved_boost_3legs_param_example.m` builds the one of
the 200 V → 660 V, 750 A, 150 kW, 3 kHz converter of the model, whose `init_model.m` produces the same
struct as `param.boost`); physical ports `in+`/`in-` (left, battery) and `dc+`/`dc-` (right, DC link;
`in-` is the negative rail), inputs `t_master` and `sync`, outputs `m` (10×1 measurements in pu: leg
currents, their sum, input current, `u_in`, `udc`, DC-side current, capacitor currents), `ctrl_log` (30×1,
indices in `interleaved_boost_3legs/interleaved_boost_3legs_log_index.m`) and `sync_out`.

- `interleaved_boost_3legs.slx` — block `interleaved_boost_3legs_mod1`. Same carriers, sampling and
  shadow registers as the buck block (three triangle carriers shifted by 2π/3, control at the extremes
  of carrier 1 with double update, each leg current sampled at the extremes of its own carrier, duties
  of legs 2 and 3 loaded at their own extremes). Cascade: PI on the DC-link voltage (reference
  `udc_ref` ramped with `u_ref_slew` from `udc_ref_init`, the precharged link at the battery voltage;
  output the total input current reference limited at `i_lim`, negative = buck direction) → one PI per
  leg on the leg current with the reference `i_ref/3` → duty `d` of the lower (boost) switch in
  [`m_low`, `m_up`]; the modulator of the buck block gets `m = 1 - d` (lower switch on around the
  carrier top, upper switch complementary with the dead time: the leg current is at its average at
  both carrier extremes). The plant of the current loops is the same integrator `udc/L` as the buck
  (same gains, 225 Hz); the voltage loop crosses at 40 Hz, a quarter of the right-half-plane zero of
  the boost at nominal load (157 Hz). `p.ctrl.mode` 0 = DC-link voltage loop, 1 = total input current
  reference (`i_ref` from `t_ref` with the slew `i_ref_slew`). Optional enable time (`p.pwm.t_enable`).
  The control reads the measurements quantized with `adc_q` through a Unit Delay of one `p.pwm.tc`.
  Master/slave (`sync`, `sync_out` = `[i_ref; enable]`, `p.ctrl.slave = 1`) and the optional low-pass
  `p.ctrl.fc_u_meas` on the acquired voltages (`u_in`, `udc`) as in the buck block (November 2026).
  The control code is `interleaved_boost_3legs/private/interleaved_boost_3legs_ctrl_pwm.m`;
  `interleaved_boost_3legs/update_interleaved_boost_3legs.m` builds the library from scratch, or loads
  the source into the existing block, once `boost_ssc_lib.slx` has been built:

  ```matlab
  cd library/foundation/pwr_electronics
  ssc_build boost_ssc
  cd ../../masked_models/interleaved_boost_3legs
  update_interleaved_boost_3legs
  ```
