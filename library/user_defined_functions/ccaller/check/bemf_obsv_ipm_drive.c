/*
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2027 Davide Bagnara
 *
 * For check_bemf_obsv_ipm.py. drive_run(): machine with ld != lq, inverter, current and speed control around the C Caller of
 * bemf_obsv_ipm; it is also an example of how to use its outputs. Per unit, time in seconds. The voltage is applied one sample
 * after its calculation, by an inverter of two kinds: its mean value in the sample with the error of the dead time, or the switches
 * of the bridge with carrier, dead time and ideal diodes.
 * listen_run(): the observer alone while it looks for a rotor that turns, without current.
 * compare_run(): bemf_obsv and bemf_obsv_ipm with the same inputs.
 */

#include <math.h>
#include <bemf_obsv.h>
#include <bemf_obsv_simulink.h>
#include <bemf_obsv_ipm.h>
#include <bemf_obsv_ipm_simulink.h>

#define PI		3.14159265358979323846
#define COLUMNS	12

typedef struct {
	/* machine */
	double rs, ld, lq, psi_m, omega_bez, t_a, friction, coulomb, theta_0, omega_0;
	/* inverter. steps = 0: mean value, with the voltage u_dead lost in the dead time; steps > 0: switches with the dead time t_dead,
	   that many steps in a sample */
	double ts, u_max, u_dead, i_knee, steps, t_dead;
	/* measurement of the currents; gain and offset of the first phase */
	double i_lsb, i_noise, i_offset, i_gain;
	/* control: data of the machine in the regulators, error of the dead time that it compensates */
	double c_rs, c_ld, c_lq, c_psi_m, omega_c, kp, ki, i_max, c_dead;
	/* observer: its data of the machine and its tuning */
	double o_rs, o_ld, o_lq, o_psi_m, fb_p_1, p_1, fb_p_2, p_2, k_omega, k_theta, comp_omega, fb_comp, fcut;
	double hf_voltage, hf_frequency, hf_pll_omega, omega_hf_1, omega_hf_2, i_q_push;
	/* scales of the voltage, to check that they cancel; 1: the control uses the filtered speed, 0: that of the PLL */
	double m_scale, u_dc, filtered;
} drive_t;

typedef struct { double psi_a, psi_b, theta, omega; } state_t;

static double sat(const double x, const double lim) { return x > lim ? lim : (x < -lim ? -lim : x); }

static void currents(const drive_t *d, const state_t *x, double *i_d, double *i_q)
{
	const double c = cos(x->theta), s = sin(x->theta);
	*i_d = (c*x->psi_a + s*x->psi_b - d->psi_m)/d->ld;
	*i_q = (c*x->psi_b - s*x->psi_a)/d->lq;
}

static double torque(const drive_t *d, const state_t *x)
{
	double i_d, i_q;
	currents(d, x, &i_d, &i_q);
	return (d->psi_m + (d->ld - d->lq)*i_d)*i_q;
}

/* error of the dead time in the three phases, without their common part */
static void dead_time(const double u_dead, const double knee, const double i_a, const double i_b, double *u_a, double *u_b)
{
	const double e1 = u_dead*sat(i_a/knee, 1.0);
	const double e2 = u_dead*sat((-0.5*i_a + 0.5*sqrt(3.0)*i_b)/knee, 1.0);
	const double e3 = u_dead*sat((-0.5*i_a - 0.5*sqrt(3.0)*i_b)/knee, 1.0);
	*u_a = (2.0*e1 - e2 - e3)/3.0;
	*u_b = (e2 - e3)/sqrt(3.0);
}

static state_t derivative(const drive_t *d, const state_t *x, const double u_a, const double u_b, const double load, const int locked)
{
	state_t dx;
	double i_d, i_q, e_a, e_b;
	const double c = cos(x->theta), s = sin(x->theta);
	currents(d, x, &i_d, &i_q);
	const double i_a = c*i_d - s*i_q, i_b = s*i_d + c*i_q;
	dead_time(d->u_dead, d->i_knee, i_a, i_b, &e_a, &e_b);
	dx.psi_a = d->omega_bez*(u_a - e_a - d->rs*i_a);
	dx.psi_b = d->omega_bez*(u_b - e_b - d->rs*i_b);
	dx.theta = d->omega_bez*x->omega;
	dx.omega = locked ? 0.0 : ((d->psi_m + (d->ld - d->lq)*i_d)*i_q - load - d->friction*x->omega - d->coulomb*tanh(x->omega/0.001))/d->t_a;
	return dx;
}

