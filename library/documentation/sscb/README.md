# Solid-state circuit breaker: literature and the functional Simscape model `sscb.sscb`

> **This note describes the first version of the component** (flat clamp at `k_cl`·`Vnom`, failure
> modes with arc and short circuit; copies in `ssc/` and `py/`). The component in
> `foundation/semiconductors/+sscb` was replaced in December 2026 by a different model: a switch
> with the V-I curve of its MOV, whose failure is the MOV that opens, on a two-source test bench.
> The part on the literature (sections 1 and 2) still holds; the rest is to be rewritten with the
> new bench and its protections.

*Solid-state circuit breaker: opening, clamp voltage and failure in the literature, and the
functional Simscape model `sscb.sscb`* (technical note, Rev. 00, December 2026). What the
literature says about the three things that matter for the circuit around a solid-state breaker:
the voltage of the opening (a clamp between 1.5 and 2.5 times the nominal voltage), the energy
that the clamp absorbs (the energy of the inductance times k/(k − 1)) and the way the breaker
fails when the energy is too much (most often to a short circuit, but an open circuit cannot be
excluded). Then the component [`sscb.sscb`](../../foundation/semiconductors/+sscb): a breaker
entered with nominal voltage and nominal opening energy, with a flat clamp at `k_cl`·`Vnom`, a
failure threshold on the absorbed energy and selectable failure modes (arc and open circuit,
short circuit, short circuit and then open), and its use for the worst case of the circuit
around it on the 3 kV / 3600 A bench.

| File | Content |
|---|---|
| `sscb.tex`, `sscb.pdf` | source and compiled note |
| `ssc/sscb.ssc` | copy of the component described by the note |
| `py/check_sscb.py` | copy of the check script: reads the equations from the `.ssc` file, checks them against closed forms and writes the figure data |
| `figures/*.dat` | data of the figures (pgfplots tables): the nominal opening, the failures, the sharing of the energy against `dvdt_arc`, the clamp factor, the sweep of the source voltage |

Build: `pdflatex sscb.tex` three times from this folder (the template is reached as
`../../AAA_template_latex_settings/`). Regenerate the data files with
`python3 py/check_sscb.py ssc/sscb.ssc --figures figures` from this folder (Python 3 with numpy,
about ten seconds).

The component, its check script and the MATLAB test `test_sscb.m` live in
`library/foundation/semiconductors/+sscb`; the copies in `ssc/` and `py/` are the versions that
the note describes.
