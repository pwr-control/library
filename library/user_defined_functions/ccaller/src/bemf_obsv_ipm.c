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

/* first angle when the axis is unknown: not zero, because the search cannot leave an axis at exactly 90 degrees from the magnets, and
   multiples of 90 degrees are common initial angles in the models */
#define THETA_START		0.3f

static float limit(const float x, const float low, const float high)
{
	return x > high ? high : (x < low ? low : x);
}

void bemf_obsv_ipm_init(volatile BEMF_OBSV_IPM *f, volatile float bemf_obsv_fb_p_1, volatile float bemf_obsv_p_1,
	volatile float bemf_obsv_fb_p_2, volatile float bemf_obsv_p_2, volatile float motorc_omega_bez, volatile float motorc_m_scale,
	volatile float motorc_rs_norm, volatile float motorc_ld_norm, volatile float motorc_lq_norm, volatile float motorc_psi_m_norm,
	volatile float bemf_obsv_kalman_omega, volatile float bemf_obsv_kalman_theta, volatile float phase_compensation_omega,
	volatile float fb_compensation, volatile float omega_flt_fcut, volatile float hf_voltage, volatile float hf_frequency,
	volatile float hf_pll_omega, volatile float omega_hf_1, volatile float omega_hf_2, volatile float i_q_push)
{
	f->ts = 0.0;
	f->bemf_obsv_fb_p_1 = bemf_obsv_fb_p_1;
	f->bemf_obsv_p_1 = bemf_obsv_p_1;
	f->bemf_obsv_fb_p_2 = bemf_obsv_fb_p_2;
	f->bemf_obsv_p_2 = bemf_obsv_p_2;
	f->motorc_omega_bez = motorc_omega_bez;
	f->motorc_omega_bez_i = 1.0/motorc_omega_bez;
	f->motorc_m_scale = motorc_m_scale;
	f->motorc_rs_norm = motorc_rs_norm;
	f->motorc_ld_norm = motorc_ld_norm;
	f->motorc_lq_norm = motorc_lq_norm;
	f->motorc_psi_m_norm = motorc_psi_m_norm;
	f->bemf_obsv_kalman_omega = bemf_obsv_kalman_omega;
	f->bemf_obsv_kalman_theta = bemf_obsv_kalman_theta;
	f->phase_compensation_omega = phase_compensation_omega;
	f->fb_compensation = fb_compensation;
	f->omega_flt_fcut = omega_flt_fcut;
	f->hf_voltage = hf_voltage;
	f->hf_frequency = hf_frequency;
	f->hf_pll_omega = hf_pll_omega;
	f->omega_hf_1 = omega_hf_1;
	f->omega_hf_2 = omega_hf_2;
	f->i_q_push = i_q_push;
	bemf_obsv_ipm_reset(f);
}

void bemf_obsv_ipm_update(volatile BEMF_OBSV_IPM *f, volatile float bemf_obsv_fb_p_1, volatile float bemf_obsv_p_1,
volatile float bemf_obsv_fb_p_2, volatile float bemf_obsv_p_2)
{
	f->bemf_obsv_fb_p_1 = bemf_obsv_fb_p_1;
	f->bemf_obsv_p_1 = bemf_obsv_p_1;
	f->bemf_obsv_fb_p_2 = bemf_obsv_fb_p_2;
	f->bemf_obsv_p_2 = bemf_obsv_p_2;
}

static void start_change(volatile BEMF_OBSV_IPM *f, const int start_state)
{
	f->start_state = start_state;
	f->start_samples = 0.0f;
	f->i_q_start = 0.0f;
	f->travel = 0.0f;
	f->mean_x_alpha = 0.0f;
	f->mean_x_beta = 0.0f;
	f->mean_y_alpha = 0.0f;
	f->mean_y_beta = 0.0f;
	f->mean_xx = 0.0f;
	f->mean_xy = 0.0f;
}

