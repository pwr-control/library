# User defined functions — C code for the C-Caller blocks

The control algorithms in C. The same source runs inside the Simulink models through C-Caller
blocks and on the target, so simulation and firmware share one implementation. The folders
`ekf_im`, `hex2bin` and `maximum_bits` hold MATLAB code instead.

## Layout

```
user_defined_functions/
├── ccaller/
│   ├── all_ccallers.h      aggregator header (the 28 files wired into the C-Caller set)
│   ├── all_ccallers.c      list of the matching source file names — a manifest, not compilable C
│   ├── include/            50 headers
│   ├── src/                49 sources
│   └── check/              checks of the C code without Simulink (gcc and Python)
├── ekf_im/                 EKF of the induction machine (MATLAB, MATLAB Function block)
├── hex2bin/
└── maximum_bits/
```

## How a function is organised

Each algorithm comes as two pairs of files:

- **`<name>.h` / `<name>.c`** — the portable core. It owns a `<name>_t` state struct (aliased by
  an upper-case macro) and exposes `<name>_init()`, usually `<name>_ts()` to set the sampling
  time, `<name>_reset()`, sometimes `<name>_update()`, and `<name>_process()`, each taking
  `volatile <NAME> *` as first argument. All state is `float`, nothing is allocated dynamically.
- **`<name>_simulink.h` / `<name>_simulink.c`** — the C-Caller shim. A C-Caller block cannot
  return more than one value, so the shim declares a `<name>_output_t` struct and one flat entry
  point `<name>_process_simulink(...)` with scalar arguments, holding the core state in a
  file-scope instance that is initialized lazily on the first call or on `reset`.

`include/math_f.h` is the shared constants header (π, 2π/3, 1/√3, √3/2, pulse width, …), included
by every core. Quantities are per unit (`_pu`) and estimated values carry `_hat`. Every file
carries an SPDX MIT licence header.

To use the blocks, add `ccaller/include` to the model's custom-code include path and the sources
listed in `all_ccallers.c` to its source file list.

## Current and vector control

- `rpi.*` — resonant PI current controller: PI plus a two-state resonant block, anti-windup and a
  DC-link-referred output limit.
- `dqvector_pi.*` — d and q PI current controllers with common output clipping.

## Speed control of elastic drivetrains

Written for a two-mass drive (motor, load and the elasticity between them — the ropeway case).

- `advanced_speed_control.*` — three-state observer with integral state feedback; returns the
  torque reference and the estimated motor speed, load speed and shaft torque.
- `adv_speed_ctrl_pisf.*` — the same plant in PI + state feedback form with an explicit torque
  limit.
- `adv_speed_ctrl_pisfle.*` — PISF with load estimation: a four-state observer that also returns
  the estimated load torque.

## Observers

- `bemf_obsv.*` — back-EMF / rotor-flux observer in αβ giving speed and angle, with phase
  compensation and an output speed filter.
- `bemf_obsv_load_est.*` — the same extended with a Luenberger mechanical loop estimating the load
  torque.
