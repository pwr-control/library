/*
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2027 Davide Bagnara
 */

#ifndef _BEMF_OBSV_IPM_
#define _BEMF_OBSV_IPM_

/*
 * bemf_obsv for a machine with ld != lq, with a high-frequency voltage for the start from standstill. With ld = lq and
 * without injection it gives the same numbers as bemf_obsv. Per unit, frame of the stator, theta: estimated angle.
 *
 * Flux. The part left after lq*i, the active flux, is along the magnets with any current:
 *     psi_r = psi_s - lq*i,   amplitude psi_a = psi_m + (ld - lq)*i_d
 *     d(psi_s)/dt = u - rs*i - p*psi_s + fb_p*(psi_a*exp(j*theta) - psi_r + j*k*e*exp(j*theta))
 *     e = psi_a - (part of psi_r along theta),   k = (lq - ld)*i_q/psi_a
 * The term with k is zero with ld = lq. Without it the motor with load is unstable below fb_p*k of speed.
 * At constant speed fb_p and p turn the flux back by u_fb/(omega*psi_a), with u_fb the sum of their two terms along the magnets: this
 * is how an error of psi_m, rs or of the inverter reaches the angle. fb_compensation = 1 gives this angle back, 0 leaves all as in
 * bemf_obsv, where p alone moves the angle by about p/omega. With the injection and with fb_compensation = 1 use p = 0.
 *
 * Injection (hf_voltage > 0). A voltage along the estimated d axis at hf_frequency. Its current has a part along q if the angle is
 * wrong; the ratio of the two parts gives the error, without the amplitude and the delay of the voltage. The error goes to the same
 * PLL: alone below omega_hf_1, together with the error of the flux up to omega_hf_2, where the flux remains alone. A period has a
 * whole number of samples, a multiple of 4: the filters follow from it, so with another ts only ts and hf_frequency change.
 *
 * Start (only with injection). First the back-EMF alone, with no current: if the rotor is turning faster than omega_hf_2 it gives speed
 * and angle, without the constant error that dead time and sensors add to it. In the meantime theta_hat and omega_hat are not those of
 * the rotor: the whole back-EMF is along their q axis, and the regulators can keep the current at zero from the first samples.
 * If the rotor is slower, the injection finds the axis of the magnets, but north and south look the same to it: the function asks for
 * the current i_q_start, the rotor moves, and the back-EMF against the speed gives the flux of the magnets with its sign.
 */

#include <math.h>
#include <math_f.h>

#define BEMF_OBSV_IPM_UPDATE_TH			0.5f	/* speed of the change of gains, as in bemf_obsv */
#define BEMF_OBSV_IPM_UPDATE_HY			0.25f
#define BEMF_OBSV_IPM_FB_OMEGA			0.05f	/* speed below which fb_compensation fades out [pu]; 0.7*fb_p*|k| if it is larger */
#define BEMF_OBSV_IPM_FB_LIMIT			0.25f	/* largest angle of fb_compensation [rad] */
#define BEMF_OBSV_IPM_HF_SAMPLES_MIN	8		/* samples in a period of the injection, multiples of 4 */
#define BEMF_OBSV_IPM_HF_SAMPLES_MAX	64
#define BEMF_OBSV_IPM_HF_FADE			10.0f	/* periods of the injection to switch it on and off */
#define BEMF_OBSV_IPM_HF_LIMIT			0.5f	/* largest error of the angle from the injection [rad] */
#define BEMF_OBSV_IPM_LISTEN_ANGLE		4.0f	/* time to see if the rotor is turning: angle that it makes at omega_hf_2 [rad] */
#define BEMF_OBSV_IPM_LISTEN_OMEGA		0.1f	/* smallest speed seen from the back-EMF alone, if omega_hf_2 is lower [pu] */
#define BEMF_OBSV_IPM_LISTEN_FILTER		4.0f	/* bandwidth of the filter on the back-EMF in that time [pu] */
#define BEMF_OBSV_IPM_FIND_TIME			12.0f	/* time to find the axis, times hf_pll_omega */
#define BEMF_OBSV_IPM_TRAVEL			0.5f	/* angle that the rotor must turn to tell north from south [rad, electrical] */
#define BEMF_OBSV_IPM_OMEGA_MIN			0.01f	/* change of speed below which the back-EMF tells nothing [pu] */
#define BEMF_OBSV_IPM_MEAN				0.025f	/* weight of the mean back-EMF, that has the errors of rs and of the inverter */

