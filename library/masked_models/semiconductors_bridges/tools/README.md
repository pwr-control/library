# tools — generator of the test model of the bridges

Python 3 scripts (standard library only, no MATLAB) that write the test model
`../test/test_semiconductors_bridges.slx` as an `.slx` package. The 27 bridge libraries are no
longer written here: since December 2026 they are built in MATLAB by
[`../update_semiconductors_bridges.m`](../update_semiconductors_bridges.m) (Simscape language
component + MATLAB Function per block).

| Script                    | Role                                                                                                   |
|---------------------------|--------------------------------------------------------------------------------------------------------|
| `slxlib.py`               | minimal `.slx` writer: block diagram, systems, lines, masks, relationships, content types, metadata, the binary `mxarray` parts (byte copies of files saved by Simulink R2026a) |
| `sscblocks.py`            | Simscape Foundation blocks of the test cells (dc sources, resistor, inductor, sensors) with the parameter names, units and port ids written by Simulink |
| `bridge_tables.py`        | names of the 27 bridges (topologies, levels two-level / T-type / NPC, families) and of their mask parameters, as built by `update_semiconductors_bridges.m` |
| `generate_test_model.py`  | writes `../test/test_semiconductors_bridges.slx`                                                       |
| `check_slx.py`            | structural checks of the generated file (XML, SIDs, port ranges, one line per port, mxarray parts)     |

```bash
cd library/masked_models/semiconductors_bridges
python3 tools/generate_test_model.py         # -> test/test_semiconductors_bridges.slx
python3 tools/check_slx.py test/test_semiconductors_bridges.slx
```

The test cells link the bridges by library and block name and set their mask parameters by name,
so the test model does not depend on what is inside the blocks. If a mask parameter of a bridge
is renamed in `update_semiconductors_bridges.m`, rename it in `bridge_tables.py` too and
regenerate. Simulink rewrites the file in its own canonical form when it is saved from the
editor (the committed model is such a file), which is fine; `check_slx.py` is meant for the
generated file only.
