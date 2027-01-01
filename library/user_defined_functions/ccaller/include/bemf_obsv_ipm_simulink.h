/*
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2027 Davide Bagnara
 */

#ifndef _BEMF_OBSV_IPM_SIMULINK_
#define _BEMF_OBSV_IPM_SIMULINK_

typedef struct bemf_obsv_ipm_output_s {
	float					omega_pu_hat;				/* omega pu hat */
	float					omega_pu_hat_flt;			/* omega pu hat filtered */
	float					theta_hat;					/* theta hat */
	float					psi_r_alpha_hat;			/* active flux alpha hat: psi_m + (ld - lq)*i_d along the magnets */
	float					psi_r_beta_hat;				/* active flux beta hat */
	float					i_d_hat;					/* current in the estimated frame without the injection, for the current control */
	float					i_q_hat;					/*  */
	float					u_d_hf;						/* voltage to add to the d reference, in the unit of u_alpha */
	float					i_q_start;					/* start_state 0, 1, 2: reference of the current zero along d, i_q_start along q */
	float					start_state;				/* 3: angle known, speed or torque control */
	float					dtheta_hf;					/* error of the angle from the injection [rad] */
	float					bemf_weight;				/* 1: angle from the flux, 0: from the injection */
} bemf_obsv_ipm_output_t;
#define BEMF_OBSV_IPM_OUTPUT bemf_obsv_ipm_output_t

extern BEMF_OBSV_IPM state_obsv_ipm;
extern unsigned int state_obsv_ipm_initialized;

BEMF_OBSV_IPM_OUTPUT bemf_obsv_ipm_process_simulink(unsigned char reset, const float u_alpha, const float u_beta, 
		const float i_alpha, const float i_beta, const float u_dc, const float ts, 
		const float bemf_obsv_fb_p_1, const float bemf_obsv_p_1, const float bemf_obsv_fb_p_2, 
		const float bemf_obsv_p_2, const float motorc_omega_bez, const float motorc_m_scale, 
		const float motorc_rs_norm, const float motorc_ld_norm, const float motorc_lq_norm, const float motorc_psi_m_norm, 
		const float bemf_obsv_kalman_omega, const float bemf_obsv_kalman_theta, const float phase_compensation_omega, 
		const float fb_compensation, const float omega_flt_fcut, const float hf_voltage, const float hf_frequency, 
		const float hf_pll_omega, const float omega_hf_1, const float omega_hf_2, const float i_q_push);
#endif