/* start_state. Before RUN: reference of the current zero along d and i_q_start along q */
#define BEMF_OBSV_IPM_LISTEN			0		/* is the rotor turning? */
#define BEMF_OBSV_IPM_FIND				1		/* the injection finds the axis of the magnets */
#define BEMF_OBSV_IPM_PUSH				2		/* north or south */
#define BEMF_OBSV_IPM_RUN				3		/* angle known: speed or torque control */

/* sum over the last period */
typedef struct bemf_obsv_ipm_sum_s {
	float			last;							/* samples of the period before, not yet replaced */
	float			now;							/* samples of this period */
} bemf_obsv_ipm_sum_t;

typedef struct bemf_obsv_ipm_s {
	float			ts;		    					/* sampling time */
	float			psi_s_alpha_hat;		    	/* flux of the stator */
	float			psi_r_alpha_hat;		    	/* active flux */
	float			psi_r_alpha_hat_hat;		    /*  */
	float			psi_lq_alpha_hat;		    	/* lq*i */
	float			psi_s_beta_hat;		    		/*  */
	float			psi_r_beta_hat;		    		/*  */
	float			psi_r_beta_hat_hat;	    		/*  */
	float			psi_lq_beta_hat;		    	/*  */
	float			theta_hat;		    			/*  */
	float			omega_hat;		    			/*  */
	float			omega_hat_flt;		    		/*  */
	float			bemf_obsv_fb_p_1;		    	/* gains below and above the speed UPDATE_TH -+ UPDATE_HY */
	float			bemf_obsv_p_1;		    		/*  */
	float			bemf_obsv_fb_p_2;		    	/*  */
	float			bemf_obsv_p_2;		    		/*  */
	float			motorc_omega_bez;		    	/*  */
	float			motorc_omega_bez_i;		    	/*  */
	float			motorc_m_scale;		    		/*  */
	float			motorc_rs_norm;		    		/*  */
	float			motorc_ld_norm;		    		/*  */
	float			motorc_lq_norm;		    		/*  */
	float			motorc_psi_m_norm;		    	/*  */
	float			bemf_obsv_kalman_omega;			/*  */
	float			bemf_obsv_kalman_theta;			/*  */
	float			phase_compensation_omega;		/*  */
	float			fb_compensation;				/* 0: none, as bemf_obsv, 1: full */
	float			omega_flt_fcut;					/*  */
	float			omega_flt_g0;					/*  */
	float			omega_flt_g1;					/*  */
	/* injection */
	float			hf_voltage;						/* amplitude [pu], 0: no injection */
	float			hf_frequency;					/* [Hz], between 1/(64*ts) and 1/(8*ts) */
	float			hf_pll_omega;					/* natural frequency of the PLL on the injection, damping 1 [rad/s] */
	float			omega_hf_1;						/* injection alone below this speed [pu] */
	float			omega_hf_2;						/* flux alone above this speed [pu] */
	float			hf_kalman_omega;				/* gains of the PLL */
	float			hf_kalman_theta;				/*  */
	float			hf_gain;						/* from the ratio of the currents to the angle */
	float			hf_floor;						/* smallest square of the current along d in the ratio */
	float			hf_level;						/* 0: off, 1: on */
	float			hf_level_step;					/* in a sample */
	float			hf_sign;						/* of the voltage along the estimated d axis */
	int				hf_samples;						/* in a period */
	int				hf_n;							/* sample in the period */
	float			hf_cos[BEMF_OBSV_IPM_HF_SAMPLES_MAX];
	float			hf_i_alpha[BEMF_OBSV_IPM_HF_SAMPLES_MAX];	/* last period: current */
	float			hf_i_beta[BEMF_OBSV_IPM_HF_SAMPLES_MAX];
	float			hf_r_d[BEMF_OBSV_IPM_HF_SAMPLES_MAX];		/* last period: current minus its mean, estimated frame */
	float			hf_r_q[BEMF_OBSV_IPM_HF_SAMPLES_MAX];
	bemf_obsv_ipm_sum_t	hf_sum_alpha;				/* of hf_i_alpha and hf_i_beta */
	bemf_obsv_ipm_sum_t	hf_sum_beta;
	bemf_obsv_ipm_sum_t	hf_sum_dc;					/* of hf_r_d and hf_r_q times cos and sin */
	bemf_obsv_ipm_sum_t	hf_sum_ds;
	bemf_obsv_ipm_sum_t	hf_sum_qc;
	bemf_obsv_ipm_sum_t	hf_sum_qs;
	/* start */
	float			i_q_push;						/* current that moves the rotor [pu] */
	int				start_state;					/*  */
	float			start_samples;					/* in this state */
	float			travel;							/* angle turned by the rotor [rad] */
	float			emf_alpha;						/* u - rs*i of the last sample */
	float			emf_beta;						/*  */
	float			emf_flt_alpha;					/* back-EMF, filtered */
	float			emf_flt_beta;					/*  */
	float			mean_x_alpha;					/* straight line y = slope*x + constant: means of x, y, x*x, x*y */
	float			mean_x_beta;					/*  */
	float			mean_y_alpha;					/*  */
	float			mean_y_beta;					/*  */
	float			mean_xx;						/*  */
	float			mean_xy;						/*  */
	/* outputs */
	float			i_d_hat;						/* current in the estimated frame without the injection */
	float			i_q_hat;						/*  */
	float			u_d_hf;							/* voltage of the injection, in the unit of u_alpha */
	float			i_q_start;						/* reference of the current along q before start_state is RUN */
	float			dtheta_hf;						/* error of the angle from the injection [rad] */
	float			bemf_weight;					/* 1: flux alone, 0: injection alone */
} bemf_obsv_ipm_t;
#define BEMF_OBSV_IPM bemf_obsv_ipm_t

