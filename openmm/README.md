# OpenMM: how large a timestep conserves energy for rigid water?

In molecular dynamics (MD), you can use a larger timestep to simulate more time per CPU hour, until the integrator fails to conserve energy. 2 fs is the standard timestep for MD with rigid water models. This workbook measures when energy conservation fails in OpenMM with rigid TIP3P water.

## Hypothesis

The maximum timestep that keeps the energy drift under the limit in a box of rigid TIP3P water in an NVE (constant energy) simulation using velocity Verlet integration is between 2 and 4 fs.

The following choices were fixed in `harness/eval.py` before the first round so that the loop couldn't move the goalposts:

- Drift limit: 0.1 kT per degree of freedom per ns. The [GROMACS manual](https://manual.gromacs.org/current/reference-manual/algorithms/molecular-dynamics.html) recommends a default drift tolerance of 0.005 kJ/mol/ps per particle (about 1 kT/DOF/ns in this system) and states that the actual drift "is usually an order of magnitude smaller". The limit is that tenth.
- Run length: 50 ps NVE simulation for each measurement, preceded by a 2 ps equilibration run at 300 K. The [OpenMM cookbook](https://openmm.github.io/openmm-cookbook/latest/notebooks/tutorials/simulation_parameters.html) says that the drift in a constant energy simulation must be negligible over the whole run.
- Expected answer: between 2 and 4 fs. An [OSTI paper](https://www.osti.gov/biblio/2283867) notes that 2 fs is often used for rigid water models.

## How it works

| File | What it does |
| --- | --- |
| `run.py` | Creates a boat.dev sandbox, runs the loop there, downloads `results/`, deletes the sandbox |
| `harness/config.json` | The one file the loop edits: timestep, rigid or flexible water, hydrogen mass |
| `harness/eval.py` | Runs the simulation and prints `SCORE:`, the timestep if the drift is under the limit and 0 if not. `--sweep` tests the hypothesis |
| `harness/loop.py` | Research with Flux, then the rounds, then the sweep |

Simulate a 1.8 nm box containing ~190 TIP3P water molecules with PME electrostatics, 0.85 nm cutoff with switching function starting at 0.75 nm, and SETTLE for rigid water. Energy drift is the slope of a straight line fit to the total energy.

`loop.py` does the following:

1. Research. For each research question: Flux Search searches for sources, Flux Fetch filters out stub articles and block pages, Flux Lineage extracts passages that answer the question. The sources are written to `results/sources.md` along with their URLs.
2. Rounds. In each round, change one knob in `config.json` by one step and run `eval.py` with one random seed. Accept the change only if the score increases, otherwise revert it.
3. Check. Run `eval.py --sweep`, which tests plain rigid water with timesteps of 1 to 9 fs, with 3 random seeds each (in parallel).

## Results

Falsified: energy is conserved to at least 6 fs and not conserved by 7 fs (both well outside the expected range of 2 to 4 fs).

The following numbers are from a single run on boat.dev using a default sandbox (4 vCPU): 1,495 s start to finish, 1,494 s billed, $0.0149. See `results/run.json`.

| Timestep | Mean drift ± SD (kT/DOF/ns) | Seeds under the limit | Verdict |
| --- | --- | --- | --- |
| 1 fs | -0.0001 ± 0.0001 | 3 of 3 | conserved |
| 2 fs | 0.0004 ± 0.0003 | 3 of 3 | conserved |
| 3 fs | 0.0001 ± 0.0014 | 3 of 3 | conserved |
| 4 fs | -0.0002 ± 0.0006 | 3 of 3 | conserved |
| 5 fs | -0.0033 ± 0.0027 | 3 of 3 | conserved |
| 6 fs | 0.0014 ± 0.0363 | 3 of 3 | conserved |
| 7 fs | 0.31 ± 0.17 | 0 of 3 | fails |
| 8 fs | 3.95 and 4.49; one seed blew up | 0 of 3 | fails |
| 9 fs | all three blew up | 0 of 3 | fails |

A timestep is scored as conserving energy only if all three seeds pass, and as failing to conserve energy only if all three seeds fail. At 6 fs the results vary from -0.027 to 0.042 so the margin to the limit at 6 fs is smaller than at 5 fs, though all three are below the drift limit.

![Energy drift against timestep](results/sweep.png)

The loop reached 5 fs in 12 rounds (accepting 4 rounds, rejecting 8). It changes one knob in turn each round, so it only tried the timestep every third round and ran out of rounds before reaching 6 fs. All rounds are recorded in `results/results.jsonl`:

| Round | Change | Score (fs) | Decision |
| --- | --- | --- | --- |
| 0 | start: timestep_fs = 1.0, rigid_water = 1, hydrogen_mass = 1.008 | 1.0 | baseline |
| 1 | timestep_fs = 2.0 | 2.0 | kept |
| 2 | rigid_water = 0 | 2.0 | rejected: flexible water passed at 2 fs, but the score did not rise |
| 3 | hydrogen_mass = 2.008 | 2.0 | rejected: no gain |
| 4 | timestep_fs = 3.0 | 3.0 | kept |
| 5 | rigid_water = 0 | 0.0 | rejected: flexible water blew up at 3 fs |
| 6 | hydrogen_mass = 2.008 | 3.0 | rejected: no gain |
| 7 | timestep_fs = 4.0 | 4.0 | kept |
| 8 | rigid_water = 0.5 | 4.0 | rejected: no gain (see below) |
| 9 | hydrogen_mass = 1.508 | 4.0 | rejected: no gain |
| 10 | timestep_fs = 5.0 | 5.0 | kept |
| 11 | rigid_water = 0.5 | 5.0 | rejected: no gain (see below) |
| 12 | hydrogen_mass = 1.508 | 5.0 | rejected: no gain |

![Stable timestep per round](results/progress.png)

In rounds 8 and 11 the loop halved the step size of the rigid water switch and tried 0.5. Since `eval.py` considers any non-zero value for the switch to be rigid water, these two rounds were repeats of the rigid water case. `loop.py` has been updated to keep on/off knobs as whole numbers but the results shown here are from the previous version.

The following sources were read with Flux in the research step of this run (passages in `results/sources.md`):

- [Faster Sampling in Molecular Dynamics Simulations with TIP3P-F Water](https://pmc.ncbi.nlm.nih.gov/articles/PMC11672673/): "The default time step of ∼2 fs in classical MD of biomolecules is below the stability limit"
- [Energy drift monitor](https://nvidia.github.io/nvalchemi-toolkit/modules/dynamics/generated/nvalchemi.dynamics.hooks.EnergyDriftMonitorHook.html) documentation for the NVIDIA ALCHEMI toolkit (normalization of drift per atom per timestep).

The drift limit itself was taken from the GROMACS manual (read with Flux Lineage when designing this workbook) as listed above.

## Follow-up

The OSTI paper argues that a small timestep is needed in rigid water to ensure that kinetic energy is equally divided between rotation and translation (which is not measured by energy drift). The rotational and translational temperatures differed by 2 to 5 K in 10 ps test runs at timesteps of 1, 2 and 4 fs but this is within the noise of a 10 ps run. Longer runs would be needed to test this.

## Run it

Requires [uv](https://docs.astral.sh/uv/), boat.dev API key and Flux API key.

```bash
export BOAT_API_KEY=...
export FLUX_API_KEY=...
uv run run.py            # 12 rounds and the sweep on a default sandbox, about 25 minutes
```

To run the harness on your own machine:

```bash
cd harness
FLUX_API_KEY=... uv run --with openmm --with matplotlib python loop.py 12
```
