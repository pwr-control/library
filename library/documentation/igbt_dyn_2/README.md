# A behavioural IGBT for switching transients: the charge-based Simscape block `igbt_dyn_2`

*A behavioural IGBT for switching transients. The charge-based Simscape block `igbt_dyn_2`: model,
parameters from a datasheet, checks* (technical note, Rev. 00, December 2026). The second version
of [`igbt_dyn`](../igbt_dyn), with the same idea: few parameters read from a datasheet and
continuous laws only, without events. Three things change. The three capacitances are written
with two states, the charge of the gate and the charge of the collector, so that the model has no
constraint between its states (the emitter can float on an inductance) and the charge is conserved
at any step, also with the fixed-step local solver. The conduction current is exactly zero at
zero voltage and has the sign of the voltage, behind a knee voltage that gives the saturation
voltage of the datasheet. The parameters are checked with the datasheet definitions of the
switching times and energies (IEC 60747-9).

The note has the laws of the block, the procedure to get the parameters from a datasheet with the
Mitsubishi CM1000HG-130XA (6.5 kV, 1000 A, 25 °C) as the example, the block in the double pulse
test against the datasheet (with a wiring drawing and a table of the blocks, to draw the test
model by hand), the solver settings (variable step, local solver with a fixed step, iterations of
the fixed cost), the checks and the limits. The component is
[`igbt_dyn_2.igbt_dyn_2`](../../foundation/semiconductors/+igbt_dyn_2); `igbt_dyn` stays in the
library as it is.

| File | Content |
|---|---|
| `igbt_dyn_2.tex`, `igbt_dyn_2.pdf` | source and compiled note |
| `ssc/igbt_dyn_2.ssc` | copy of the component described by the note |
| `py/check_igbt_dyn_2.py` | copy of the check script: reads the laws from the `.ssc` file, integrates the double pulse test of the datasheet, compares with the datasheet and writes the numbers and the figure data of the note |
| `matlab/simscape_tables.m`, `matlab/simscape_tables_output.txt` | the twelve runs of the test of the block in Simscape that the note quotes, and the printed output of the run made for the note (MATLAB R2026b) |
| `matlab/first_version_dpt.m`, `matlab/first_version_dpt_output.txt` | `igbt_dyn` and `igbt_dyn_2` in the same double pulse test, with the variable step and with the local solver, and the printed output of the run made for the note |
| `figures/values.tex`, `figures/*.dat` (but `simscape_*.dat`) | numbers of the text and data of the figures (pgfplots tables), written by the check script |
| `figures/simscape_values.tex`, `figures/simscape_*.dat` | numbers and samples of the Simscape runs, written by `simscape_tables.m` |
| `figures/first_version_values.tex` | numbers of the comparison with the first version, written by `first_version_dpt.m` |

Build: `pdflatex igbt_dyn_2.tex` three times from this folder (the template is reached as
`../../AAA_template_latex_settings/`). The figures are in grey levels with marks, for a
black-and-white print.

Every number of the note is read from the three `figures/*values.tex` files. To write them again,
from this folder:

```
python3 ../../foundation/semiconductors/+igbt_dyn_2/check_igbt_dyn_2.py --figures figures
```

(Python 3 with numpy, about two minutes), and in MATLAB with Simscape, with
`library/foundation/semiconductors` on the path and the libraries built, from the folder `matlab`:

```matlab
simscape_tables                    % figures/simscape_values.tex, figures/simscape_*.dat
first_version_dpt('../figures')    % figures/first_version_values.tex
```

(about three minutes each). The copy of the script also runs on the copy of the component,
`python3 py/check_igbt_dyn_2.py ssc`: the parts that need the MATLAB test and the built library,
which are not next to that copy, are then skipped.

The component, its check script with the output of its last run (`check_igbt_dyn_2_output.txt`)
and the MATLAB test `test_igbt_dyn_2.m` live in `library/foundation/semiconductors/+igbt_dyn_2`;
the copies in `ssc/` and `py/` are the versions that the note describes.