static state_t add(const state_t *x, const state_t *dx, const double h)
{
	const state_t y = {x->psi_a + h*dx->psi_a, x->psi_b + h*dx->psi_b, x->theta + h*dx->theta, x->omega + h*dx->omega};
	return y;
}

static void step(const drive_t *d, state_t *x, const double h, const double u_a, const double u_b, const double load, const int locked)
{
	const state_t k1 = derivative(d, x, u_a, u_b, load, locked);
	const state_t x2 = add(x, &k1, 0.5*h), k2 = derivative(d, &x2, u_a, u_b, load, locked);
	const state_t x3 = add(x, &k2, 0.5*h), k3 = derivative(d, &x3, u_a, u_b, load, locked);
	const state_t x4 = add(x, &k3, h), k4 = derivative(d, &x4, u_a, u_b, load, locked);
	const state_t k = {k1.psi_a + 2.0*(k2.psi_a + k3.psi_a) + k4.psi_a, k1.psi_b + 2.0*(k2.psi_b + k3.psi_b) + k4.psi_b,
						k1.theta + 2.0*(k2.theta + k3.theta) + k4.theta, k1.omega + 2.0*(k2.omega + k3.omega) + k4.omega};
	*x = add(x, &k, h/6.0);
	x->theta = remainder(x->theta, 2.0*PI);
}

/* a sample with the switches: the carrier goes up in one sample and down in the next, the currents are sampled at its ends. In the
   dead time the current of the leg is in a diode: the leg is high for a longer time if it goes in */
static void step_switches(const drive_t *d, state_t *x, const int down, const double u_a, const double u_b, const double load,
	const int locked)
{
	const double u_dc = sqrt(3.0)*d->u_max;
	const double u[3] = {u_a, -0.5*u_a + 0.5*sqrt(3.0)*u_b, -0.5*u_a - 0.5*sqrt(3.0)*u_b};
	const double mean = 0.5*(fmax(u[0], fmax(u[1], u[2])) + fmin(u[0], fmin(u[1], u[2])));
	const int n = (int)d->steps;
	int j, k;

	for (j = 0; j < n; j++) {
		const double carrier = (double)(down ? n - 1 - j : j)/n;
		double i_d, i_q, v[3];
		currents(d, x, &i_d, &i_q);
		const double i_a = cos(x->theta)*i_d - sin(x->theta)*i_q, i_b = sin(x->theta)*i_d + cos(x->theta)*i_q;
		const double i[3] = {i_a, -0.5*i_a + 0.5*sqrt(3.0)*i_b, -0.5*i_a - 0.5*sqrt(3.0)*i_b};
		for (k = 0; k < 3; k++) {
			const double edge = 0.5 + (u[k] - mean)/u_dc + (i[k] > 0.0 ? -0.5 : 0.5)*d->t_dead/d->ts;
			v[k] = u_dc*fmin(fmax((edge - carrier)*n, 0.0), 1.0);		/* mean in the step */
		}
		step(d, x, d->ts/n, (2.0*v[0] - v[1] - v[2])/3.0, (v[1] - v[2])/sqrt(3.0), load, locked);
	}
}

/* uniform in -1..1, always the same sequence */
static double noise(unsigned int *seed)
{
	*seed = *seed*1664525u + 1013904223u;
	return (double)*seed/2147483648.0 - 1.0;
}

/* current of amplitude |i_s| with the largest torque */
static void mtpa(const drive_t *d, const double i_s, double *i_d, double *i_q)
{
	const double dl = d->c_lq - d->c_ld;
	const double a = dl > 1.0e-6 ? d->c_psi_m/(4.0*dl) : 0.0;
	*i_d = dl > 1.0e-6 ? a - sqrt(a*a + 0.5*i_s*i_s) : 0.0;
	*i_q = copysign(sqrt(fmax(i_s*i_s - *i_d * *i_d, 0.0)), i_s);
}

