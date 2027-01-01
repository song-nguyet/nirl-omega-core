"""4 additional measured engines (26 -> 30): Spearman rank correlation,
FFT spectrum, PCA variance, Markov stationary distribution."""
import numpy as np
import pytest

from nirl_omega.infinity import ENGINE_META, ENGINES
from nirl_omega.infinity import engines as E


def test_thirty_engines_registered():
    assert len(ENGINES) == 30 and len(ENGINE_META) == 30
    for name in ("spearman_correlation", "fft_spectrum", "pca_variance",
                 "markov_stationary"):
        assert name in ENGINES and ENGINE_META[name]["status"] == "tested"


def test_spearman_correlation_monotonic_and_ties():
    x = [1, 2, 3, 4, 5]
    y = [10, 20, 30, 40, 50]
    r = E.spearman_correlation(x, y)
    assert r["rho"] == pytest.approx(1.0)
    assert r["n"] == 5
    rn = E.spearman_correlation(x, [-v for v in y])
    assert rn["rho"] == pytest.approx(-1.0)
    # ties handled by average ranks; repeated ranks still yield valid rho
    rt = E.spearman_correlation([1, 1, 2, 3], [1, 2, 2, 4])
    assert -1.0 <= rt["rho"] <= 1.0
    with pytest.raises(ValueError):
        E.spearman_correlation([1, 2], [1, 2, 3])
    with pytest.raises(ValueError):
        E.spearman_correlation([1], [1])


def test_fft_spectrum_finds_sine_frequency():
    sr = 100.0
    t = np.arange(200) / sr
    signal = np.sin(2 * np.pi * 5 * t)
    out = E.fft_spectrum(signal, sample_rate=sr)
    assert out["dominant_frequency_hz"] == pytest.approx(5.0, abs=0.51)
    assert out["total_power"] > 0
    assert out["n_samples"] == 200
    with pytest.raises(ValueError):
        E.fft_spectrum([1.0, 2.0], sample_rate=0.0)
    with pytest.raises(ValueError):
        E.fft_spectrum([1.0])


def test_pca_variance_and_markov_stationary():
    data = np.array([[1.0, 1.0], [2.0, 2.0], [3.0, 3.0], [4.0, 4.0]])
    p = E.pca_variance(data)
    assert len(p["explained_variance_ratio"]) == 2
    assert sum(p["explained_variance_ratio"]) == pytest.approx(1.0)
    assert p["explained_variance_ratio"][0] > 0.99
    assert p["cumulative_ratio"][-1] == pytest.approx(1.0)
    with pytest.raises(ValueError):
        E.pca_variance([[1.0, 2.0]])
    with pytest.raises(ValueError):
        E.pca_variance([1.0, 2.0, 3.0])

    out = E.markov_stationary([[0.9, 0.1], [0.2, 0.8]])
    assert out["stationary"] == pytest.approx([2 / 3, 1 / 3], abs=1e-9)
    assert out["residual"] < 1e-9
    with pytest.raises(ValueError):
        E.markov_stationary([[0.5, 0.6], [0.2, 0.8]])  # row sum != 1
    with pytest.raises(ValueError):
        E.markov_stationary([[0.5], [0.5]])  # not square
    with pytest.raises(ValueError):
        E.markov_stationary([[-0.1, 1.1], [0.2, 0.8]])
