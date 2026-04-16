from estimator.utils import circular_wasserstein
from pytest import approx
import numpy as np

def test_circular_wasserstein_identical():
    # Dirac delta at hour 6 (6:00 AM)
    T = 24 * 3600
    grid_size = 24
    w1 = np.zeros(grid_size)
    w1[6] = 1.0
    w2 = w1.copy()
    dist = circular_wasserstein(w1, w2, upper_bound=T)
    assert dist == approx(0, abs=1e-8)

def test_circular_wasserstein_cyclic_shift():
    # Shift Dirac delta from hour 6 to hour 7 (should be zero for perfect circular)
    T = 24 * 3600
    grid_size = 24
    w1 = np.zeros(grid_size)
    w1[6] = 1.0
    w2 = np.roll(w1, 1)  # Shift right by 1 hour
    dist = circular_wasserstein(w1, w2, upper_bound=T)
    # Should be zero for a cyclic Wasserstein
    assert dist == approx(T//24, abs=1e-8)

def test_circular_wasserstein_half_period():
    # Delta at 0 and at 12 (opposite sides of the circle)
    T = 24 * 3600
    grid_size = 24
    w1 = np.zeros(grid_size)
    w2 = np.zeros(grid_size)
    w1[0] = 1.0
    w2[12] = 1.0
    expected = T // 2  # Half the period in seconds (should be maximum possible)
    dist = circular_wasserstein(w1, w2, upper_bound=T)
    assert dist == approx(expected, rel=0.01)

def test_circular_wasserstein_periodic_wrap():
    # Dirac at last hour and first hour (23, 1)
    T = 24 * 3600
    grid_size = 24
    w1 = np.zeros(grid_size)
    w2 = np.zeros(grid_size)
    w1[23] = 1.0
    w2[1] = 1.0
    # Minimal cyclic distance is two hour
    expected = 2 *  T / grid_size  # 1 hour in seconds
    dist = circular_wasserstein(w1, w2,upper_bound=T)
    assert dist == approx(expected, rel=0.01)


def test_circular_wasserstein_uniform_distribution():
    # Uniform distribution across all bins
    T = 24 * 3600
    grid_size = 24
    w1 = np.ones(grid_size) / grid_size
    w2 = np.ones(grid_size) / grid_size
    dist = circular_wasserstein(w1, w2, upper_bound=T)
    assert dist == approx(0, abs=1e-8)

def test_circular_wasserstein_uniform_vs_delta():
    # Uniform vs Dirac at 0
    T = 24 * 3600
    grid_size = 24
    w1 = np.ones(grid_size) / grid_size
    w2 = np.zeros(grid_size)
    w2[0] = 1.0
    dist = circular_wasserstein(w1, w2, upper_bound=T)
    # The mean distance from 0 to all bins on the circle
    expected = T/4
    # For a uniform, it's half the "mean" distance (should be close to T/4)
    assert dist == approx(expected, rel=0.001)

def test_circular_wasserstein_nontrivial_spread():
    # Gaussian-like bump vs. shifted bump
    T = 24 * 3600
    grid_size = 24
    x = np.arange(grid_size)
    mean1 = 6
    mean2 = 10
    std = 2.5
    w1 = np.exp(-0.5 * ((x - mean1)/std) ** 2)
    w1 /= w1.sum()
    w2 = np.exp(-0.5 * ((x - mean2)/std) ** 2)
    w2 /= w2.sum()
    dist = circular_wasserstein(w1, w2, upper_bound=T)
    # Should be close to the circular mean shift (but not exactly)
    expected = min(abs(mean1-mean2), grid_size-abs(mean1-mean2)) * (T/grid_size)
    assert dist == approx(expected, rel=0.2)

def test_circular_wasserstein_lower_bound():
    # Test lower bound of circular Wasserstein distance
    day_seconds = 24 * 3600
    lower_bound = -1
    upper_bound = 1
    T = 2
    grid_size = 24
    w1 = np.zeros(grid_size)
    w2 = np.zeros(grid_size)
    w1[0] = 1.0
    w2[12] = 1.0
    dist = circular_wasserstein(w1, w2, upper_bound=upper_bound, lower_bound=lower_bound) * (day_seconds / 2.0)
    # The lower bound should be half the period
    assert dist == approx(day_seconds/2, rel=0.01)