static BEMF_OBSV_IPM_OUTPUT observer(const drive_t *d, const int reset, const double u_a, const double u_b, const double i_a,
	const double i_b)
{
	const double scale = d->m_scale*d->u_dc;

	return bemf_obsv_ipm_process_simulink(reset != 0, (float)(u_a/scale), (float)(u_b/scale), (float)i_a, (float)i_b,
		(float)d->u_dc, (float)d->ts, (float)d->fb_p_1, (float)d->p_1, (float)d->fb_p_2, (float)d->p_2, (float)d->omega_bez,
		(float)d->m_scale, (float)d->o_rs, (float)d->o_ld, (float)d->o_lq, (float)d->o_psi_m, (float)d->k_omega, (float)d->k_theta,
		(float)d->comp_omega, (float)d->fb_comp, (float)d->fcut, (float)d->hf_voltage, (float)d->hf_frequency,
		(float)d->hf_pll_omega, (float)d->omega_hf_1, (float)d->omega_hf_2, (float)d->i_q_push);
}

/* n samples; speed reference (where it is not a number: no speed control, current i_s_ref), load torque, rotor locked.
   out: n rows with omega, omega_hat, omega_hat_flt, error of the angle, i_d, i_q, torque, start_state, weight, dtheta_hf, |u|, i_q_hat */
void drive_run(const drive_t *d, const int n, const double *omega_ref, const double *i_s_ref, const double *load, const int *locked,
	double *out)
{
	state_t x = {d->psi_m*cos(d->theta_0), d->psi_m*sin(d->theta_0), d->theta_0, d->omega_0};
	double u_a = 0.0, u_b = 0.0, e_a = 0.0, e_b = 0.0, x_d = 0.0, x_q = 0.0, x_w = 0.0;
	unsigned int seed = 1u;
	int k;
	const double scale = d->m_scale*d->u_dc;

	for (k = 0; k < n; k++) {
		double i_d, i_q, i_d_ref, i_q_ref, i_s;
		currents(d, &x, &i_d, &i_q);
		const double i_a = cos(x.theta)*i_d - sin(x.theta)*i_q, i_b = sin(x.theta)*i_d + cos(x.theta)*i_q;
		const double m1 = (1.0 + d->i_gain)*i_a + d->i_noise*noise(&seed) + d->i_offset;
		const double m2 = -0.5*i_a + 0.5*sqrt(3.0)*i_b + d->i_noise*noise(&seed);
		const double a1 = d->i_lsb > 0.0 ? d->i_lsb*floor(m1/d->i_lsb + 0.5) : m1;
		const double a2 = d->i_lsb > 0.0 ? d->i_lsb*floor(m2/d->i_lsb + 0.5) : m2;
		const double i_am = a1, i_bm = (a1 + 2.0*a2)/sqrt(3.0);

		const BEMF_OBSV_IPM_OUTPUT o = observer(d, k == 0, u_a, u_b, i_am, i_bm);

		double *row = out + k*COLUMNS;
		row[0] = x.omega;
		row[1] = o.omega_pu_hat;
		row[2] = o.omega_pu_hat_flt;
		/* theta_hat is for the next sample */
		row[3] = remainder(o.theta_hat - x.theta - d->omega_bez*d->ts*x.omega, 2.0*PI);
		row[4] = i_d;
		row[5] = i_q;
		row[6] = torque(d, &x);
		row[7] = o.start_state;
		row[8] = o.bemf_weight;
		row[9] = o.dtheta_hf;
		row[11] = o.i_q_hat;

		const double w = d->filtered > 0.5 ? o.omega_pu_hat_flt : o.omega_pu_hat;

		/* speed control, current references */
		if (o.start_state < 3.0f) {
			x_w = 0.0;
			i_s = 0.0;
			i_d_ref = 0.0;
			i_q_ref = o.i_q_start;
		} else {
			if (isnan(omega_ref[k])) {
				i_s = sat(i_s_ref[k], d->i_max);
				x_w = i_s;
			} else {
				const double e = omega_ref[k] - w;
				const double y = d->kp*e + x_w;
				i_s = sat(y, d->i_max);
				x_w = x_w + d->ki*d->ts*(e + (i_s - y)/d->kp);
			}
			mtpa(d, i_s, &i_d_ref, &i_q_ref);
		}

		/* current control in the estimated frame */
		const double g = d->omega_c/d->omega_bez;
		const double e_d = i_d_ref - o.i_d_hat, e_q = i_q_ref - o.i_q_hat;
		double u_d = g*d->c_ld*e_d + x_d - w*d->c_lq*o.i_q_hat;
		double u_q = g*d->c_lq*e_q + x_q + w*(d->c_ld*o.i_d_hat + d->c_psi_m);
		const int injection = o.start_state > 0.0f && (o.start_state < 3.0f || fabs(o.omega_pu_hat_flt) < 1.1*d->omega_hf_2);
		const double room = d->u_max - (injection ? d->hf_voltage : 0.0);
		const double u = sqrt(u_d*u_d + u_q*u_q);
		const double r = u > room ? room/u : 1.0;
		u_d = r*u_d;
		u_q = r*u_q;
		row[10] = r*u;
		if (r == 1.0) {
			x_d += d->omega_c*d->c_rs*d->ts*e_d;
			x_q += d->omega_c*d->c_rs*d->ts*e_q;
		}
		u_d += o.u_d_hf*scale;

		/* machine until the next sample with the voltage calculated at the last one */
		if (d->steps > 0.0) {
			step_switches(d, &x, k % 2, u_a + e_a, u_b + e_b, load[k], locked[k]);
		} else {
			step(d, &x, d->ts, u_a + e_a, u_b + e_b, load[k], locked[k]);
		}

		/* the voltage is applied from the next sample: angle in the middle. The compensation of the dead time is not in the voltage
		   that the observer receives */
		dead_time(d->c_dead, d->i_knee, i_am, i_bm, &e_a, &e_b);
		const double angle = o.theta_hat + 0.5*o.omega_pu_hat*d->omega_bez*d->ts;
		u_a = cos(angle)*u_d - sin(angle)*u_q;
		u_b = sin(angle)*u_d + cos(angle)*u_q;
	}
}

