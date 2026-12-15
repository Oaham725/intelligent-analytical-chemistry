"""G05 synthetic Raman exercise. Python 3.9+, standard library only."""
import csv
import math
import statistics
from pathlib import Path


def kernel(u, v):
    # RBF in coded units, length 0.8, prior standard deviation 6
    d2 = (u[0]-v[0])**2 + ((u[1]-v[1])/2)**2
    return 36 * math.exp(-d2 / (2 * 0.8**2))


def solve(matrix, rhs):
    # Gauss-Jordan with pivoting for this small positive definite system.
    a = [row[:] + [b] for row, b in zip(matrix, rhs)]
    for i in range(len(a)):
        j = max(range(i, len(a)), key=lambda k: abs(a[k][i]))
        a[i], a[j] = a[j], a[i]
        scale = a[i][i]
        a[i] = [v/scale for v in a[i]]
        for j, row in enumerate(a):
            if j != i:
                a[j] = [v-row[i]*w for v, w in zip(row, a[i])]
    return [row[-1] for row in a]


def predict(data, x):
    k = [kernel(u, x) for u in data]
    cov = [[kernel(u, v) + (i == j) for j, v in enumerate(data)]
           for i, u in enumerate(data)]
    weights = solve(cov, k)
    mu = 18 + sum(w*(u[2]-18) for w, u in zip(weights, data))
    var = 36 - sum(w*z for w, z in zip(weights, k))
    return mu, math.sqrt(max(0, var))


def choose(data, beta=2, cap=12, explore=False):
    seen = {row[:2] for row in data}
    candidates = []
    for t in range(2, 7):
        for p in (1, 1.5, 2, 2.5, 3):
            if (p, t) in seen or p*t > cap:
                continue
            m, s = predict(data, (p, t))
            score = s if explore else m + beta*s
            candidates.append((p, t, m, s, score))
    return max(candidates, key=lambda r: round(r[-1], 8), default=None)


def simulator(p, t):
    a, b = p-2, (t-4)/2
    return 24+a-b-4*a*b-6*a*a-3*b*b


def run():
    with Path(__file__).with_name('raman.csv').open(encoding='utf-8') as source:
        data = [tuple(map(float, r)) for r in list(csv.reader(source))[1:]]
    corners = {(p, t): y for p, t, y in data if p != 2}
    delta = [corners[3, t]-corners[1, t] for t in (2, 6)]
    center = [y for p, t, y in data if (p, t) == (2, 4)]
    print('simple effects, beta_AB:', delta, (delta[1]-delta[0])/4)
    print('center SD, curvature contrast:', statistics.stdev(center),
          statistics.mean(center)-statistics.mean(corners.values()))
    # N(20, 4) prior, known individual observation variance 1
    v = 1/(0.25 + len(center))
    print('posterior mean, SD, predictive SD:', (5+sum(center))*v,
          math.sqrt(v), math.sqrt(v+1))
    for beta in (0, 2, 4):
        print('kappa', beta, 'P,t,mu,sd,UCB:', choose(data, beta))
    print('max SD:', choose(data, explore=True))
    for i in range(3):
        p, t, m, s, score = choose(data)
        y = simulator(p, t)
        print('round', i+1, 'P,t,SNR:', p, t, y)
        data.append((p, t, y))


if __name__ == '__main__':
    run()
