"""Split-conformal prediction intervals for a synthetic Raman-like regression.

The script contrasts an exchangeable test set with a deliberately shifted
concentration domain. It shows that marginal coverage calibrated on one domain
is not a promise of coverage after distribution shift. The spectra are fully
synthetic and are not measurements of soil or a real Raman instrument.

Run: python 06_conformal_raman_interval_demo.py
Dependencies: numpy, scikit-learn
"""

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def simulate_spectra(n, low, high, seed):
    rng = np.random.default_rng(seed)
    axis = np.linspace(-1.0, 1.0, 180)
    peak_a = np.exp(-0.5 * ((axis + 0.32) / 0.10) ** 2)
    peak_b = np.exp(-0.5 * ((axis - 0.28) / 0.18) ** 2)
    y = rng.uniform(low, high, n)
    offset = rng.normal(0.0, 0.025, n)
    slope = rng.normal(0.0, 0.018, n)
    baseline = offset[:, None] + slope[:, None] * axis[None, :]
    signal = y[:, None] * peak_a + 0.24 * y[:, None] ** 2 * peak_b
    noise_sd = 0.012 + 0.025 * y
    noise = rng.normal(size=(n, axis.size)) * noise_sd[:, None]
    return signal + baseline + noise, y


def metrics(model, X, y, half_width):
    pred = model.predict(X)
    covered = (y >= pred - half_width) & (y <= pred + half_width)
    return float(np.mean(covered)), float(np.mean(np.abs(y - pred)))


def main():
    X_train, y_train = simulate_spectra(320, 0.05, 0.95, seed=11)
    X_cal, y_cal = simulate_spectra(500, 0.05, 0.95, seed=12)
    X_test, y_test = simulate_spectra(1200, 0.05, 0.95, seed=13)
    X_shift, y_shift = simulate_spectra(1200, 1.00, 1.40, seed=14)

    model = make_pipeline(StandardScaler(), Ridge(alpha=2.0))
    model.fit(X_train, y_train)

    # Split conformal uses the held-out calibration residuals, not training
    # residuals. The finite-sample order statistic uses the +1 correction.
    alpha = 0.10
    residuals = np.abs(y_cal - model.predict(X_cal))
    rank = min(int(np.ceil((len(residuals) + 1) * (1 - alpha))), len(residuals))
    half_width = float(np.sort(residuals)[rank - 1])

    iid_coverage, iid_mae = metrics(model, X_test, y_test, half_width)
    shift_coverage, shift_mae = metrics(model, X_shift, y_shift, half_width)
    print("Synthetic Raman-like regression; nominal marginal coverage: 90%")
    print(f"Conformal half-width learned from calibration set: {half_width:.3f}")
    print(f"IID test: coverage={iid_coverage:.3f}, MAE={iid_mae:.3f}")
    print(f"Shifted concentration domain: coverage={shift_coverage:.3f}, MAE={shift_mae:.3f}")
    print("Interpretation: calibration supports the exchangeable test setting;")
    print("the shifted-domain result is diagnostic and has no 90% guarantee.")
    print("These values are synthetic teaching results, not soil-analysis data.")


if __name__ == "__main__":
    main()
