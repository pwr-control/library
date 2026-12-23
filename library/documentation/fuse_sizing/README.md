# How to size a fuse for semiconductors, and guide to the Simscape block `fuse`

*How to size a fuse for semiconductors. Seven steps by hand, and the Simscape block `fuse`*
(tutorial and user guide, Rev. 00, December 2026, 23 pages), in simple English. One example from
the first step to the last: a 690 V, 1000 A thyristor rectifier with one fuse in each line.

- The first part explains what a fuse does in a short circuit and what its datasheet says, and
  chooses the fuse by hand in seven steps: voltage, load current, overload, short-circuit current,
  I²t of the datasheet, melting and arc in the real circuit, last checks. The fuses are a family of
  eight ratings with invented data, with the shape and the size of those of real fuses. They are
  there to learn the method: for a real project take the numbers from the datasheets.
- The second part explains the block [`fuse.fuse`](../../foundation/semiconductors/+fuse): its
  states and its equations, how `fuse_fit` finds the parameters from the datasheet, the output `M`,
  the solver, the same example in Simscape, things to try, what the block does not do and the
  common mistakes in the sizing.

The master copy is `repos_doc/fuse_sizing/` of
[repositories-documentation](https://github.com/pwr-control/repositories-documentation); this
copy, with the same sources, sits next to the block it describes.

| File | Content |
|---|---|
| `fuse_sizing.tex`, `fuse_sizing.pdf` | source and compiled guide |
| `matlab/fuse_example.m` | the example: finds the parameters of the block, builds the model in memory, runs it and compares it with the calculation by hand |
| `matlab/fuse_example_output.txt`, `matlab/waveforms.txt`, `matlab/runs.txt` | what the example printed and calculated in MATLAB R2026b: text, waveforms of the largest short circuit, runs of Tables 8 and 9 |
| `py/fuse_sizing.py`, `py/results.txt` | the sizing by hand, the block solved in Python, the checks of both against the runs in Simscape; its results |
| `values.tex`, `figures/` | numbers of the text and figures, written by the Python script |

Run the example: with `library/foundation/semiconductors` on the MATLAB path, type `fuse_example`
from the folder `matlab`.

Build: `pdflatex fuse_sizing.tex` three times from this folder (the template is reached as
`../../AAA_template_latex_settings/`). Regenerate the numbers and the figures with
`python3 py/fuse_sizing.py` (Python 3 with numpy, scipy and matplotlib, about half a minute).
