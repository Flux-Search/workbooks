"""Score an MD timestep choice for a TIP3P water box. The loop never edits this file.

    python3 eval.py            # score config.json: SCORE = timestep in fs if the energy drift is
                               # under DRIFT_LIMIT, else 0
    python3 eval.py --sweep    # test the hypothesis: drift against timestep for rigid water, SEEDS
                               # seeds each; writes sweep.json and sweep.png

Each run takes a cubic box of TIP3P water (1.8 nm, about 190 molecules), minimises it, equilibrates
it at 300 K with a Langevin thermostat, then runs constant energy (NVE, velocity Verlet) for NVE_PS
picoseconds. Drift is the slope of a straight-line fit to the total energy, in kT per degree of
freedom per nanosecond. A larger stable timestep gives more simulated time per CPU hour, so the
score is the timestep when |drift| <= DRIFT_LIMIT and 0 when it is not.

Fixed before the first round (the loop cannot change them):
  DRIFT_LIMIT = 0.1 kT/DOF/ns. The GROMACS manual's default drift tolerance is 0.005 kJ/mol/ps per
    particle, about 1 kT/DOF/ns here, and it says real drift "is usually an order of magnitude
    smaller". We take that tenth. See results/sources.md.
  NVE_PS = 50. The OpenMM cookbook says drift in a constant-energy run must be negligible over the
    whole run, so the run is long enough for the fit to beat seed-to-seed noise.
  EXPECTED: the largest stable timestep for rigid water is between 2 and 4 fs. "2 fs is often used
    in simulating rigid models of water" (OSTI 2283867).
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import openmm as mm
from openmm import app, unit

HERE = Path(__file__).parent
BOX_NM = 1.8
TEMPERATURE = 300 * unit.kelvin
NVE_PS = 50.0
DRIFT_LIMIT = 0.1
EXPECTED = (2.0, 4.0)
SEEDS = (1, 2, 3)
SWEEP_FS = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0)
KT = (unit.MOLAR_GAS_CONSTANT_R * TEMPERATURE).value_in_unit(unit.kilojoule_per_mole)

FF = app.ForceField("amber14/tip3p.xml")
_modeller = app.Modeller(app.Topology(), [])
_modeller.addSolvent(FF, boxSize=mm.Vec3(BOX_NM, BOX_NM, BOX_NM) * unit.nanometer, model="tip3p")
TOPOLOGY, POSITIONS = _modeller.topology, _modeller.positions


def build(rigid_water, hydrogen_mass):
    system = FF.createSystem(
        TOPOLOGY, nonbondedMethod=app.PME, nonbondedCutoff=0.85 * unit.nanometer,
        rigidWater=bool(rigid_water), constraints=None, ewaldErrorTolerance=1e-5,
        hydrogenMass=hydrogen_mass * unit.amu if hydrogen_mass > 1.008 else None)
    for f in system.getForces():
        if isinstance(f, mm.NonbondedForce):
            f.setUseSwitchingFunction(True)
            f.setSwitchingDistance(0.75 * unit.nanometer)
    return system


def drift(timestep_fs, rigid_water=1, hydrogen_mass=1.008, seed=1, threads=0):
    """Total-energy drift in kT/DOF/ns of an NVE run, or inf if the run blew up."""
    system = build(rigid_water, hydrogen_mass)
    props = {"Threads": str(threads)} if threads else {}
    platform = mm.Platform.getPlatformByName("CPU")

    eq = mm.LangevinMiddleIntegrator(TEMPERATURE, 1 / unit.picosecond, 0.5 * unit.femtosecond)
    eq.setRandomNumberSeed(seed)
    ctx = mm.Context(system, eq, platform, props)
    ctx.setPositions(POSITIONS)
    mm.LocalEnergyMinimizer.minimize(ctx)
    ctx.setVelocitiesToTemperature(TEMPERATURE, seed)
    eq.step(4000)  # 2 ps
    state = ctx.getState(getPositions=True, getVelocities=True)
    del ctx

    nve = mm.VerletIntegrator(timestep_fs * unit.femtosecond)
    nve.setConstraintTolerance(1e-8)
    ctx = mm.Context(system, nve, platform, props)
    ctx.setPositions(state.getPositions())
    ctx.setVelocities(state.getVelocities())
    every = max(1, round(0.1 / (timestep_fs / 1000)))  # sample every 0.1 ps
    times, energies = [], []
    for k in range(int(NVE_PS * 10) + 1):
        if k:
            nve.step(every)
        s = ctx.getState(getEnergy=True)
        e = (s.getPotentialEnergy() + s.getKineticEnergy()).value_in_unit(unit.kilojoule_per_mole)
        if not np.isfinite(e) or abs(e) > 1e9:
            return float("inf")
        times.append(s.getTime().value_in_unit(unit.nanosecond))
        energies.append(e)
    dof = 3 * system.getNumParticles() - system.getNumConstraints() - 3
    return float(np.polyfit(times, energies, 1)[0] / KT / dof)


def drift_or_inf(*args, **kw):
    """drift(), with a run that blows up (OpenMM raises on NaN coordinates) counted as infinite."""
    try:
        return drift(*args, **kw)
    except mm.OpenMMException:
        return float("inf")


def _job(args):
    dt, seed, cfg = args
    return dt, seed, drift_or_inf(dt, cfg["rigid_water"], cfg["hydrogen_mass"], seed, threads=1)


def sweep(cfg):
    jobs = [(dt, s, cfg) for dt in SWEEP_FS for s in SEEDS]
    with ProcessPoolExecutor(max_workers=os.cpu_count()) as pool:
        results = list(pool.map(_job, jobs))
    rows = []
    for dt in SWEEP_FS:
        d = [r for t, _, r in results if t == dt]
        finite = [x for x in d if np.isfinite(x)]
        rows.append({"timestep_fs": dt, "drifts": [x if np.isfinite(x) else None for x in d],
                     "mean": float(np.mean(finite)) if len(finite) == len(d) else None,
                     "std": float(np.std(finite, ddof=1)) if len(finite) == len(d) else None,
                     "all_pass": all(abs(x) <= DRIFT_LIMIT for x in d),
                     "all_fail": all(not abs(x) <= DRIFT_LIMIT for x in d)})
        print(f"{dt:4.1f} fs  drift {rows[-1]['mean']} +/- {rows[-1]['std']}  seeds {d}")
    # Conserved: every seed passes at this step and every smaller one. Fails: every seed fails.
    conserved = None
    for r in rows:
        if not r["all_pass"]:
            break
        conserved = r["timestep_fs"]
    fails = next((r["timestep_fs"] for r in rows if r["all_fail"]), None)
    verdict = {"drift_limit": DRIFT_LIMIT, "nve_ps": NVE_PS, "seeds": len(SEEDS),
               "expected_largest_stable_fs": list(EXPECTED),
               "conserved_to_at_least_fs": conserved, "fails_by_fs": fails,
               "hypothesis_holds": conserved is not None and EXPECTED[0] <= conserved < EXPECTED[1]}
    print(json.dumps(verdict, indent=1))
    (HERE / "sweep.json").write_text(json.dumps({"config": cfg, "rows": rows, "verdict": verdict},
                                                indent=1))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 4))
    for r in rows:
        for x in r["drifts"]:
            ax.semilogy(r["timestep_fs"], abs(x) if x is not None else 1e3, "o", color="tab:blue",
                        alpha=0.6)
    ok = [r for r in rows if r["mean"] is not None]
    ax.semilogy([r["timestep_fs"] for r in ok], [abs(r["mean"]) for r in ok], "-", color="tab:blue",
                label=f"|mean drift|, {len(SEEDS)} seeds (dots)")
    ax.axhline(DRIFT_LIMIT, color="0.4", ls="--", label=f"limit {DRIFT_LIMIT} kT/DOF/ns")
    ax.axvspan(*EXPECTED, color="tab:orange", alpha=0.15, label="expected boundary")
    ax.set(xlabel="timestep (fs)", ylabel="|energy drift| (kT / DOF / ns)",
           title=f"Rigid TIP3P water, NVE, {NVE_PS:g} ps per run")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(HERE / "sweep.png", dpi=120)


def main():
    cfg = json.loads((HERE / "config.json").read_text())
    if "--sweep" in sys.argv:
        sweep({"rigid_water": 1, "hydrogen_mass": 1.008})  # the hypothesis is about plain rigid water
        return
    d = drift_or_inf(**cfg)
    print(f"drift {d:.4g} kT/DOF/ns (limit {DRIFT_LIMIT})")
    print(f"SCORE: {(cfg['timestep_fs'] if abs(d) <= DRIFT_LIMIT else 0.0):.4f}")


if __name__ == "__main__":
    main()