void bemf_obsv_ipm_init(volatile BEMF_OBSV_IPM *f, volatile float bemf_obsv_fb_p_1, volatile float bemf_obsv_p_1,
		volatile float bemf_obsv_fb_p_2, volatile float bemf_obsv_p_2, volatile float motorc_omega_bez, volatile float motorc_m_scale,
		volatile float motorc_rs_norm, volatile float motorc_ld_norm, volatile float motorc_lq_norm, volatile float motorc_psi_m_norm,
		volatile float bemf_obsv_kalman_omega, volatile float bemf_obsv_kalman_theta, volatile float phase_compensation_omega,
		volatile float fb_compensation, volatile float omega_flt_fcut, volatile float hf_voltage, volatile float hf_frequency,
		volatile float hf_pll_omega, volatile float omega_hf_1, volatile float omega_hf_2, volatile float i_q_push);

/* sampling time and what depends on it: after init, before process */
void bemf_obsv_ipm_ts(volatile BEMF_OBSV_IPM *f, volatile float ts);

void bemf_obsv_ipm_reset(volatile BEMF_OBSV_IPM *f);

/* after ts, instead of the start: angle at the next sample and speed are already known. i: current at this sample */
void bemf_obsv_ipm_start(volatile BEMF_OBSV_IPM *f, volatile float theta, volatile float omega, volatile float i_alpha, volatile float i_beta);

void bemf_obsv_ipm_update(volatile BEMF_OBSV_IPM *f, volatile float bemf_obsv_fb_p_1, volatile float bemf_obsv_p_1,
		volatile float bemf_obsv_fb_p_2, volatile float bemf_obsv_p_2);

/* every ts. i: current at this sample; u: voltage applied from this sample to the next one, with the injection, that is the
   reference computed at the sample before. theta_hat is then the angle at the next sample */
float bemf_obsv_ipm_process(volatile BEMF_OBSV_IPM *f, volatile float u_alpha, volatile float u_beta, volatile float i_alpha,
	volatile float i_beta, volatile float u_dc);

#endif
