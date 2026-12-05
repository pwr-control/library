# SPDX-License-Identifier: MIT
"""
bridge_tables - the names generate_test_model.py needs about the 27 bridges: topologies, levels,
device families and the mask parameters of each family, in the order of the masks.

The bridges themselves (Simscape language components and masked libraries) are built in MATLAB by
../update_semiconductors_bridges.m, which holds the full mask tables (prompts, defaults, groups,
component parameters): keep the names below in step with it.
"""

TOPOLOGIES = {
    "half_bridge": dict(legs=1),
    "full_bridge": dict(legs=2),
    "three_phase_bridge": dict(legs=3),
}

# level -> dc terminals of the block (left side): udc(+), [np], udc(-)
LEVELS = {
    "two_level": dict(n_dc=2),
    "three_level_ttype": dict(n_dc=3),
    "three_level_npc": dict(n_dc=3),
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

# family -> mask parameters of the group "Clamp diodes" of the NPC bridges (after those above)
CLAMP_PARAMETERS = {
    "ideal_switch": [],
    "igbt_simple_2th": ["v_gamma_clamp_m", "rd_on_clamp_m", "Err_clamp_m", "rth_clamp_JH_m", "rth_clamp_HA_m"],
    "mos_simple_2th": ["v_gamma_clamp_m", "rd_on_clamp_m", "Err_clamp_m", "rth_clamp_JH_m", "rth_clamp_HA_m"],
}


def block_name(topology, level, family):
    """Library and block name of a bridge, e.g. full_bridge_three_level_npc_mos_simple_2th."""
    assert topology in TOPOLOGIES and level in LEVELS and family in FAMILIES
    return f"{topology}_{level}_{family}"


def mask_parameters(level, family):
    """Mask parameters of a bridge, in mask order."""
    extra = CLAMP_PARAMETERS[family] if level == "three_level_npc" else []
    return FAMILIES[family] + extra
