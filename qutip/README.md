# QuTiP: does DRAG shorten the best pi pulse on a transmon?

A transmon qubit is a weakly anharmonic oscillator. So when you drive it with a short pi pulse you drive the transition to the 3rd level, |2>, and leak population out of the qubit. If the pulse is long, T1 and T2 limit the fidelity. So there should be a best pulse length for a simple Gaussian pulse.

DRAG ([Motzoi et al., PRL 103, 110501, 2009](http://link.aps.org/doi/10.1103/PhysRevLett.103.110501)) adds a second quadrature proportional to the time derivative of the first to cancel the leakage, Q(t) = beta dI/dt. The best beta depends on whether you adjust the drive frequency. Here we don't, and theory gives beta = -1/(2 alpha), where alpha is the anharmonicity ([Gambetta et al., PRA 83, 012308, 2011](https://arxiv.org/abs/1011.1949)).

## Hypothesis

For a 3-level transmon with alpha/2pi = -200 MHz and T1 = T2 = 20 us:

1. A Gaussian pi pulse has a best length: shorter and longer pulses lose fidelity.
2. With DRAG, the best length is shorter.
3. With DRAG, the best fidelity is higher.
4. The DRAG coefficient found by the loop is within 25% of -1/(2 alpha) = 0.398 ns.

The loop starts with a 20 ns Gaussian pulse without DRAG. It does not know the theoretical value.

## How it works

| File | What it does |
| --- | --- |
| `run.py` | Creates a boat.dev sandbox, runs the loop there, downloads `results/`, deletes the sandbox |
| `harness/config.json` | The one file the loop edits: pulse length, DRAG coefficient, amplitude scale |
| `harness/eval.py` | Simulates the gate with QuTiP `mesolve` and prints `SCORE:`, the average gate fidelity of an X gate. `--sweep` tests the hypothesis |
| `harness/loop.py` | Research with Flux, then the rounds, then the sweep |

`loop.py` does three things:

1. Research. `loop.py` asks Flux Search for sources to answer each of its questions. Flux Fetch ignores stub pages and block pages. Flux Lineage finds the passages in the pages that answer the question. It writes them to `results/sources.md` with their URLs.
2. Rounds. Each round moves a knob in `config.json` by one step and runs `eval.py`. If the fidelity goes up, the loop keeps the change; if not, it reverts the change. If a knob fails in both directions, the loop uses a smaller step for that knob.
3. Check. `eval.py --sweep` measures the fidelity as a function of pulse length, with and without DRAG, using the best DRAG coefficient the loop found.

The fidelity is the average over the 6 cardinal states of the qubit. There is a free virtual-Z correction. Population left in |2> counts as error.

## Results

All four parts of the hypothesis hold. These numbers are from one boat.dev run on a small sandbox (2 vCPU): 101 s wallclock, 50 s billed, $0.0005. See `results/run.json`.

| Part | Expected | Measured | Verdict |
| --- | --- | --- | --- |
| 1. Gaussian has a best length | a best length inside 4-240 ns | best at 60 ns, F = 0.99771, worse on both sides | held |
| 2. DRAG best length is shorter | shorter than the Gaussian's | 16 ns, against 60 ns | held |
| 3. DRAG best fidelity is higher | higher than the Gaussian's | F = 0.99955, against 0.99771 | held |
| 4. Loop finds the theory coefficient | within 25% of 0.398 ns | 0.400 ns | held |

![Gate error against pulse length](results/sweep.png)

The loop kept 5 of 18 rounds and rejected 13. All rounds are in `results/results.jsonl`:

| Round | Change | Score | Decision |
| --- | --- | --- | --- |
| 0 | start: duration_ns = 20.0, amp_scale = 1.0, drag_beta = 0.0 | 0.992717 | baseline |
| 1 | duration_ns = 24.0 | 0.994690 | kept |
| 2 | drag_beta = 0.4 | 0.999370 | kept |
| 3 | amp_scale = 1.02 | 0.998912 | rejected |
| 4 | duration_ns = 28.0 | 0.999282 | rejected |
| 5 | drag_beta = 0.8 | 0.994486 | rejected |
| 6 | amp_scale = 0.98 | 0.998536 | rejected |
| 7 | duration_ns = 20.0 | 0.999444 | kept |
| 8 | drag_beta = 0.0 | 0.992717 | rejected |
| 9 | amp_scale = 1.01 | 0.999418 | rejected |
| 10 | duration_ns = 16.0 | 0.999480 | kept |
| 11 | drag_beta = 0.6 | 0.996536 | rejected |
| 12 | amp_scale = 0.99 | 0.999114 | rejected |
| 13 | duration_ns = 12.0 | 0.999345 | rejected |
| 14 | drag_beta = 0.2 | 0.996979 | rejected |
| 15 | amp_scale = 1.005 | 0.999545 | kept |
| 16 | duration_ns = 20.0 | 0.999471 | rejected |
| 17 | drag_beta = 0.5 | 0.998737 | rejected |
| 18 | amp_scale = 1.01 | 0.999530 | rejected |

![Gate error per round](results/progress.png)

Round 5 tried beta = 0.8 ns and rejected it. This is the value in Eq. 9 of Motzoi et al. 2009: E_y = -dE_x/dt / Delta. In the paper, this is used with a detuning of the drive, which we don't have in this model. Without a detuning, the "Y-only" correction in Gambetta et al. 2011 (PRA 83, 012308, Eq. 4.36) is Omega_y = -lambda^2 dOmega/dt / (4 Delta). For a transmon, lambda = sqrt(2), so beta = -1/(2 alpha) = 0.398 ns. Both papers use the same sign convention as `eval.py`: H = (I/2) sigma_x + (Q/2) sigma_y, sigma_y = i|1><0| - i|0><1|.

DRAG reduced the error by a factor of about 5 here (2.3e-3 to 4.5e-4 at the best pulse length for each pulse). Motzoi et al. report a factor of about 10. These numbers aren't directly comparable because they are from different settings: the paper uses alpha/2pi = -400 MHz and different pulse settings.

The research step found and read these sources using Flux (passages in `results/sources.md`):

- Motzoi, Gambetta, Rebentrost, Wilhelm, [Simple pulses for elimination of leakage in weakly nonlinear qubits](http://link.aps.org/doi/10.1103/PhysRevLett.103.110501), PRL 103, 110501 (2009)
- Gambetta, Motzoi, Merkel, Wilhelm, [Analytic control methods for high-fidelity unitary operations in a weakly nonlinear oscillator](https://arxiv.org/abs/1011.1949), PRA 83, 012308 (2011)
- [Error per single-qubit gate below 10^-4 in a superconducting qubit](https://arxiv.org/abs/2302.08690) (2023) for typical coherence-limited gate errors

## Run it

You need [uv](https://docs.astral.sh/uv/), a boat.dev API key, and a Flux API key.

```bash
export BOAT_API_KEY=...
export FLUX_API_KEY=...
uv run run.py            # 18 rounds on a small sandbox
```

To run the harness on your own machine instead:

```bash
cd harness
FLUX_API_KEY=... uv run --with qutip --with matplotlib python loop.py 18
```