/* a rotor that turns at constant speed and regulators that keep the current at zero: the voltage is the back-EMF and a constant, the
   error of the inverter. Until start_state changes; out: the new start_state, time, error of the angle and of the speed */
void listen_run(const drive_t *d, const double u_error_a, const double u_error_b, double *out)
{
	const double h = d->omega_bez*d->ts, dtheta = h*d->omega_0;
	double theta = d->theta_0;
	unsigned int seed = 1u;
	int k;

	for (k = 0; k < 100000; k++, theta += dtheta) {
		const double u_a = d->psi_m*(cos(theta + dtheta) - cos(theta))/h + u_error_a;
		const double u_b = d->psi_m*(sin(theta + dtheta) - sin(theta))/h + u_error_b;
		const double i_a = d->i_noise*noise(&seed), i_b = d->i_noise*noise(&seed);
		const BEMF_OBSV_IPM_OUTPUT o = observer(d, k == 0, u_a, u_b, i_a, i_b);

		out[0] = o.start_state;
		out[1] = k*d->ts;
		out[2] = remainder(o.theta_hat - theta - dtheta, 2.0*PI);
		out[3] = o.omega_pu_hat_flt - d->omega_0;
		if (o.start_state > 0.0f)
			break;
	}
}

/* n samples of u_alpha, u_beta, i_alpha, i_beta in x; p: ts, the parameters of bemf_obsv in its order without the compensation of the
   torque, that it does not use, and u_dc. Returns the number of outputs that are not equal, bit by bit */
int compare_run(const float *p, const int n, const float *x)
{
	int k, different = 0;

	for (k = 0; k < n; k++, x += 4) {
		const BEMF_OBSV_OUTPUT a = bemf_obsv_process_simulink(k == 0, x[0], x[1], x[2], x[3], p[14], p[0], p[1], p[2], p[3], p[4], p[5], p[6],
			p[7], p[8], p[9], p[10], p[11], p[12], 0.0f, p[13]);
		const BEMF_OBSV_IPM_OUTPUT b = bemf_obsv_ipm_process_simulink(k == 0, x[0], x[1], x[2], x[3], p[14], p[0], p[1], p[2], p[3], p[4], p[5],
			p[6], p[7], p[8], p[8], p[9], p[10], p[11], p[12], 0.0f, p[13], 0.0f, 500.0f, 60.0f, 0.1f, 0.2f, 0.5f);
		different += (a.omega_pu_hat != b.omega_pu_hat) + (a.omega_pu_hat_flt != b.omega_pu_hat_flt) + (a.theta_hat != b.theta_hat) +
			(a.psi_r_alpha_hat != b.psi_r_alpha_hat) + (a.psi_r_beta_hat != b.psi_r_beta_hat);
	}
	return different;
}
