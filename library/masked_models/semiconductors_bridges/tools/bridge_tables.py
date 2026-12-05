# SPDX-License-Identifier: MIT
"""
bridge_tables - the names generate_test_model.py needs about the 18 bridges: topologies, device
families and the mask parameters of each family, in the order of the masks.

The bridges themselves (Simscape language components and masked libraries) are built in MATLAB by
../update_semiconductors_bridges.m, which holds the full mask tables (prompts, defaults, groups,
component parameters): keep the names below in step with it.
"""

TOPOLOGIES = {
    "half_bridge": dict(legs=1),
    "full_bridge": dict(legs=2),
    "three_phase_bridge": dict(legs=3),
}

# family -> mask parameters, in mask order (order of the families = columns of the test model)
FAMILIES = {
    "ideal_switch": ["Rds_on", "Vdon_diode", "Rdon_diode", "Csnubber", "Rsnubber", "Vth"],
    "igbt_simple_2th": [
        "vce_sat_m", "rce_on_m", "v_gamma_m", "rd_on_m", "Gce_off_m", "Vth_gate_m",
        "Vth_gate_hyst_m", "Eon_m", "Eoff_m", "Err_m", "Ic_ref_m", "Vdc_ref_m", "Vblock_Errf_m",
        "time_constant_edge_m", "time_constant_ploss_m", "Csnubber_m", "Rsnubber_m",
        "rth_switch_JH_m", "rth_switch_HA_m", "rth_diode_JH_m", "rth_diode_HA_m",
        "JunctionTermalMass_m", "Tambient_m", "mass_heatsink_m", "specific_heat_m"],
    "mos_simple_2th": [
        "rds_on_m", "alpha_R_m", "Tj_ref_m", "Roff_m", "v_gamma_m", "rd_on_m", "two_die_m",
        "G_th_m", "Eon_m", "Eoff_m", "Err_m", "Ic_ref_m", "Vdc_ref_m", "ki_m", "kv_m",
        "Vth_off_m", "Vth_on_m", "V_sm_m", "time_constant_edge_m", "tau_v_m",
        "time_constant_ploss_m", "i_eps_m", "Csnubber_m", "Rsnubber_m",
        "rth_switch_JH_m", "rth_switch_HA_m", "rth_diode_JH_m", "rth_diode_HA_m",
        "JunctionTermalMass_m", "Tambient_m", "mass_heatsink_m", "specific_heat_m"],
}


def block_name(topology, ttype, family):
    """Library and block name of a bridge, e.g. full_bridge_three_level_ttype_mos_simple_2th."""
    return f"{topology}_{'three_level_ttype' if ttype else 'two_level'}_{family}"
