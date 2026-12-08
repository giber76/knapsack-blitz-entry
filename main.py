"""0/1 Knapsack Blitz: exact solver, fastest wins.

Reads a batch of 0/1 knapsack cases from /input/<id>.in and writes one
answer line per case to /output/<id>.out (the kit's RULES.txt overrides the
brief's stdin/stdout with files). Local fallback: a path given as argv[1],
else stdin/stdout.

Method per case (n = usable items, W = capacity, V = total usable value):
  * drop items with weight > W or value 0 (never in an optimum);
  * if every usable item fits, the answer is the sum of values;
  * prune: for each weight w keep only the floor(W/w) highest-value items
    of that weight (an optimum takes at most floor(W/w) of them, and the
    best ones are at least as good -- so the optimum is unchanged);
  * then the cheapest exact method wins:
      - n <= 30 and meet-in-the-middle cheaper than a DP,
      - DP over capacities (n*W small),
      - DP over values (n*V small).
    Both DPs run as SWAR: the whole dp array packed into one Python bigint,
    one lane per capacity/value, so each item costs a handful of C-level
    bigint ops instead of a Python loop over the array.
"""

import os
import sys
from bisect import bisect_right

# ---------------------------------------------------------------- I/O

def find_paths():
    """Return (input_path, output_path) for this run."""
    try:
        names = os.listdir("/input")
    except OSError:
        names = []
    ins = sorted(n for n in names if n.endswith(".in"))
    if ins:
        stem = ins[0][:-3]
        return "/input/" + ins[0], "/output/" + stem + ".out"
    if len(sys.argv) > 1:
        p = sys.argv[1]
        stem = os.path.basename(p)
        if stem.endswith(".in"):
            stem = stem[:-3]
        return p, stem + ".out"
    return None, None


# ---------------------------------------------------------------- SWAR

def _swar_max(a, b, guard, shift):
    """Per-lane max of packed vectors a, b (guard bit clear in both).

    x's guard bit is set where b >= a, and there x's value bits hold b - a,
    so a + (x masked to those lanes) is the max. 7 bigint ops.
    """
    x = (b | guard) - a
    m0 = x & guard
    m = m0 - (m0 >> shift)
    return a + (x & m)


def _swar_min(a, b, guard, shift):
    """Per-lane min of packed vectors a, b (guard bit clear in both).

    x's guard bit is set where a >= b, and there x's value bits hold a - b,
    so a - (x masked to those lanes) is the min. 7 bigint ops.
    """
    x = (a | guard) - b
    m0 = x & guard
    m = m0 - (m0 >> shift)
    return a - (x & m)


def swar_capacity(items, W):
    """DP over capacities: dp[c] = max value with weight <= c. Answer dp[W].

    Lane width 46: values < 2**45 (total value <= 20000 * 1e9 < 2**45),
    guard bit at 45.
    """
    L = 46
    lanes = W + 1
    rep = ((1 << (lanes * L)) - 1) // ((1 << L) - 1)
    guard = rep << (L - 1)
    top = (1 << (lanes * L)) - 1
    shift = L - 1
    p = 0
    for w, v in items:
        s = ((p + v * rep) << (w * L)) & top
        p = _swar_max(p, s, guard, shift)
    return (p >> (W * L)) & ((1 << (L - 1)) - 1)


def swar_value(items, W, V, total_w):
    """DP over values: dp[v] = min weight achieving value v. Answer is the
    largest v with dp[v] <= W.

    Lane width 57: weights < 2**55 (total weight <= 20000 * 1e12 < 2**55),
    guard bit at 56. INF = 2**55.
    """
    L = 57
    lanes = V + 1
    rep = ((1 << (lanes * L)) - 1) // ((1 << L) - 1)
    guard = rep << (L - 1)
    top = (1 << (lanes * L)) - 1
    shift = L - 1
    inf = 1 << 55
    p = inf * rep - inf  # every lane INF except lane 0 (value 0 costs 0)
    for w, v in items:
        # Shifted lanes below v are 0; a min would take them, so fill
        # those lanes with INF (bit 55 of each lane below v).
        low = rep & ((1 << (v * L)) - 1)
        s = (((p + w * rep) << (v * L)) & top) | (inf * low)
        p = _swar_min(p, s, guard, shift)
    # Largest lane whose value <= W. W above the total weight behaves like
    # the total weight (no dp lane exceeds it), so clamp for the compare.
    weff = W if W < total_w else total_w
    x = (p | guard) - (weff + 1) * rep
    g = x & guard
    good = rep & ~(g >> shift)
    return (good.bit_length() - 1) // L


# ---------------------------------------------------------------- Pareto