static void injection_reset(volatile BEMF_OBSV_IPM *f)
{
	const bemf_obsv_ipm_sum_t zero = {0.0f, 0.0f};
	int k;

	for (k = 0; k < BEMF_OBSV_IPM_HF_SAMPLES_MAX; k++) {
		f->hf_i_alpha[k] = 0.0f;
		f->hf_i_beta[k] = 0.0f;
		f->hf_r_d[k] = 0.0f;
		f->hf_r_q[k] = 0.0f;
	}
	f->hf_sum_alpha = zero;
	f->hf_sum_beta = zero;
	f->hf_sum_dc = zero;
	f->hf_sum_ds = zero;
	f->hf_sum_qc = zero;
	f->hf_sum_qs = zero;
	f->hf_sign = 1.0f;
	f->hf_level = 0.0f;
	f->hf_n = 0;
	f->u_d_hf = 0.0f;
	f->dtheta_hf = 0.0f;
}

void bemf_obsv_ipm_ts(volatile BEMF_OBSV_IPM *f, volatile float ts)
{
	float dl, i_hf;
	int k;

	if (f->ts == ts)
		return;

	f->ts = ts;
	f->omega_flt_g0 = f->omega_flt_fcut*f->ts*MATH_2PI;
	f->omega_flt_g1 = 1.0-f->omega_flt_g0;

	f->hf_samples = 4 * (int)limit(0.25f/(f->hf_frequency * ts) + 0.5f, (float)(BEMF_OBSV_IPM_HF_SAMPLES_MIN/4),
						(float)(BEMF_OBSV_IPM_HF_SAMPLES_MAX/4));
	for (k = 0; k < f->hf_samples; k++) {
		f->hf_cos[k] = cosf(MATH_2PI * (float)k / (float)f->hf_samples);
	}
	f->hf_level_step = 1.0f/(BEMF_OBSV_IPM_HF_FADE * (float)f->hf_samples);
	f->hf_kalman_omega = f->hf_pll_omega * f->hf_pll_omega * ts;
	f->hf_kalman_theta = 2.0f * f->hf_pll_omega * ts;
	dl = f->motorc_lq_norm - f->motorc_ld_norm;
	f->hf_gain = fabsf(dl) > 0.01f * f->motorc_lq_norm ? f->motorc_lq_norm/dl : 0.0f;
	/* half a period times the amplitude of the current along d: the ratio is good down to 20 % of this */
	i_hf = 0.5f * (float)f->hf_samples * f->hf_voltage * f->motorc_omega_bez * ts /
						(2.0f * sinf(MATH_PI/(float)f->hf_samples) * f->motorc_ld_norm);
	f->hf_floor = 0.04f * i_hf * i_hf + 1.0e-12f;
	injection_reset(f);
}

void bemf_obsv_ipm_reset(volatile BEMF_OBSV_IPM *f)
{
	const int injection = f->hf_voltage > 0.0f;

	f->psi_s_alpha_hat = 0.0;
	f->psi_r_alpha_hat = 0.0;
	f->psi_r_alpha_hat_hat = 0.0;
	f->psi_lq_alpha_hat = 0.0;
	f->psi_s_beta_hat = 0.0;
	f->psi_r_beta_hat = 0.0;
	f->psi_r_beta_hat_hat = 0.0;
	f->psi_lq_beta_hat = 0.0;
	f->theta_hat = 0.0;
	f->omega_hat = 0.0;
	f->omega_hat_flt = 0.0;
	injection_reset(f);
	f->emf_alpha = 0.0f;
	f->emf_beta = 0.0f;
	f->emf_flt_alpha = 0.0f;
	f->emf_flt_beta = 0.0f;
	start_change(f, injection ? BEMF_OBSV_IPM_LISTEN : BEMF_OBSV_IPM_RUN);
	f->i_d_hat = 0.0f;
	f->i_q_hat = 0.0f;
	f->bemf_weight = 1.0f;
}

/* sum over the last period: x takes the place of x_last, its sample of a period ago. Each period starts again from its own sum, so
   the rounding errors do not add up */
static float period_sum(volatile bemf_obsv_ipm_sum_t *sum, const float x, const float x_last, const int end)
{
	const float last = sum->last - x_last;
	const float now = sum->now + x;

	sum->last = end ? now : last;
	sum->now = end ? 0.0f : now;
	return last + now;
}

