/*
Copyright (c) 2027 Davide Bagnara

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
*/

#include <bemf_obsv_ipm.h>
#include <bemf_obsv_ipm_simulink.h>

BEMF_OBSV_IPM state_obsv_ipm = {0.0F};
unsigned int state_obsv_ipm_initialized = 0;

// ------------------------------------------------------------------------------
BEMF_OBSV_IPM_OUTPUT bemf_obsv_ipm_process_simulink(unsigned char reset, const float u_alpha, const float u_beta, 
		const float i_alpha, const float i_beta, const float u_dc, const float ts, 
		const float bemf_obsv_fb_p_1, const float bemf_obsv_p_1, const float bemf_obsv_fb_p_2, 
		const float bemf_obsv_p_2, const float motorc_omega_bez, const float motorc_m_scale, 
		const float motorc_rs_norm, const float motorc_ld_norm, const float motorc_lq_norm, const float motorc_psi_m_norm, 
		const float bemf_obsv_kalman_omega, const float bemf_obsv_kalman_theta, const float phase_compensation_omega, 
		const float fb_compensation, const float omega_flt_fcut, const float hf_voltage, const float hf_frequency, 
		const float hf_pll_omega, const float omega_hf_1, const float omega_hf_2, const float i_q_push
)
{

	/* reset reloads the parameters too, so a new simulation does not keep the previous ones */
	if (!state_obsv_ipm_initialized || reset) {
	    bemf_obsv_ipm_init(&state_obsv_ipm, bemf_obsv_fb_p_1, bemf_obsv_p_1, bemf_obsv_fb_p_2, bemf_obsv_p_2, motorc_omega_bez, motorc_m_scale, 
		motorc_rs_norm, motorc_ld_norm, motorc_lq_norm, motorc_psi_m_norm, bemf_obsv_kalman_omega, bemf_obsv_kalman_theta, 
		phase_compensation_omega, fb_compensation, omega_flt_fcut, hf_voltage, hf_frequency, hf_pll_omega, omega_hf_1, omega_hf_2, i_q_push);
		state_obsv_ipm_initialized = 1;
	}

	bemf_obsv_ipm_ts(&state_obsv_ipm, ts);

	const float output_value = bemf_obsv_ipm_process(&state_obsv_ipm, u_alpha, u_beta, i_alpha, i_beta, u_dc);
	const float omega_pu_hat = output_value;

	const BEMF_OBSV_IPM_OUTPUT bemf_obsv_ipm_output = {
		.omega_pu_hat = omega_pu_hat,
		.omega_pu_hat_flt = state_obsv_ipm.omega_hat_flt,
		.theta_hat = state_obsv_ipm.theta_hat,
		.psi_r_alpha_hat = state_obsv_ipm.psi_r_alpha_hat,
		.psi_r_beta_hat = state_obsv_ipm.psi_r_beta_hat,
		.i_d_hat = state_obsv_ipm.i_d_hat,
		.i_q_hat = state_obsv_ipm.i_q_hat,
		.u_d_hf = state_obsv_ipm.u_d_hf,
		.i_q_start = state_obsv_ipm.i_q_start,
		.start_state = (float)state_obsv_ipm.start_state,
		.dtheta_hf = state_obsv_ipm.dtheta_hf,
		.bemf_weight = state_obsv_ipm.bemf_weight
	};
	return bemf_obsv_ipm_output;
}
