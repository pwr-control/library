# `pem_fuel_cell` — PEM fuel cell stack in one block

Rev. 00, 2026-12-24.

A proton exchange membrane (PEM) fuel cell stack seen from its two terminals, for the study of the converter
and of the system around it: the polarization curve with its three losses, the double layer that separates
what the current ripple sees from what a load change sees, and the gas pressures after a change of load.

- **One block, one struct.** The stack is the Simscape language component `pemfc_stack.pemfc_stack` of
  [`../../foundation/electrochemical`](../../foundation/electrochemical); the block gives it one mask
  parameter, the struct `p`, and one measurement output.
- **Parameters from a polarization curve.** `pem_fuel_cell_fit` gives the struct from the points of a curve,
  `pem_fuel_cell_curve` gives the curve of a struct: the same equations as the component, at steady state.
- **The run starts at steady state**, at the current that the network draws at time zero.
- **Constant temperature.** No thermal model, no membrane humidity, no compressor: see
  [Limits](#limits-and-advice).

## Files

| File | Content |
|---|---|
| `pem_fuel_cell.slx` | library, block `pem_fuel_cell` |
| `update_pem_fuel_cell.m` | builds the library from scratch, or refreshes the block (MATLAB) |
| `pem_fuel_cell_param_example.m` | example parameter struct `p`: a generic stack of 400 cells, 100 kW class |
| `pem_fuel_cell_curve.m` | steady-state voltage of a struct `p` at given currents, with the single terms, the heat, the hydrogen and the slope of the curve |
| `pem_fuel_cell_fit.m` | struct `p` from the points of a polarization curve |
| `pem_fuel_cell_m_index.m` | indices of the output `m` (8×1) |
| `private/pem_fuel_cell_constants.m` | constants shared by the two functions, the same numbers as in the component |
| `test/test_pem_fuel_cell.slx` | test bench: the block on a controlled current source |
| `test/pem_fuel_cell_test_run.m` | builds the bench when missing, runs three cases and checks them (table with limits) |
| `../../foundation/electrochemical/+pemfc_stack/pemfc_stack.ssc` | the component (source of the model) |

## Ports

| Port | Side | Content |
|---|---|---|
| `fc+`, `fc-` | right (physical) | terminals of the stack; the current is positive out of `fc+` |
| `m` | output, 8×1 | `m(1)` voltage [V], `m(2)` current [A], `m(3)` reversible voltage of the stack [V], `m(4)` activation and concentration loss [V], `m(5)` hydrogen pressure [bar], `m(6)` oxygen pressure [bar], `m(7)` hydrogen consumed [g/s], `m(8)` heat released [W]; indices in `pem_fuel_cell_m_index.m` |

The network of the block needs an Electrical Reference and a Solver Configuration, as any Simscape network.
The component itself (block `pemfc N stack` of `pemfc_stack_lib`) has the same two terminals, the output `M`
with the same eight signals and the four outputs of its previous version (`pH2*`, `pO2*`, `mH2net`, `mO2net`).

## Model

All the cells are equal and in series: the equations are those of one cell, the stack is `Ncells` times it.
`i` is the current of the stack, `i_f` the part of it that goes through the reaction (the rest charges the
double layer), `pH2*` and `pO2*` the partial pressures at the catalyst, in bar.

```
u    = Ncells·e − uc − Rohm0·i                                     voltage of the stack
e    = (ΔH − T·ΔS)/(2F) + R·T/(2F)·ln(pH2*·√pO2*)                  reversible (Nernst) voltage of one cell
uc   = Ncells·[ A·asinh((i_f + i_n)/(2·i_0)) − B·ln(pO2*/pO2 − i_f/i_lim) ]
Cdlc·d(uc)/dt = i − i_f                                            double layer

p0·Va/(R·T)·d(pH2*)/dt = mH2 − i/(2F) + p0·Va/(R·T)·(pH2 − pH2*)/tau_pa
tau_a·d(mH2)/dt        = i/(2F) − mH2
p0·Vc/(R·T)·d(pO2*)/dt = mO2 − i/(4F) + p0·Vc/(R·T)·(pO2 − pO2*)/tau_pc
tau_c·d(mO2)/dt        = i/(4F) − mO2
```

- **Reversible voltage.** `ΔH` = 285.83 kJ/mol and `ΔS` = 163.30 J/(mol·K) are the enthalpy and the entropy of
  the reaction H2 + ½O2 → H2O with liquid water: 1.229 V at 25 °C and 1 bar, 1.19 V at 70 °C. The pressures
  enter through the logarithm (Nernst). The two constants are fixed in the component.
- **Activation.** `A·asinh((i_f + i_n)/(2·i_0))` is the Butler-Volmer law with equal transfer coefficients:
  the Tafel law `A·ln((i_f + i_n)/i_0)` for any current above the exchange current `i_0`, a straight line
  through zero below it. It has no singular point: the model also runs at no load and with a current forced
  backwards, where the voltage rises steeply above the no-load value (a stack takes almost no reverse
  current). The internal current `i_n` (hydrogen that crosses the membrane) sets the voltage at no load,
  which is far below `e`. In the component the function is evaluated on a positive argument, as
  `−A·asinh(−x)` when `x` is negative: on a large negative argument `asinh` loses digits and the solver does
  not converge with a reverse current.
- **Concentration.** `−B·ln(c)`, where `c = pO2*/pO2 − i_f/i_lim` is the oxygen at the catalyst over its value
  at rest: it falls with the current, and it is zero at the limiting current `i_lim`. When the oxygen pressure
  dips after a load step the limiting current falls with it. Below `c` = 0.02 the logarithm continues as a
  straight line, so that a run past the limiting current does not stop: the voltage collapses there (1 V/A
  with the example), which is the right message. `B = 0` switches the term off.
- **Double layer.** `Cdlc` is across the activation and concentration losses, not across the ohmic
  resistance. A current step is felt at once as `Rohm0` times the step; the rest of the change of voltage
  follows with the time constant `Cdlc` times the slope of `uc` (1 to 2 ms under load with the example, most
  of a second at no load). The current ripple of a converter at kHz sees `Rohm0` alone.
- **Gas supply.** The flow of each gas follows the consumption with a lag (`tau_a`, `tau_c`: valve, compressor,
  manifold). Meanwhile the cell consumes the gas stored in its volume and the pressure dips; the pressure
  control brings it back to its set value (`pH2`, `pO2`) with the time constant `tau_pa`, `tau_pc`. After a
  current step `Δi` the dip of the oxygen pressure is

  ```
  Δp = a·tau_c·tau_pc/(tau_pc − tau_c)·[exp(−ts/tau_pc) − exp(−ts/tau_c)],   a = R·T/(p0·Vc·4F)·Δi
  ts = tau_c·tau_pc/(tau_pc − tau_c)·ln(tau_pc/tau_c)      (Δp = a·tau_c/e at ts = tau_c when the two are equal)
  ```

  and the same for hydrogen with `2F`, `Va`, `tau_a`, `tau_pa`. The dip lowers `e` a little and, for the
  oxygen, raises the concentration loss: this is the undershoot of the voltage after a load step.
- **Derived outputs.** Hydrogen consumed `Ncells·(i_f + i_n)/(2F)` (in g/s on `m(7)`); heat
  `Ncells·ΔH/(2F)·(i_f + i_n) − u·i`, the enthalpy of the hydrogen burned minus the electrical power (liquid
  water).

With the pressures at their set values and the double layer at rest the model is the steady-state curve

```
u = Ncells·[ e − A·asinh((i + i_n)/(2·i_0)) + B·ln(1 − i/i_lim) ] − Rohm0·i
```

which is what `pem_fuel_cell_curve(p, i)` returns, with every term, the electrical power, the heat, the
hydrogen, the efficiency on the lower heating value and the slope `r_diff = −du/di`. The form of the losses is
the one of [2] and [3]; the gas balance and the double layer follow [1], with the difference explained in
[Coming from the previous version](#coming-from-the-previous-version-of-pemfc_stack).

## Parameter `p`

One numeric struct, see `pem_fuel_cell_param_example.m`. Every field is the parameter of the component with
the same name.

| Field | Unit | Meaning | Example |
|---|---|---|---|
| `Ncells` | – | cells in series | 400 |
| `T` | K | temperature of the stack | 343.15 |
| `pH2` | bar | partial pressure of hydrogen at the anode catalyst, at rest | 1.5 |
| `pO2` | bar | partial pressure of oxygen at the cathode catalyst, at rest | 0.3 |
| `A` | V | Tafel slope of one cell, natural logarithm (`A·ln 10` per decade) | 0.03 |
| `i_0` | A | exchange current | 2.2e-4 |
| `i_n` | A | internal current | 0.24 |
| `Rohm0` | Ω | ohmic resistance of the stack (membranes, plates, contacts) | 0.08 |
| `B` | V | concentration loss of one cell; 0 = none | 0.03 |
| `i_lim` | A | limiting current with the oxygen pressure at `pO2` | 600 |
| `Cdlc` | F | double-layer capacitance of the stack: that of one cell over `Ncells` | 0.015 |
| `Va`, `Vc` | m³ | anode and cathode volume of one cell | 5e-6, 8e-6 |
| `tau_a`, `tau_c` | s | lag of the hydrogen and of the air flow on the current | 0.05, 0.1 |
| `tau_pa`, `tau_pc` | s | time in which each pressure comes back to its set value | 0.1, 0.1 |

Where the numbers come from:

- `Ncells`, `T` and the working pressures are data of the stack. For air at the absolute pressure `p` the
  oxygen is about 0.21 times `p` minus the vapour pressure of water (0.31 bar at 70 °C), less along the channel:
  0.3 bar is air at about 2 bar.
- `A`, `i_0`, `i_n`, `Rohm0`, `B`, `i_lim` come from the polarization curve: next section.
- `Cdlc` is not in a polarization curve: 10 to 30 mF/cm² of active area per cell, over `Ncells`. It only
  matters for load changes faster than a few ms.
- `Va`, `Vc`, the lags and the recovery times set the depth and the length of the dip after a load step. They
  belong to the balance of plant more than to the stack: take them from a measured step when there is one,
  otherwise treat them as equivalent values (the dip is proportional to the lag and to 1/V).

The example is a generic stack of the 100 kW class (400 cells of about 300 cm², hydrogen and air, 70 °C) with
typical values of the literature, not a product: 391 V at no load, 273 V and 82 kW at 300 A, 257 V and 103 kW
at 400 A, limiting current 600 A.

## From a polarization curve

```matlab
i = [0 30 60 120 180 240 300 360 400];                   % [A]  points of the curve of the stack
u = [391 330 319 304 293 283 273 264 257];               % [V]
[p, fit] = pem_fuel_cell_fit(i, u, 400, 'T', 273.15 + 70, 'i_lim', 600);
plot(i, u, 'o', 0:5:450, pem_fuel_cell_curve(p, 0:5:450)), disp(fit.rms)
```

The function needs the number of cells; temperature and pressures are options (`'T'`, `'pH2'`, `'pO2'`). With
the reversible voltage fixed by them, the cell voltage is linear in `A`, `A·ln(i_0)`, `Rohm0` and `B` once
`i_n` and `i_lim` are given: these come from a least-squares problem with non-negative unknowns, `i_n` from a
search on the point at no load. Three things to know:

- **Limiting current.** Give `'i_lim'` when the curve shows the knee or the datasheet states it; `'auto'` tries
  a set of values above the largest current of the curve; the default `'none'` puts `B = 0` (a curve that stops
  before the knee does not say where it is).
- **Ohmic resistance.** On a curve that is nearly a straight line at high current the split between activation
  and ohmic loss is weak, and `Rohm0` can come out as zero. `Rohm0` is what the converter sees at its ripple
  frequency: when it is known (high-frequency resistance, current-interrupt test, 0.1 to 0.25 mΩ per cell of
  300 cm² as an order of magnitude) give it with `'Rohm0'` and the fit finds the rest.
- **Residuals.** A real curve is taken with pressure, humidity and air flow that change with the load, the
  model keeps them constant: residuals of 1 to 2 % are normal. Check `fit.err`.

`Cdlc`, the volumes and the time constants are not in a polarization curve: the function fills them with
the values of the example scaled to the largest current. Change them afterwards.

## How to use it

1. Put `library/masked_models/pem_fuel_cell` on the MATLAB path (`addpath(genpath(...))` of the library adds
   it). The Simscape library `pemfc_stack_lib.slx` and the block are in the repository, built with R2026b (an
   earlier release does not open them); with a later release build the Simscape library again if the block
   does not compile: `ssc_build pemfc_stack` in `library/foundation/electrochemical`.
2. Make the struct: `p = pem_fuel_cell_param_example()` or `p = pem_fuel_cell_fit(i, u, Ncells, ...)`, and
   look at its curve with `pem_fuel_cell_curve`.
3. Drop the block into the model, set its mask parameter to the struct, connect `fc+` and `fc-`.
4. Log `m` when the pressures, the hydrogen or the heat are of interest. It is an 8×1 matrix signal: a
   To Workspace block in the array format stores it as 8×1×N, unless a Reshape block (1-D array) comes
   before it.

The run starts at steady state at the current of time zero: with an inductor at zero current on the
terminals the stack starts at its no-load voltage, with a current source at its working point.

## Limits and advice

- **Constant temperature and humidity.** `T` is a parameter and `Rohm0` does not depend on the water content
  of the membrane. Start-up, drying and flooding are not in the model. The heat on `m(8)` is there to feed a
  thermal model outside the block.
- **No compressor and no purge.** The supply is two lags and two recovery times. The oxygen dip after a load
  step is represented, the dynamics of the air compressor and its power are not. The power of the auxiliaries
  is not subtracted: the block gives the gross power of the stack.
- **Equal cells.** One cell times `Ncells`: no weak cell, no cell reversal.
- **Reverse current.** The model stays solvable and the voltage rises steeply, as a real stack does at
  first; what happens next in a real stack (it must not be fed backwards) is not represented. A short
  reverse pulse charges the double layer before anything else: the voltage rises by its charge over `Cdlc`.
  Put the blocking diode or the converter in the model as in the plant.
- **Ageing.** One struct is one state of health: for beginning and end of life use two structs, each from
  its own curve.
- **Solver.** The equations are smooth, and the fastest time constant is the double layer under load (about
  1 ms with the example). The test bench runs with a variable-step solver (`ode23t`). The block has also
  been run in a switching model with the fixed-step local solver (Backward Euler, step 0.5 µs, three stacks
  on three boost legs): each stack starts at its no-load voltage with no current and, 0.35 s after the load
  ramp, is within 1 V of its steady-state curve, with the pressures still recovering.

## Coming from the previous version of `pemfc_stack`

The component keeps its name, its two terminals and its four outputs, so the lines of a model that uses it
stay. The parameters change and must be set again.

| Previous | Now |
|---|---|
| `DGibbs` (default 285.8 kJ/mol, which is the enthalpy: 1.48 V per cell), `n`, `F`, `R`, `p0` | constants inside the component; the reversible voltage follows `T` |
| no activation loss | `A`, `i_0`, `i_n` |
| `Ract`, `Rconc`: a linear resistance across the double layer | the activation and concentration laws above, with `B`, `i_lim` |
| pressures integrated from the lag of the supply with no recovery: after any change of load they stayed at a new value, in proportion to the current, down to zero near the rated current | recovery to `pH2`, `pO2` with `tau_pa`, `tau_pc` |
| initial pressures as high-priority targets | start at steady state; `pH2`, `pO2` are the working pressures |
| – | output `M` (8×1) |

In [1] the balance of the stored gas with a lagged supply is not integrated either: its effect enters the
voltage as a term that fades with the time constant of the supply. Here the balance is kept as a state, with
the recovery that makes it fade.

## Test bench

`test/pem_fuel_cell_test_run.m` drives the block with a current source (parameters of the example) and checks
three cases against `pem_fuel_cell_curve` and against the closed forms above:

| Case | Current | Checks |
|---|---|---|
| polarization | 0 to 650 A in 325 s | steady state at the start; voltage on the curve within 0.1 V from 20 to 500 A and within 1 V up to 650 A, past the limiting current |
| step | 100 to 300 A in 20 µs | ohmic step `Rohm0·Δi` = 16 V at once; loss behind the double layer still at its old value after the edge and at the new one 5 ms later; dips of 0.148 bar (hydrogen) and 0.068 bar (oxygen); 1.5 s later voltage, pressures, hydrogen and heat at their steady-state values |
| reverse | 0 to −5 A | the run goes through; the voltage settles on the curve at −5 A, about 200 V above no load |

Below 20 A the ramp of the first case is faster than the double layer of an unloaded stack (0.75 s), so the
comparison starts there. In the step the voltage goes from 308.6 V to 292.4 V at the edge, to about 273 V
within 5 ms, down to 264.8 V after 0.1 s (the oxygen dip) and back to 273.3 V.

Results with MATLAB R2026b (Simscape 26.2), 2026-12-24: the three cases pass, 17 checks of 17, with no solver
warning; the function takes about 30 s with the construction of the bench.

| Quantity | Equations | Simscape |
|---|---|---|
| polarization: largest distance from the curve, 20 to 500 A | about 0.05 V | 0.047 V |
| polarization: the same up to 650 A | about 0.34 V | 0.340 V |
| step: voltage before the step | 308.63 V | 308.63 V |
| step: just after the edge | 292.4 V | 292.36 V |
| step: 5 ms later | 272.9 V | 272.94 V |
| step: lowest voltage | 264.8 V after 0.10 s | 264.76 V after 0.099 s |
| step: at the end | 273.33 V | 273.33 V |
| step: dip of the hydrogen pressure | 0.1479 bar | 0.1479 bar |
| step: dip of the oxygen pressure | 0.0680 bar | 0.0680 bar |
| reverse: no load | 391.23 V | 391.23 V |
| reverse: at −5 A | 595.45 V | 595.45 V |

"Equations" are the same equations integrated outside Simscape. The distance from the curve in the first case
is the ramp itself (2 A/s), which the gas supply and the double layer follow with their delays. With a
constant 300 A from time zero the run starts at 273.33 V, 1.5 bar and 0.3 bar and stays there: the start is
at steady state.

## Changing the block

- Parameters or outputs of the component: edit `pemfc_stack.ssc`, the list of names in
  `update_pem_fuel_cell.m`, `pem_fuel_cell_m_index.m` and, for the steady state, `pem_fuel_cell_curve.m` with
  `private/pem_fuel_cell_constants.m`.
- Then, with the library on the path:

  ```matlab
  cd library/foundation/electrochemical
  ssc_build pemfc_stack
  cd ../../masked_models/pem_fuel_cell
  update_pem_fuel_cell
  pem_fuel_cell_test_run
  ```

  and commit `pemfc_stack_lib.slx`, `pem_fuel_cell.slx` and `test/test_pem_fuel_cell.slx`.

## References

1. M. H. Nehrir, C. Wang, *Modeling and Control of Fuel Cells: Distributed Generation Applications*, IEEE
   Press / Wiley, 2009.
2. J. Larminie, A. Dicks, *Fuel Cell Systems Explained*, 2nd ed., Wiley, 2003.
3. R. O'Hayre, S.-W. Cha, W. Colella, F. B. Prinz, *Fuel Cell Fundamentals*, 3rd ed., Wiley, 2016.
4. J. T. Pukrushpan, A. G. Stefanopoulou, H. Peng, *Control of Fuel Cell Power Systems*, Springer, 2004.