/* current without the injection, error of the angle and next sample of the voltage; i_d, i_q: current at this sample */
static void injection_process(volatile BEMF_OBSV_IPM *f, const float i_alpha, const float i_beta, const float i_d, const float i_q,
	const float cos_theta, const float sin_theta, const float u_scale)
{
	const int samples = f->hf_samples;
	const int n = f->hf_n;
	const int end = n == samples - 1;
	const int on = f->start_state == BEMF_OBSV_IPM_FIND || f->start_state == BEMF_OBSV_IPM_PUSH ||
						(f->start_state == BEMF_OBSV_IPM_RUN && fabsf(f->omega_hat_flt) < 1.1f * f->omega_hf_2);
	const float level = limit(f->hf_level + (on ? f->hf_level_step : -f->hf_level_step), 0.0f, 1.0f);
	const float c = f->hf_cos[n];
	const float s = f->hf_cos[(n + 3*samples/4) % samples];

	/* mean of a period. In the frame of the stator: in the estimated one the ripple of the angle would turn the current of the load,
	   that is much larger than that of the injection, and the rest would be wrong */
	const float mean_alpha = period_sum(&f->hf_sum_alpha, i_alpha, f->hf_i_alpha[n], end)/(float)samples;
	const float mean_beta = period_sum(&f->hf_sum_beta, i_beta, f->hf_i_beta[n], end)/(float)samples;
	const float mean_d = cos_theta * mean_alpha + sin_theta * mean_beta;
	const float mean_q = cos_theta * mean_beta - sin_theta * mean_alpha;
	/* angle turned in half a period, the delay of the mean */
	const float delay = 0.5f * (float)(samples - 1) * f->omega_hat * f->motorc_omega_bez * f->ts;

	/* first harmonic of the rest; its part along q in phase with that along d is the error of the angle */
	const float r_d = f->hf_sign * (i_d - mean_d);
	const float r_q = f->hf_sign * (i_q - mean_q);
	const float dc = period_sum(&f->hf_sum_dc, c * r_d, c * f->hf_r_d[n], end);
	const float ds = period_sum(&f->hf_sum_ds, s * r_d, s * f->hf_r_d[n], end);
	const float qc = period_sum(&f->hf_sum_qc, c * r_q, c * f->hf_r_q[n], end);
	const float qs = period_sum(&f->hf_sum_qs, s * r_q, s * f->hf_r_q[n], end);

	f->dtheta_hf = limit(f->hf_gain * (dc*qc + ds*qs)/fmaxf(dc*dc + ds*ds, f->hf_floor), -BEMF_OBSV_IPM_HF_LIMIT, BEMF_OBSV_IPM_HF_LIMIT);
	f->i_d_hat = i_d + level * (mean_d - delay * mean_q - i_d);
	f->i_q_hat = i_q + level * (mean_q + delay * mean_d - i_q);
	f->u_d_hf = u_scale > 0.0f ? level * f->hf_sign * f->hf_voltage * c / u_scale : 0.0f;

	f->hf_i_alpha[n] = i_alpha;
	f->hf_i_beta[n] = i_beta;
	f->hf_r_d[n] = r_d;
	f->hf_r_q[n] = r_q;
	f->hf_level = level;
	f->hf_n = end ? 0 : n + 1;
}

/* the estimated frame is on the south of the magnets: half a turn. The voltage of the injection does not change, its sign in the new
   frame does */
static void turn(volatile BEMF_OBSV_IPM *f)
{
	f->hf_sign = -f->hf_sign;
	f->u_d_hf = -f->u_d_hf;
	f->i_d_hat = -f->i_d_hat;
	f->i_q_hat = -f->i_q_hat;
	f->theta_hat = f->theta_hat > 0.0f ? f->theta_hat - MATH_PI : f->theta_hat + MATH_PI;
}

/* straight line y = slope*x + constant through the samples of two vectors: their means. gain 1/n: all with the same weight */
static void line_add(volatile BEMF_OBSV_IPM *f, const float gain, const float x_alpha, const float x_beta, const float y_alpha,
	const float y_beta)
{
	f->mean_x_alpha = f->mean_x_alpha + gain * (x_alpha - f->mean_x_alpha);
	f->mean_x_beta = f->mean_x_beta + gain * (x_beta - f->mean_x_beta);
	f->mean_y_alpha = f->mean_y_alpha + gain * (y_alpha - f->mean_y_alpha);
	f->mean_y_beta = f->mean_y_beta + gain * (y_beta - f->mean_y_beta);
	f->mean_xx = f->mean_xx + gain * (x_alpha*x_alpha + x_beta*x_beta - f->mean_xx);
	f->mean_xy = f->mean_xy + gain * (x_alpha*y_alpha + x_beta*y_beta - f->mean_xy);
}

