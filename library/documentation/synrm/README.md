# The synchronous reluctance motor (SynRM)

*The synchronous reluctance motor (SynRM): principle, induced voltage and control compared with the
PMSM* (technical note, Rev. 00, December 2026, 9 pages), in simple English.

- How a rotor made only of laminations and air barriers gives torque without magnets, and why it is the
  reluctance torque that a PMSM with interior magnets already has.
- The induced voltage: none without current; with current a sine wave with the harmonics of the slots and
  of the barriers on top, as in a PMSM.
- The control: the vector control of the PMSM with different current references (MTPA with saturation),
  inductances that change with the current, and a minimum current to estimate the position without a sensor.
- The price: a power factor of about 0.7, so more current from the inverter; comparison with the induction
  motor, the PMSM and the SynRM with ferrites.

The block [`syn_rm_uvw`](../../foundation/electrical_machines/+syn_rm_uvw) of this library is the model of
this motor in the three phases; its default values are the measured motor of the note (6.7 kW, 4 poles).

The master copy, with the Italian version, is `research/electrical_machines/synrm/` of
[repositories-documentation](https://github.com/pwr-control/repositories-documentation); this copy, with
the same sources, sits next to the block.

| File | Content |
|---|---|
| `synrm.tex`, `synrm.pdf`, `synrm_references.tex` | source, compiled note, references |
| `figures/` | figures in TikZ, with the data and the numbers of the text written by the scripts |
| `py/synrm_measured.py` | the measured 6.7 kW motor: flux linkages, torque, MTPA angle, power factor |
| `py/synrm_fem.py` | the example motor in 2-D finite elements: field, flux linkages, torque, induced voltage |

Build: `pdflatex synrm.tex` three times from this folder (the template is reached as
`../../AAA_template_latex_settings/`). Regenerate the numbers with `python3 py/synrm_measured.py` (numpy,
scipy; a few seconds) and `python3 py/synrm_fem.py` (numpy, scipy, gmsh, matplotlib; about one minute
with four processes).
