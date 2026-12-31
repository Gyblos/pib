"""Confidence intervals for the benchmarks, without assuming the shape of the data."""
import math
import random


def bootstrap(groups, statistic, rounds=4000, seed=1, level=0.95):
    """(value, low, high): the statistic and its interval, of 95% unless `level` says otherwise. Resamples the groups and then the
    items of each one, because runs of the same task look more alike than runs of different tasks."""
    rng = random.Random(seed)
    values = sorted(
        statistic([rng.choices(g, k=len(g)) for g in (rng.choices(groups, k=len(groups)) if len(groups) > 1 else groups)])
        for _ in range(rounds)
    )
    tail = (1 - level) / 2
    return statistic(groups), values[int(rounds * tail)], values[round(rounds * (1 - tail)) - 1]


def success_interval(groups):
    """(difference, low, high) of the success rates in groups of (passed a, passed b), each group with the same weight.

    The bootstrap alone is too sure of itself with few runs: 3 of 3 against 3 of 3 would give an
    interval of zero width. So this takes the wider of it and the Agresti-Caffo interval, which adds
    one success and one failure to each side."""
    def difference(gs):
        return sum(sum(b - a for a, b in g) / len(g) for g in gs) / len(gs)

    mid, low, high = bootstrap(groups, difference)
    pairs = [p for g in groups for p in g]
    n = len(pairs) + 2
    pa, pb = ((sum(p[i] for p in pairs) + 1) / n for i in (0, 1))
    half = 1.96 * math.sqrt((pa * (1 - pa) + pb * (1 - pb)) / n)
    return mid, min(low, pb - pa - half), max(high, pb - pa + half)


def ratio_text(interval, base, other):
    """`interval` is base / other of something that is better when lower."""
    mid, low, high = interval
    say = lambda v: f"{v:.2f}" if v < 10 else f"{v:.0f}"
    verdict = f"{other} uses less" if low > 1 else f"{other} uses more" if high < 1 else "no clear difference"
    return f"{base} / {other} = {say(mid)}x ({say(low)} to {say(high)}): {verdict}"