/* mean_weight 1: any constant; less than 1: a small constant is preferred. xx_min: change of x below which y tells nothing, squared */
static float line_slope(volatile BEMF_OBSV_IPM *f, const float mean_weight, const float xx_min)
{
	const float xx = f->mean_x_alpha * f->mean_x_alpha + f->mean_x_beta * f->mean_x_beta;
	const float xy = f->mean_x_alpha * f->mean_y_alpha + f->mean_x_beta * f->mean_y_beta;
	return (f->mean_xy - mean_weight * xy)/(f->mean_xx - mean_weight * xx + xx_min);
}

/* the estimated frame goes to this angle at the next sample; i: current at this sample */
static void frame_set(volatile BEMF_OBSV_IPM *f, const float theta, const float omega, const float i_alpha, const float i_beta)
{
	const float theta_now = theta - omega * f->motorc_omega_bez * f->ts;
	const float cos_theta = cosf(theta_now);
	const float sin_theta = sinf(theta_now);

	f->theta_hat = theta > MATH_PI ? theta - MATH_2PI : (theta < -MATH_PI ? theta + MATH_2PI : theta);
	f->omega_hat = omega;
	f->omega_hat_flt = omega;
	f->i_d_hat = cos_theta * i_alpha + sin_theta * i_beta;
	f->i_q_hat = cos_theta * i_beta - sin_theta * i_alpha;
}

/* theta_hat is that of the magnets: the flux starts from them */
static void start_run(volatile BEMF_OBSV_IPM *f, const float i_alpha, const float i_beta)
{
	start_change(f, BEMF_OBSV_IPM_RUN);
	f->psi_r_alpha_hat = f->motorc_psi_m_norm * cosf(f->theta_hat);
	f->psi_r_beta_hat = f->motorc_psi_m_norm * sinf(f->theta_hat);
	f->psi_r_alpha_hat_hat = f->psi_r_alpha_hat;
	f->psi_r_beta_hat_hat = f->psi_r_beta_hat;
	f->psi_lq_alpha_hat = f->motorc_lq_norm * i_alpha;
	f->psi_lq_beta_hat = f->motorc_lq_norm * i_beta;
	f->psi_s_alpha_hat = f->psi_r_alpha_hat + f->psi_lq_alpha_hat;
	f->psi_s_beta_hat = f->psi_r_beta_hat + f->psi_lq_beta_hat;
}

void bemf_obsv_ipm_start(volatile BEMF_OBSV_IPM *f, volatile float theta, volatile float omega, volatile float i_alpha,
	volatile float i_beta)
{
	frame_set(f, theta, omega, i_alpha, i_beta);
	start_run(f, i_alpha, i_beta);
}

/* angle of the magnets that, turning at this speed, give this back-EMF */
static float emf_angle(const float e_alpha, const float e_beta, const float omega)
{
	return omega < 0.0f ? atan2f(e_alpha, -e_beta) : atan2f(-e_alpha, e_beta);
}

/* is the rotor turning? The back-EMF e of magnets that turn is a vector that turns; with no current the dead time and the offset of the
   sensors add a constant to it. The change of e in a sample, turned back by 90 degrees, is on a straight line whatever the constant:
       omega*omega_bez*ts*(e - constant)
   emf: back-EMF of the last period; i: current at this sample */