- `bemf_obsv_ipm.*` — `bemf_obsv` for a machine with `ld` ≠ `lq`, with a high-frequency voltage for
  the start from standstill: see [below](#bemf_obsv_ipm).
- `first_harmonic_tracker.*` — second-order resonant observer locking onto the fundamental of a
  scalar signal; returns the estimate and its derivative.
- `harmonic_tracker.*` — the generalized version, tuned on an arbitrary harmonic.
- `linear_double_integrator_observer.*` — position and velocity observer on a double integrator.

### bemf_obsv_ipm

`bemf_obsv` with three additions. `bemf_obsv` itself is not changed; with `ld = lq`, `hf_voltage = 0`
and `fb_compensation = 0` the two functions give the same numbers, bit by bit.

- **`ld` ≠ `lq`.** `lq·i` is subtracted from the flux of the stator. What is left, the active flux
  `psi_m + (ld − lq)·i_d`, is along the magnets with any current, so `atan2` and the PLL stay as they
  are. Its value is the one towards which `fb_p` pulls.
- **Start with the injection** (`hf_voltage` > 0). A voltage at `hf_frequency` along the estimated d
  axis gives a current that, if the angle is wrong, has a part along q. The ratio of the two parts is
  the error for the same PLL: alone below `omega_hf_1`, then together with the flux, which remains
  alone from `omega_hf_2` on. The injection cannot tell north from south, so at the start the function
  asks for a current (`i_q_start`) until the rotor has turned by half an electrical radian, in one
  direction or the other, and takes the sign from the back-EMF. In the check the rotor turns by 30 to
  120 electrical degrees before the speed control stops it, 0.5° to 2° of the shaft with 60 pole pairs.
  If the rotor is already turning faster than `omega_hf_2`, its back-EMF gives speed and angle first, with
  the current at zero. Dead time and offset of the sensors then add a constant voltage to it: the function
  separates the part that turns from the constant.
- **`fb_compensation`.** `fb_p` lets an error of `psi_m`, `rs` or of the inverter move the angle; with
  1 this angle is calculated and given back, with 0 all is as in `bemf_obsv`.

Around the block:

- `u_alpha`, `u_beta`: the voltage applied from this sample to the next one, i.e. the reference
  calculated at the sample before, with the injection and without the compensation of the dead time;
- the current regulators use `i_d_hat` and `i_q_hat`, which do not contain the injection, with a
  bandwidth of a tenth of `hf_frequency` or less; `u_d_hf` is added to the voltage reference along d;
- `start_state` 0, 1 and 2 (rotor turning?, axis of the magnets, north or south): references of the
  current zero along d and `i_q_start` along q, speed regulator at zero. 3: angle known, speed or torque
  control;
- in `start_state` 0 `theta_hat` and the speed are not yet those of the rotor: they are those of a frame
  with the whole back-EMF along q. With `omega_pu_hat_flt·psi_m` added to the voltage along q, as with any
  field-oriented control, the current stays small from the first samples: 0.25 pu at most with the rotor at
  1 pu. Here the back-EMF may need all the voltage: room for `hf_voltage` is to be kept only in 1 and 2, and
  in 3 below `1.1·omega_hf_2`;
- `theta_hat` is the angle at the next sample; for the inverse Park add `0.5·omega·omega_bez·ts`;
- `reset` stays at 1 while the PWM is off;
- C code that already knows angle and speed calls `bemf_obsv_ipm_start()` after `bemf_obsv_ipm_ts()`, and
  there is no start.

`check/bemf_obsv_ipm_drive.c` is an example with regulators and machine.

| Parameter | Value used in the check | |
| --- | --- | --- |
| `fb_p_1`, `fb_p_2` | 0.2 | the check also starts with values from 0.05 to 1 |
| `p_1`, `p_2` | 0 | with the injection and with `fb_compensation = 1` |
| `kalman_omega`, `kalman_theta` | poles at 1 and 4 times `omega_bez` | as in the models with `bemf_obsv` |
| `phase_compensation_omega` | `2·omega_bez·ts` | two samples of delay of the flux |
| `fb_compensation` | 1 | |
| `omega_flt_fcut` | 20 Hz | for a speed control on `omega_pu_hat_flt` |
| `hf_voltage` | 0.8 pu with `ld/lq` 0.74, 0.4 pu with 0.42 | less saliency needs more voltage; 0: no injection |
| `hf_frequency` | 500 Hz | rounded to a period of 8 to 64 samples, multiple of 4. With `ts` 50 µs 1 kHz works too: half the current of the injection, but 2.3° of noise in the angle at standstill instead of 1.4° |
| `hf_pll_omega` | 60 rad/s | |
| `omega_hf_1`, `omega_hf_2` | 0.1, 0.2 pu | `start_state` 0 lasts `4/(omega_hf_2·omega_bez)`, 0.21 s here |
| `i_q_push` | 0.5 pu | more than friction and load at standstill |

Filters, tables and gains of the injection follow from `ts` and from these values: with another
switching frequency only `ts`, `phase_compensation_omega` and the gains of the PLL change.

`check/check_bemf_obsv_ipm.py` compiles the C code and runs it with a 288 kW, 15 r/min, 120-pole
machine in two versions, `ld/lq` 0.74 and 0.42, with an IGBT inverter at 4 kHz and a SiC one at 10 kHz;
its output is in `check_bemf_obsv_ipm_output.txt`. The current sensors have noise, offset and an error of
gain; the inverter is the bridge with carrier, dead time and diodes in the starts from standstill and with the
rotor already turning, in the reversals, at constant speed with load and in the random runs, its mean
voltage in the other ones:

- start from standstill at every angle of the rotor: the angle is known after 0.5 s with the machine
  alone (0.21 s to the rated speed), 0.8 s with a turbine (4.5 s). Then 1 pu of load at standstill and a
  reversal at 0.3 pu with an error below 10°;
- rotor already turning, up to ±1 pu: error of 8° at most when the angle becomes known, 5° from 50 ms later;
- from 1 to −1 pu with a step of the speed reference, at the largest torque: 16° with the machine alone,
  6° with 1 s to the rated speed;
- at constant speed, from 0 to 1 pu with 1 pu of load, no error of the mean speed (2·10⁻⁴ pu at most, the
  noise of the measure) and 0.4° of mean error of the angle;
- at 0.3 pu with 1 pu of load: `rs` wrong by 20 % 0.6°, `psi_m` wrong by 5 % 0.2°, dead time not
  compensated 2.4°, `lq` wrong by 10 % 3.5°. `lq` is the value to know well;
- 80 random runs with `rs` wrong by up to 30 %, `ld` and `lq` by 10 %, `psi_m` by 5 % and the dead time
  compensated from 0 to 100 %: the angle is never lost, the largest error is 13°.

What to keep in mind:

- the injection needs saliency: with `ld = lq` the start stays in `start_state` 2, with the rotor held by
  a current that does not turn. It also stays there while `i_q_push` cannot move the rotor, and goes on
  when it moves;
- a speed imposed from outside and below about 0.06 pu does not tell north from south either: the start
  waits;
- `ld` and `lq` are constant. Saturation is not considered: where `lq` falls with the load, the angle
  has the error of a wrong `lq`;
- with no current at all (no load, no friction) the dead time hides the back-EMF: with the SiC inverter above
  the angle can be wrong by 15° at 0.3 pu and 10° at 0.5 pu. 0.05 pu of current are enough for 3°;
- for the same reason, with less than 0.01 pu of current at the rated speed (the DC source is missing) the
  angle oscillates by 9 to 10° at the electrical frequency: the part of the error of the inverter that does
  not turn moves the flux by `2·u/fb_p`. With `fb_p` 0.4 it is 3 to 5° with the IGBT and 8° with the SiC, and
  the other results of the check stay the same. Above 0.4 the dead time, if not compensated, counts more.
  With a large inertia (the turbine, 4.5 s) the poles of the PLL can also be four times lower: 1 to 3° with
  the IGBT, 4 to 5° with the SiC, and the other results with the turbine change by 1° at most. The speed
  follows more slowly: in the transients of `inv_psm_sensorless` its largest error goes from 0.03 to 0.05 pu.
  With the machine alone (0.21 s) they cost too much, 17° instead of 9° after the start;
- in Simulink the function has run in `inv_psm_sensorless` of the repository `modelization-and-control`, with
  the IGBT and with the SiC. It has not been tried on a machine yet.

## Grid synchronization

- `dqpll_grid.*` — three-phase dq PLL for grid connection: PI plus double integrator, a five-state
  lock machine (stop, fault, start, run, connecting) and lock-loss fault counters.
- `dqpll_thyr.*` — the same retuned for a thyristor rectifier front end (wider lock windows).
- `single_phase_pll.*` — single-phase PLL: orthogonal signal generation plus PI and double
  integrator, with an embedded first-order filter on the ξ/η components.

## Modulators

- `sv_pwm.*` — space-vector PWM: sector detection, dwell times, symmetric centring and
  overmodulation clamping, returning the three duty cycles.
- `sv_pwm_cm.*` — the same with an added zero-sequence input applied to the zero-vector split.

## Firing-pulse generators for line-commutated rectifiers

These declare their own `…ProcessSimulink` entry point instead of a separate `_simulink` pair.

- `six_pulse_rect.*` — six-pulse thyristor bridge: six ramps over the period, level detection at
  the firing angle and a pulse-width limiter.
- `twelve_pulse_rect.*` — twelve-pulse (delta and wye) version with separate pulse outputs.
  `src/twelve_pulse_rect_old.c` is the previous implementation, kept for reference.
- `dual_six_pulses_rect.h` — dual bridge (positive and negative group). Header only: the source is
  not in `src/`.

## Filters

- `mavgflt.*` — moving average over a variable period, interpolating between the sample counts
  bracketing it.
- `mavgflts.*` — simplified single-sum moving average.
- `dsmavgflt.*` — double/decimated-sum moving average.
- `phase_shift_flt.*` — all-pass giving 90° at the chosen frequency, with output scaling.
- `sogi_flt.*` — second-order generalized integrator producing the αβ quadrature pair.

## State machines

- `global_state_machine.*` — converter supervisory machine: global and inverter state, command and
  error words, PWM enable and start/stop edges; states stop, ready, connecting, run, disconnecting
  and error, with bit-mapped faults (DC-link overvoltage, per-phase overcurrent, driver, IGBT
  overtemperature).
- `fb_state_machine.*` — the same machine with feedback-based transition guards (DC-link voltage
  and duty thresholds). It reuses the same include guard and symbol names, so it is an alternative
  build of the same unit, not a second one to be compiled alongside.

## Extended Kalman filter of the induction machine (MATLAB)

`ekf_im/` is MATLAB code written for a MATLAB Function block (`%#codegen`), with the data built by
the class `ekf_im_setup` of `setup_files/objs`.

- `ekf_im_step.m` — one step of the six-state filter x = [iα iβ ψα ψβ ω T_load] in pu:
  second-order Taylor prediction (forward Euler is unstable on the rotor-flux mode above about
  0.28 pu of speed at 8 kHz), covariance with the first- or second-order transition matrix,
  Joseph-form correction, speed and load torque held at zero while the shaft is known to be at
  standstill. The coefficients come as an `ekf_im_setup` object in a script or as a struct with
  the same field names in a block.
- `test_ekf_im.m` — check without Simulink on the 261 kW machine of inv_im: magnetization, speed
  ramps and load steps under a rotor-flux oriented control, with the filter as observer or in the
  loop (sensorless). With exact parameters the flux angle error stays below 0.2° in steady state,
  with peaks of 2.9° and 3.7° at the 0.3 pu and 0.5 pu load steps. The derivation and the choice
  of Q and R are in the research note `im_foc_ekf_sensorless` (pwr-control/repositories-documentation).

## MATLAB helpers

- `hex2bin/hex2bin.m` — hexadecimal string to binary string, with an optional minimum bit count
  (third-party, its licence is in the folder).
- `maximum_bits/max_bits.m` — number of binary bits needed to represent a given number of decimal
  digits.
