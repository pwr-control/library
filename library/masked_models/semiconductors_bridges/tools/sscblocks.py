#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
sscblocks - the Simscape Foundation blocks of the test model of semiconductors_bridges (dc
sources, R-L load, sensors), as thin wrappers around slxlib.System.ssc(). The parameter names,
units and port ids are the ones Simulink R2026a writes for the same library blocks. The bridges
themselves are built in MATLAB by update_semiconductors_bridges.m.
"""

IV = [("i", "off", "None", "0", "A"), ("v", "off", "None", "0", "V")]


# --------------------------------------------------------------------------- electrical
def resistor(s, name, pos, r, **kw):
    return s.ssc(name, "fl_lib/Electrical/Electrical Elements/Resistor",
                 "foundation.electrical.elements.resistor", "resistor",
                 [("R", r, "Ohm")], [("lconn", 1, "p"), ("rconn", 1, "n")], pos,
                 variables=IV, **kw)


def inductor(s, name, pos, l, r="0", **kw):
    return s.ssc(name, "fl_lib/Electrical/Electrical Elements/Inductor",
                 "foundation.electrical.elements.inductor", "inductor",
                 [("l", l, "H"), ("r", r, "Ohm"), ("g", "0", "1/Ohm")],
                 [("lconn", 1, "p"), ("rconn", 1, "n")], pos,
                 variables=IV + [("i_L", "off", "High", "0", "A")], **kw)


def dc_voltage(s, name, pos, v0, **kw):
    """DC voltage source: + p (lconn1), - n (rconn1)."""
    return s.ssc(name, "fl_lib/Electrical/Electrical Sources/DC Voltage Source",
                 "foundation.electrical.sources.dc_voltage", "dc_voltage",
                 [("v0", v0, "V")], [("lconn", 1, "p"), ("rconn", 1, "n")], pos,
                 variables=IV, **kw)


def electrical_reference(s, name, pos, **kw):
    return s.ssc(name, "fl_lib/Electrical/Electrical Elements/Electrical Reference",
                 "foundation.electrical.elements.reference", "reference", [],
                 [("lconn", 1, "V")], pos, **kw)


def current_sensor(s, name, pos, **kw):
    """p (lconn1) -> n (rconn2), measurement I (rconn1) positive from p to n."""
    return s.ssc(name, "fl_lib/Electrical/Electrical Sensors/Current Sensor",
                 "foundation.electrical.sensors.current", "current", [],
                 [("lconn", 1, "p"), ("rconn", 1, "I"), ("rconn", 2, "n")], pos, **kw)


def voltage_sensor(s, name, pos, **kw):
    """V (rconn1) = v(p) - v(n), p = lconn1, n = rconn2."""
    return s.ssc(name, "fl_lib/Electrical/Electrical Sensors/Voltage Sensor",
                 "foundation.electrical.sensors.voltage", "voltage", [],
                 [("lconn", 1, "p"), ("rconn", 1, "V"), ("rconn", 2, "n")], pos, **kw)