static void listen_process(volatile BEMF_OBSV_IPM *f, const float emf_alpha, const float emf_beta, const float i_alpha, const float i_beta)
{
	const float h = f->motorc_omega_bez * f->ts;
	const float g = fminf(BEMF_OBSV_IPM_LISTEN_FILTER * h, 0.5f);
	/* times omega: angle from the filtered e to the next sample */
	const float delay = h/g + 0.5f * h;
	const float omega_min = fmaxf(f->omega_hf_2, BEMF_OBSV_IPM_LISTEN_OMEGA);
	const float last_alpha = f->emf_flt_alpha;
	const float last_beta = f->emf_flt_beta;
	const float e_alpha = last_alpha + g * (emf_alpha - last_alpha);
	const float e_beta = last_beta + g * (emf_beta - last_beta);
	float omega, slope, r_alpha, r_beta, r_min;

	f->emf_flt_alpha = e_alpha;
	f->emf_flt_beta = e_beta;
	/* weight of the samples: the square of the time. In the first ones the regulators are still bringing the current to zero */
	line_add(f, fminf(3.0f/f->start_samples, 1.0f), last_alpha, last_beta, e_beta - last_beta, last_alpha - e_alpha);

	if (f->start_samples * h * omega_min < BEMF_OBSV_IPM_LISTEN_ANGLE) {
		/* in the meantime a frame for the regulators, with the whole of e along q: the constant too needs a voltage against it.
		   mean_xy: area swept by e, negative if it turns backwards */
		omega = sqrtf(e_alpha*e_alpha + e_beta*e_beta)/f->motorc_psi_m_norm;
		omega = f->mean_xy < 0.0f ? -omega : omega;
		frame_set(f, emf_angle(e_alpha, e_beta, omega) + omega * delay, omega, i_alpha, i_beta);
		return;
	}

	slope = line_slope(f, 1.0f, 1.0e-6f);
	omega = slope/h;
	if (fabsf(omega) > omega_min) {
		/* e without the constant: large enough, or the slope is that of noise and dead time */
		r_alpha = e_alpha - f->mean_x_alpha + f->mean_y_alpha/slope;
		r_beta = e_beta - f->mean_x_beta + f->mean_y_beta/slope;
		r_min = 0.75f * omega_min * f->motorc_psi_m_norm;
		if (r_alpha*r_alpha + r_beta*r_beta > r_min*r_min) {
			bemf_obsv_ipm_start(f, emf_angle(r_alpha, r_beta, omega) + omega * delay, omega, i_alpha, i_beta);
			return;
		}
	}
	frame_set(f, THETA_START, 0.0f, i_alpha, i_beta);
	start_change(f, BEMF_OBSV_IPM_FIND);
}

/* from an unknown angle to the north of the magnets. emf: back-EMF of the last period, emf_q: its part along the estimated q axis;
   i: current at this sample; dtheta: angle turned by the estimated frame up to the next one */
static void start_process(volatile BEMF_OBSV_IPM *f, const float emf_alpha, const float emf_beta, const float emf_q, const float i_alpha,
	const float i_beta, const float dtheta)
{
	float n, flux;

	f->start_samples = f->start_samples + 1.0f;
	n = f->start_samples;

	if (f->start_state == BEMF_OBSV_IPM_LISTEN) {
		listen_process(f, emf_alpha, emf_beta, i_alpha, i_beta);
		return;
	}

	if (f->start_state == BEMF_OBSV_IPM_FIND) {
		if (n * f->ts * f->hf_pll_omega > BEMF_OBSV_IPM_FIND_TIME) {
			start_change(f, BEMF_OBSV_IPM_PUSH);
		}
		return;
	}

	/* emf_q = flux*omega + constant: the constant takes the errors of rs and of the inverter */
	f->i_q_start = f->i_q_push * limit(n * f->hf_level_step, 0.0f, 1.0f);
	f->travel = f->travel + dtheta;
	line_add(f, 1.0f/n, f->omega_hat, 0.0f, emf_q, 0.0f);
	if (fabsf(f->travel) < BEMF_OBSV_IPM_TRAVEL)
		return;

	flux = line_slope(f, 1.0f - BEMF_OBSV_IPM_MEAN, BEMF_OBSV_IPM_OMEGA_MIN*BEMF_OBSV_IPM_OMEGA_MIN);
	if (fabsf(flux) < 0.5f * f->motorc_psi_m_norm) {
		/* the rotor turns but its flux is not that of the data: again from the beginning */
		if (fabsf(f->travel) > 20.0f * BEMF_OBSV_IPM_TRAVEL) {
			start_change(f, BEMF_OBSV_IPM_FIND);
		}
		return;
	}

	if (flux < 0.0f) {
		turn(f);
	}
	start_run(f, i_alpha, i_beta);
}

