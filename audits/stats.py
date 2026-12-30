"""Small statistics helpers (no third-party dependency)."""
import math
import random


def wilson(k, n, z=1.959964):
    """Wilson score interval for a proportion. Returns (p, lo, hi)."""
    if n == 0:
        return (float("nan"), float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (p, max(0.0, c - h), min(1.0, c + h))


def bootstrap_mean_ci(values, n_boot=10000, seed=20261229, alpha=0.05):
    """Percentile bootstrap interval for a mean over segments."""
    if not values:
        return (float("nan"),) * 3
    rng = random.Random(seed)
    n = len(values)
    means = []
    for _ in range(n_boot):
        s = 0.0
        for _ in range(n):
            s += values[rng.randrange(n)]
        means.append(s / n)
    means.sort()
    return (sum(values) / n, means[int(alpha / 2 * n_boot)], means[int((1 - alpha / 2) * n_boot) - 1])


def bootstrap_ratio_ci(num, den, n_boot=10000, seed=20261229, alpha=0.05):
    """Percentile bootstrap interval for sum(num)/sum(den), resampling segments."""
    rng = random.Random(seed)
    n = len(num)
    vals = []
    for _ in range(n_boot):
        a = b = 0.0
        for _ in range(n):
            j = rng.randrange(n)
            a += num[j]
            b += den[j]
        if b:
            vals.append(a / b)
    vals.sort()
    point = sum(num) / sum(den) if sum(den) else float("nan")
    if not vals:
        return (point, float("nan"), float("nan"))
    return (point, vals[int(alpha / 2 * len(vals))], vals[int((1 - alpha / 2) * len(vals)) - 1])


def pct(x, digits=1):
    return "n/a" if x != x else ("%." + str(digits) + "f%%") % (100 * x)


def cp_upper(k, n, conf=0.95):
    """One-sided Clopper-Pearson upper confidence bound for a proportion
    (k events in n trials), by bisection on the binomial distribution."""
    if n <= 0:
        return 1.0
    if k >= n:
        return 1.0
    alpha = 1.0 - conf

    def cdf(p):
        # P(X <= k) for X ~ Binomial(n, p), summed in log space
        s = 0.0
        lp, lq = math.log(p), math.log1p(-p)
        for i in range(k + 1):
            s += math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq)
        return s

    lo, hi = 1e-15, 1.0 - 1e-12
    for _ in range(100):
        mid = (lo + hi) / 2
        if cdf(mid) > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def cp_interval(k, n, conf=0.95):
    """Two-sided Clopper-Pearson interval, from the one-sided bounds."""
    if n <= 0:
        return (float("nan"), float("nan"))
    one = 1 - (1 - conf) / 2
    hi = cp_upper(k, n, one)
    lo = 0.0 if k == 0 else 1.0 - cp_upper(n - k, n, one)
    return (lo, hi)


def cluster_bootstrap_ratio(clusters, n_boot=5000, seed=20261229, alpha=0.05):
    """Percentile bootstrap interval for sum(num)/sum(den) when the units come
    in clusters (documents). ``clusters`` is a list of (num, den) totals, one
    per cluster; clusters are resampled with replacement."""
    rng = random.Random(seed)
    n = len(clusters)
    tot_n = sum(c[0] for c in clusters)
    tot_d = sum(c[1] for c in clusters)
    point = tot_n / tot_d if tot_d else float("nan")
    if n == 0 or not tot_d:
        return (point, float("nan"), float("nan"))
    vals = []
    for _ in range(n_boot):
        a = b = 0.0
        for _ in range(n):
            x = clusters[rng.randrange(n)]
            a += x[0]
            b += x[1]
        if b:
            vals.append(a / b)
    vals.sort()
    if not vals:
        return (point, float("nan"), float("nan"))
    return (point, vals[int(alpha / 2 * len(vals))], vals[min(len(vals) - 1, int((1 - alpha / 2) * len(vals)))])