def pareto(items, W):
    """Frontier of non-dominated (weight, value) pairs, built item by item.

    Safety net for a case that meets none of the DP bounds: always exact,
    fast while the frontier stays small.
    """
    fr = [(0, 0)]
    for w, v in items:
        cand = []
        for fw, fv in fr:
            nw = fw + w
            if nw > W:
                break
            cand.append((nw, fv + v))
        merged = []
        i = j = 0
        nf = len(fr)
        nc = len(cand)
        while i < nf and j < nc:
            fw, fv = fr[i]
            cw, cv = cand[j]
            if fw < cw:
                merged.append(fr[i])
                i += 1
            elif fw > cw:
                merged.append(cand[j])
                j += 1
            else:
                merged.append((fw, fv if fv >= cv else cv))
                i += 1
                j += 1
        if i < nf:
            merged.extend(fr[i:])
        if j < nc:
            merged.extend(cand[j:])
        pr = []
        best = -1
        for fw, fv in merged:
            if fv > best:
                pr.append((fw, fv))
                best = fv
        fr = pr
    return fr[-1][1] if fr else 0


# ---------------------------------------------------------------- MITM
def _gen_half(part, W):
    # Subset sums of one half, pruned to non-dominated (weight, value)
    # pairs. Pruning during generation keeps the list tiny on random data
    # (the final frontier is tens of pairs); the threshold keeps the
    # pathological all-nondominated case from paying a sort per item.
    sums = [(0, 0)]
    for w, v in part:
        sums += [(sw + w, sv + v) for sw, sv in sums if sw + w <= W]
        if len(sums) > 1024:
            sums.sort()
            pr = []
            best = -1
            for sw, sv in sums:
                if sv > best:
                    pr.append((sw, sv))
                    best = sv
            sums = pr
    sums.sort()
    pr = []
    best = -1
    for sw, sv in sums:
        if sv > best:
            pr.append((sw, sv))
            best = sv
    return pr


def mitm(items, W):
    n = len(items)
    h = n // 2
    left = _gen_half(items[:h], W)
    right = _gen_half(items[h:], W)
    rw = [w for w, _ in right]
    rv = [v for _, v in right]
    best = 0
    for w, v in left:
        i = bisect_right(rw, W - w) - 1
        if i >= 0:
            s = v + rv[i]
            if s > best:
                best = s
    return best


# ---------------------------------------------------------------- per case

def solve_case(items, W):
    usable = []
    total_w = 0
    total_v = 0
    for w, v in items:
        if w <= W and v > 0:
            usable.append((w, v))
            total_w += w
            total_v += v
    if not usable:
        return 0
    if total_w <= W:
        return total_v

    # Prune: per weight w keep the floor(W/w) highest-value items.
    by_w = {}
    for w, v in usable:
        by_w.setdefault(w, []).append(v)
    pruned = []
    for w, vs in by_w.items():
        k = W // w
        if len(vs) > k:
            vs.sort(reverse=True)
            vs = vs[:k]
        pruned.extend((w, v) for v in vs)
    usable = pruned

    n = len(usable)
    if n == 1:
        return usable[0][1]
    if n == 2:
        (w1, v1), (w2, v2) = usable
        return v1 + v2 if w1 + w2 <= W else (v1 if v1 > v2 else v2)
    V = 0
    for _, v in usable:
        V += v

    cost_cap = n * (W + 1)
    cost_val = n * (V + 1)
    if n <= 30:
        # MITM: ~2**(n/2) Python-level subset ops; a SWAR lane-op is
        # roughly 10x cheaper, so MITM wins only when clearly smaller.
        cost_mitm = (1 << (n // 2)) + (1 << (n - n // 2))
        if cost_mitm * 10 < (cost_cap if cost_cap < cost_val else cost_val):
            return mitm(usable, W)
    # Cheapest affordable DP first; the other affordable one next.
    if cost_cap <= cost_val and cost_cap <= 2_000_000:
        return swar_capacity(usable, W)
    if cost_val < cost_cap and cost_val <= 2_000_000:
        return swar_value(usable, W, V, total_w)
    if cost_cap <= 2_000_000:
        return swar_capacity(usable, W)
    if cost_val <= 2_000_000:
        return swar_value(usable, W, V, total_w)
    # No bound met (the rules say this cannot happen): Pareto frontier.
    return pareto(usable, W)


# ---------------------------------------------------------------- main

def main():
    in_path, out_path = find_paths()
    if in_path is None:
        raw = sys.stdin.buffer.read()
    else:
        with open(in_path, "rb") as f:
            raw = f.read()
    nums = list(map(int, raw.split()))
    if not nums:
        answers = []
    else:
        t = nums[0]
        idx = 1
        answers = []
        for _ in range(t):
            n = nums[idx]
            W = nums[idx + 1]
            idx += 2
            if n:
                items = [(nums[idx + 2 * i], nums[idx + 2 * i + 1])
                         for i in range(n)]
                idx += 2 * n
            else:
                items = []
            answers.append(str(solve_case(items, W)))
    text = "\n".join(answers)
    if text:
        text += "\n"
    if out_path is None:
        sys.stdout.write(text)
    else:
        d = os.path.dirname(out_path)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(out_path, "w") as f:
            f.write(text)


if __name__ == "__main__":
    main()
