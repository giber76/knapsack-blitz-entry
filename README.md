# Knapsack Blitz — exact 0/1 knapsack solver

[![make.fun · u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![rank](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/giber76/knapsack-blitz-entry/rank.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![reward](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/giber76/knapsack-blitz-entry/reward.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)

Entry for [0/1 Knapsack Blitz: Fastest Solver Wins](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
on make.fun. One Python 3.13 program, standard library only.

`main.py` reads the batch from `/input/<id>.in` and writes one answer line
per case to `/output/<id>.out` (the kit's RULES.txt overrides the brief's
stdin/stdout with files).

## Method (per case)

- Drop items with weight > W or value 0; if every usable item fits, the
  answer is the sum of values.
- Prune: for each weight `w` keep only the `floor(W/w)` highest-value items
  of that weight (an optimum takes at most that many of them, and the best
  ones are at least as good — the optimum is unchanged).
- Then the cheapest exact method wins:
  - **meet-in-the-middle** for n ≤ 30 (dominated subsets pruned during
    generation, so the halves stay tiny on random data),
  - **DP over capacities** when n·W is small,
  - **DP over values** when n·V is small,
  - **Pareto frontier** as a safety net if a case met none of the bounds.
- Both DPs run as SWAR: the whole dp array packed into one Python bigint,
  one lane per capacity/value, so each item costs a handful of C-level
  bigint ops instead of a Python loop over the array.

## Verification

- 4,000 random small cases vs brute force: 0 mismatches.
- 600 random cases across all six hidden-test shapes vs an independent
  slice-DP reference: 0 mismatches.
- 600 engine cross-checks (SWAR vs slice DP), 200 MITM cross-checks,
  500 Pareto cross-checks: 0 mismatches.
- All 4 public examples pass end-to-end through the file interface.
- Local benchmarks on hidden-suite-shaped cases (this VM): 1,500 small
  cases 15 ms; N=20,000/W=60 10 ms; N=150/W=8,000 22–31 ms; 20 practice
  cases 28 ms; total across all hidden shapes ~150 ms.
