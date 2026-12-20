"""Kinetic Simulator (RK4 Monod kinetics) using Monod kinetics integrated via 4th-order Runge-Kutta (RK4)."""


def simulate_monod_rk4(
    *,
    mu_max: float,
    ks: float,
    y_xs: float,
    y_px: float,
    x0: float,
    s0: float,
    p0: float,
    duration_hours: float,
    dt: float = 0.5,
) -> dict:
    """
    Simulate batch fermentation using Monod kinetics and RK4 integration:
      mu = mu_max * S / (Ks + S)
      dX/dt = mu * X
      dS/dt = -(1 / Yxs) * mu * X
      dP/dt = Ypx * mu * X
    """
    if mu_max <= 0 or ks <= 0 or y_xs <= 0 or y_px < 0:
        raise ValueError("Kinetic constants must satisfy mu_max > 0, Ks > 0, Yxs > 0, Ypx >= 0.")
    if x0 <= 0 or s0 < 0 or p0 < 0:
        raise ValueError("Initial concentrations must satisfy X0 > 0, S0 >= 0, P0 >= 0.")
    if duration_hours <= 0 or dt <= 0 or dt > duration_hours:
        raise ValueError("Simulation duration_hours and dt must be positive with dt <= duration_hours.")

    def derivatives(x: float, s: float, p: float) -> tuple[float, float, float, float]:
        s_eff = max(s, 0.0)
        x_eff = max(x, 0.0)
        mu = (mu_max * s_eff) / (ks + s_eff) if s_eff > 0.0 else 0.0
        dx = mu * x_eff
        ds = -(1.0 / y_xs) * mu * x_eff
        dp = y_px * mu * x_eff
        return dx, ds, dp, mu

    steps = int(round(duration_hours / dt))
    # Cap steps to protect memory/CPU from extreme requests
    if steps > 2000:
        raise ValueError("Too many integration steps; increase dt or reduce duration_hours.")

    t = 0.0
    x, s, p = float(x0), float(s0), float(p0)

    times = [round(t, 4)]
    biomass = [round(x, 4)]
    substrate = [round(s, 4)]
    product = [round(p, 4)]
    peak_mu = derivatives(x, s, p)[3]

    for _ in range(steps):
        k1_x, k1_s, k1_p, mu1 = derivatives(x, s, p)
        k2_x, k2_s, k2_p, _ = derivatives(
            x + 0.5 * dt * k1_x,
            max(s + 0.5 * dt * k1_s, 0.0),
            p + 0.5 * dt * k1_p,
        )
        k3_x, k3_s, k3_p, _ = derivatives(
            x + 0.5 * dt * k2_x,
            max(s + 0.5 * dt * k2_s, 0.0),
            p + 0.5 * dt * k2_p,
        )
        k4_x, k4_s, k4_p, _ = derivatives(
            x + dt * k3_x,
            max(s + dt * k3_s, 0.0),
            p + dt * k3_p,
        )

        x = max(x + (dt / 6.0) * (k1_x + 2.0 * k2_x + 2.0 * k3_x + k4_x), 0.0)
        s = max(s + (dt / 6.0) * (k1_s + 2.0 * k2_s + 2.0 * k3_s + k4_s), 0.0)
        p = max(p + (dt / 6.0) * (k1_p + 2.0 * k2_p + 2.0 * k3_p + k4_p), 0.0)
        t += dt

        peak_mu = max(peak_mu, mu1)
        times.append(round(t, 4))
        biomass.append(round(x, 4))
        substrate.append(round(s, 4))
        product.append(round(p, 4))

    return {
        "parameters": {
            "mu_max": mu_max,
            "ks": ks,
            "y_xs": y_xs,
            "y_px": y_px,
            "x0": x0,
            "s0": s0,
            "p0": p0,
            "duration_hours": duration_hours,
            "dt": dt,
        },
        "time_hours": times,
        "biomass_X": biomass,
        "substrate_S": substrate,
        "product_P": product,
        "summary": {
            "final_X": biomass[-1],
            "final_S": substrate[-1],
            "final_P": product[-1],
            "peak_growth_rate": round(peak_mu, 4),
            "points": len(times),
        },
    }
