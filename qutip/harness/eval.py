"""Score a single-qubit X gate on a 3-level transmon. The loop never edits this file.

    python3 eval.py                # score config.json, print SCORE: <average gate fidelity>
    python3 eval.py --sweep        # test the hypothesis: fidelity against pulse length, with and
                                   # without DRAG; writes sweep.json and sweep.png

Model, in the frame rotating at the qubit frequency, time in ns:
    H(t) = (alpha/2) n(n-1) + (I(t)/2)(a + a^dag) + (Q(t)/2) i(a^dag - a)
I(t) is a Gaussian (sigma = duration/4) scaled to a pi rotation times amp_scale, and
Q(t) = drag_beta * dI/dt (DRAG). T1 and T2 enter as collapse operators.

Score: the average gate fidelity of an X gate in the qubit subspace, from the six cardinal states
(population left in |2> counts as error), after the best free virtual-Z correction.
"""
import json
import sys
from pathlib import Path

import numpy as np
import qutip as qt

HERE = Path(__file__).parent
ALPHA = 2 * np.pi * -0.200   # anharmonicity, rad/ns (-200 MHz)
T1 = T2 = 20_000.0           # ns
N = 3                        # transmon levels kept

a = qt.destroy(N)
n = a.dag() * a
H0 = 0.5 * ALPHA * n * (n - 1)
HX = 0.5 * (a + a.dag())
HY = 0.5j * (a.dag() - a)
gamma_phi = 1 / T2 - 1 / (2 * T1)
C_OPS = [np.sqrt(1 / T1) * a] + ([np.sqrt(2 * gamma_phi) * n] if gamma_phi > 0 else [])

g, e = qt.basis(N, 0), qt.basis(N, 1)
CARDINAL = [g, e, (g + e).unit(), (g - e).unit(), (g + 1j * e).unit(), (g - 1j * e).unit()]
X = g * e.dag() + e * g.dag()
PHASES = np.linspace(-np.pi, np.pi, 3601)


def pulse(duration, amp_scale, beta):
    """I(t) and Q(t) as arrays on a time grid, area of I = pi * amp_scale."""
    t = np.linspace(0, duration, max(201, int(duration * 20)))
    sigma = duration / 4
    shape = np.exp(-((t - duration / 2) ** 2) / (2 * sigma**2))
    shape -= shape[0]                      # start and end at zero
    shape *= np.pi * amp_scale / np.trapezoid(shape, t)
    return t, shape, beta * np.gradient(shape, t)


def fidelity(duration_ns, amp_scale=1.0, drag_beta=0.0):
    t, i_wave, q_wave = pulse(duration_ns, amp_scale, drag_beta)
    H = [H0, [HX, i_wave], [HY, q_wave]]
    outs = [qt.mesolve(H, s * s.dag(), t, C_OPS).final_state.full() for s in CARDINAL]
    targets = [(X * s).full().ravel() for s in CARDINAL]
    # A free virtual Z after the gate: Rz(phi) = diag(1, e^{i phi}, e^{2i phi}). Take the best phi.
    levels = np.arange(N)
    phase = np.exp(1j * np.outer(PHASES, levels))          # (phis, N)
    total = np.zeros(len(PHASES))
    for rho, tgt in zip(outs, targets):
        v = phase.conj() * tgt                              # Rz^dag |target> for every phi
        total += np.einsum("pi,ij,pj->p", v.conj(), rho, v).real
    return float(total.max() / len(CARDINAL))


def main():
    cfg = json.loads((HERE / "config.json").read_text())
    if "--sweep" not in sys.argv:
        print(f"SCORE: {fidelity(**cfg):.6f}")
        return
    durations = [4, 6, 8, 10, 12, 16, 20, 30, 40, 60, 80, 120, 160, 240]
    rows = []
    for d in durations:
        rows.append({"duration_ns": d,
                     "gaussian": fidelity(d, cfg["amp_scale"], 0.0),
                     "drag": fidelity(d, cfg["amp_scale"], cfg["drag_beta"])})
        print(f"{d:5.1f} ns  gaussian {rows[-1]['gaussian']:.6f}  drag {rows[-1]['drag']:.6f}")
    g_best = max(rows, key=lambda r: r["gaussian"])
    d_best = max(rows, key=lambda r: r["drag"])
    theory_beta = -1 / (2 * ALPHA)
    verdict = {
        "gaussian_best_ns": g_best["duration_ns"], "gaussian_best_F": g_best["gaussian"],
        "drag_best_ns": d_best["duration_ns"], "drag_best_F": d_best["drag"],
        "beta_found_ns": cfg["drag_beta"], "beta_theory_ns": round(theory_beta, 4),
        "gaussian_has_interior_optimum": durations[0] < g_best["duration_ns"] < durations[-1],
        "drag_optimum_shorter": d_best["duration_ns"] < g_best["duration_ns"],
        "drag_peak_higher": d_best["drag"] > g_best["gaussian"],
        "beta_within_25pct_of_theory": abs(cfg["drag_beta"] / theory_beta - 1) <= 0.25,
    }
    print(json.dumps(verdict, indent=1))
    (HERE / "sweep.json").write_text(json.dumps({"config": cfg, "rows": rows, "verdict": verdict}, indent=1))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 4))
    for key, label in (("gaussian", "Gaussian"), ("drag", f"DRAG, beta = {cfg['drag_beta']:.3f} ns")):
        ax.semilogy(durations, [1 - r[key] for r in rows], "o-", label=label)
    ax.set(xlabel="pulse length (ns)", ylabel="gate error, 1 - F",
           title="X gate on a transmon: alpha/2pi = -200 MHz, T1 = T2 = 20 us")
    ax.legend()
    fig.tight_layout()
    fig.savefig(HERE / "sweep.png", dpi=120)


if __name__ == "__main__":
    main()