float bemf_obsv_ipm_process(volatile BEMF_OBSV_IPM *f, volatile float u_alpha, volatile float u_beta, volatile float i_alpha,
	volatile float i_beta, volatile float u_dc)
{
	float bemf_obsv_fb_p = 0.0;
	float bemf_obsv_p = 0.0;
	float weight = 1.0f;

	const float omega_lim_top = BEMF_OBSV_IPM_UPDATE_TH + BEMF_OBSV_IPM_UPDATE_HY;
	const float omega_lim_bottom = BEMF_OBSV_IPM_UPDATE_TH - BEMF_OBSV_IPM_UPDATE_HY;

	const float theta_hat = f->theta_hat;
	const float omega_hat = f->omega_hat;
	const float omega_hat_flt = f->omega_hat_flt;

	const float cos_theta = cosf(theta_hat);
	const float sin_theta = sinf(theta_hat);
	const float i_d = cos_theta * i_alpha + sin_theta * i_beta;
	const float i_q = cos_theta * i_beta - sin_theta * i_alpha;

	/* active flux that magnets and saliency give with this current */
	const float dl = f->motorc_lq_norm - f->motorc_ld_norm;
	const float psi_a = fmaxf(f->motorc_psi_m_norm - dl * i_d, 0.2f * f->motorc_psi_m_norm);
	const float psi_a_error = psi_a - (cos_theta * f->psi_r_alpha_hat + sin_theta * f->psi_r_beta_hat);
	const float k_q = dl * i_q / psi_a;
	const float psi_a_error_q = k_q * psi_a_error;
	const float psi_a_alpha = psi_a * cos_theta;
	const float psi_a_beta = psi_a * sin_theta;

	/* gain scheduling on |omega_hat_flt|: p_1 below omega_lim_bottom, p_2 above omega_lim_top, linear in between */
	const float schedule_weight = limit((fabsf(omega_hat_flt) - omega_lim_bottom) / (omega_lim_top - omega_lim_bottom), 0.0f, 1.0f);

	bemf_obsv_fb_p = f->bemf_obsv_fb_p_1 + schedule_weight * (f->bemf_obsv_fb_p_2 - f->bemf_obsv_fb_p_1);
	bemf_obsv_p = f->bemf_obsv_p_1 + schedule_weight * (f->bemf_obsv_p_2 - f->bemf_obsv_p_1);

	const float psi_s_alpha_hat_hat = (bemf_obsv_fb_p * (psi_a_alpha - f->psi_r_alpha_hat - psi_a_error_q * sin_theta) +
						f->motorc_m_scale * u_dc * u_alpha - f->motorc_rs_norm * i_alpha - bemf_obsv_p * f->psi_s_alpha_hat) *
						f->motorc_omega_bez * f->ts + f->psi_s_alpha_hat;

	const float psi_s_beta_hat_hat = (bemf_obsv_fb_p * (psi_a_beta - f->psi_r_beta_hat + psi_a_error_q * cos_theta) +
						f->motorc_m_scale * u_dc * u_beta - f->motorc_rs_norm * i_beta - bemf_obsv_p * f->psi_s_beta_hat) *
						f->motorc_omega_bez * f->ts + f->psi_s_beta_hat;

	const float psi_lq_alpha_hat_hat = f->motorc_lq_norm * i_alpha;
	const float psi_lq_beta_hat_hat = f->motorc_lq_norm * i_beta;

	const float psi_r_alpha_hat_hat = f->psi_s_alpha_hat - f->psi_lq_alpha_hat;
	const float psi_r_beta_hat_hat = f->psi_s_beta_hat - f->psi_lq_beta_hat;

	const float psi_a_alpha_hat = f->psi_r_alpha_hat;
	const float psi_a_beta_hat = f->psi_r_beta_hat;

	/* fb_p and p act as a voltage that the machine does not have: at constant speed its part along the flux turns the flux back by
	   voltage/omega. fb_compensation = 1 gives this angle back. It contains psi_a, so i_d and theta_hat: in a generator it takes
	   fb_p*|k_q|*omega/(omega^2 + fb_omega^2) away from the gain of the PLL, with this fb_omega never more than 1/1.4 */
	const float u_fb = bemf_obsv_fb_p * psi_a_error - bemf_obsv_p * (cos_theta * f->psi_s_alpha_hat + sin_theta * f->psi_s_beta_hat);
	const float fb_omega = fmaxf(BEMF_OBSV_IPM_FB_OMEGA, 0.7f * bemf_obsv_fb_p * fabsf(k_q));
	const float dtheta_fb = limit(f->fb_compensation * u_fb / psi_a * omega_hat / (omega_hat * omega_hat + fb_omega * fb_omega),
						-BEMF_OBSV_IPM_FB_LIMIT, BEMF_OBSV_IPM_FB_LIMIT);

	const float theta_bemf_hat = atan2f(psi_a_beta_hat, psi_a_alpha_hat);
	const float theta_bemf_compensated_hat = theta_bemf_hat + f->phase_compensation_omega * omega_hat_flt + dtheta_fb;

	const float dtheta = theta_bemf_compensated_hat - theta_hat;
	const float dtheta_bounded = - MATH_PI + fmodf(dtheta + MATH_3PI, MATH_2PI);

	/* weight of the two errors of the angle: injection at low speed, flux at high speed. It follows the speed of the PLL, not the
	   filtered one: gains that depend on the state of the PLL alone do not turn the noise into an error of the mean speed */
	if (f->hf_voltage > 0.0f) {
		injection_process(f, i_alpha, i_beta, i_d, i_q, cos_theta, sin_theta, f->motorc_m_scale * u_dc);
		if (f->start_state == BEMF_OBSV_IPM_RUN)
			weight = limit((fabsf(omega_hat) - f->omega_hf_1)/fmaxf(f->omega_hf_2 - f->omega_hf_1, 0.001f), 0.0f, 1.0f);
		else if (f->start_state != BEMF_OBSV_IPM_LISTEN)
			weight = 0.0f;
	} else {
		f->i_d_hat = i_d;
		f->i_q_hat = i_q;
	}
	f->bemf_weight = weight;

	/* one PLL, one error: when it is zero the speed is exact, whatever the weight */
	const float dtheta_pll = weight * dtheta_bounded + (1.0f - weight) * f->dtheta_hf;
	const float kalman_omega = weight * f->bemf_obsv_kalman_omega + (1.0f - weight) * f->hf_kalman_omega;
	const float kalman_theta = weight * f->bemf_obsv_kalman_theta + (1.0f - weight) * f->hf_kalman_theta;

	const float omega_hat_hat = dtheta_pll * kalman_omega * f->motorc_omega_bez_i + omega_hat;
	const float theta_hat_hat_unbounded = dtheta_pll * kalman_theta + theta_hat + omega_hat * f->motorc_omega_bez * f->ts;
	const float theta_hat_hat = - MATH_PI + fmodf(theta_hat_hat_unbounded + MATH_3PI, MATH_2PI);

	/* back-EMF of the last period: u - rs*i - lq*di/dt */
	const float emf_alpha = f->emf_alpha - (psi_lq_alpha_hat_hat - f->psi_lq_alpha_hat) * f->motorc_omega_bez_i / f->ts;
	const float emf_beta = f->emf_beta - (psi_lq_beta_hat_hat - f->psi_lq_beta_hat) * f->motorc_omega_bez_i / f->ts;

	f->emf_alpha = f->motorc_m_scale * u_dc * u_alpha - f->motorc_rs_norm * i_alpha;
	f->emf_beta = f->motorc_m_scale * u_dc * u_beta - f->motorc_rs_norm * i_beta;

	f->psi_s_alpha_hat = psi_s_alpha_hat_hat;
	f->psi_s_beta_hat = psi_s_beta_hat_hat;

	f->psi_lq_alpha_hat = psi_lq_alpha_hat_hat;
	f->psi_lq_beta_hat = psi_lq_beta_hat_hat;

	f->psi_r_alpha_hat = f->psi_r_alpha_hat_hat;
	f->psi_r_beta_hat = f->psi_r_beta_hat_hat;

	f->psi_r_alpha_hat_hat = psi_r_alpha_hat_hat;
	f->psi_r_beta_hat_hat = psi_r_beta_hat_hat;

	f->theta_hat = theta_hat_hat;
	f->omega_hat = omega_hat_hat;
	f->omega_hat_flt = omega_hat_hat * f->omega_flt_g0 + omega_hat_flt * f->omega_flt_g1;

	if (f->start_state != BEMF_OBSV_IPM_RUN) {
		start_process(f, emf_alpha, emf_beta, cos_theta * emf_beta - sin_theta * emf_alpha, i_alpha, i_beta,
			theta_hat_hat_unbounded - theta_hat);
	}

	return omega_hat;
}
