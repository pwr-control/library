# Active power decoupling of a single-phase AFE

*Active power decoupling of a single-phase AFE: the three-level ripple port and its control in the model
`single_phase_afe`* (technical note, Rev. 01, December 2026, 36 pages). It describes the model
`foundations_of_power_electronics/single_phase_afe_with_active_power_decoupling` of
[modelization-and-control](https://github.com/pwr-control/modelization-and-control) as it is on `dev` in
December 2026 (commit 3bec8f9), in simple English:

- why the power of a single-phase converter pulsates at twice the grid frequency and the energy that moves (P/ω);
- the power stage part by part: ideal grid with the impedance of a 1 MVA transformer, LCL filter, AFE full bridge
  working as an inverter, DC link and DC source, the ripple port with two T-type legs, two inductors and a split
  buffer of 2 x 7.2 mF at 1500 V, the neutral-point current of the two legs, the sizing;
- every control loop with its own small drawing: measurement chain, the library blocks `pi_ctrl` and
  `dq_vector_pi`, PLL (angle of u_ab), DC-link voltage loop, grid current loop, AFE modulator, the ripple loop step
  by step (double-integrator observer of the DC-link voltage, C source `linear_double_integrator_observer.c` of
  this library; phase-shift filter, `phase_shift_flt.c`; rotation at 2θ; vector PI; output through the β axis,
  which compensates the 90° of the DC-link capacitor), buffer voltage and current loops, neutral-point balancing
  (variants 1 and 0), three-level modulator `single_phase_three_levels_PWM_modulator` with m12 = [m_b; c];
- results of five runs of the switching model: DC-link 100 Hz ripple 152 V → 6 V, THD of the grid current
  12.5 % → 1.5 %, start-up peaks, neutral point with both balancing variants;
- check of the loops (Bode plots, margins), formulas and averaged model against the switching model, 12 open points.

The master copy is `repos_doc/single_phase_afe_power_decoupling/` of
[repositories-documentation](https://github.com/pwr-control/repositories-documentation); this copy sits next to the
library blocks and C sources it describes. The MATLAB scripts that made the runs (`sim/doc_run.m`,
`sim/np_log_port.m`) are only in the master copy, because this folder is on the MATLAB path.

| File | Content |
|---|---|
| `single_phase_afe_power_decoupling.tex`, `single_phase_afe_power_decoupling.pdf` | source and compiled note |
| `tikz/` | the 23 drawings of the note, one file each, and `styles.tex` |
| `single_phase_afe_design_check.py` | formulas, loops, averaged simulation; theory figures and `figures/single_phase_afe_design_check.txt` |
| `single_phase_afe_switching_results.py` | figures and numbers of the switching runs (`python3 single_phase_afe_switching_results.py <folder of res_<case>.mat>`) |
| `figures/` | the figures of the note (PDF) and the numbers printed by the two scripts (txt) |

Build: `pdflatex single_phase_afe_power_decoupling.tex` three times from this folder (the template is reached as
`../../AAA_template_latex_settings/`). Python 3 with numpy, scipy and matplotlib.
