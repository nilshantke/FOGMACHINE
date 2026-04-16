import pytest
import numpy as np
from des4sg.utils import get_pull_distribution_for_objects

# Dummy classes to mock the POI and object structure for the test
class DummyObject:
    def __init__(self, type_, hourly_arrival_rate):
        self.type = type_
        self.hourly_arrival_rate = hourly_arrival_rate

class DummyPOI:
    def __init__(self, name, num_of_buildings, arriving_objects):
        self.name = name
        self.num_of_buildings = num_of_buildings
        self.arriving_objects = arriving_objects

class DummyConfig:
    def __init__(self, pois_for_semi_static_objects):
        self.pois_for_semi_static_objects = pois_for_semi_static_objects

@pytest.fixture
def config():
    # Each POI now gets non-uniform, realistic hourly patterns (24 values each)
    poi1 = DummyPOI(
        name="A",
        num_of_buildings=10,
        arriving_objects=[
            DummyObject(
                type_="bike",
                hourly_arrival_rate=[1, 1, 1, 2, 2, 2, 4, 4, 5, 5, 4, 3, 2, 1, 1, 1, 0, 0, 0, 1, 2, 2, 1, 1]
            )
        ]
    )
    poi2 = DummyPOI(
        name="B",
        num_of_buildings=20,
        arriving_objects=[
            DummyObject(
                type_="bike",
                hourly_arrival_rate=[0, 0, 0, 1, 1, 2, 3, 4, 6, 7, 8, 8, 7, 6, 5, 4, 2, 1, 1, 1, 1, 1, 0, 0]
            )
        ]
    )
    poi3 = DummyPOI(
        name="C",
        num_of_buildings=5,
        arriving_objects=[
            DummyObject(
                type_="bike",
                hourly_arrival_rate=[3, 3, 3, 3, 5, 8, 10, 12, 8, 6, 4, 3, 2, 2, 2, 2, 2, 1, 1, 1, 1, 1, 2, 3]
            )
        ]
    )
    return DummyConfig([poi1, poi2, poi3])

def test_get_pull_distribution_for_objects(config):
    result = get_pull_distribution_for_objects(config)

    # Now compute the expected pull arrays analytically for each hour
    # --- ratios for normalization (building counts) ---
    # For A: 10, B: 20, C: 5

    # For POI "A", sum contributions from B and C
    # - B's contribution to A: array * (20/10) = array * 2.0
    # - C's contribution to A: array * (5/10) = array * 0.5 
    expected_A = (np.array([
        0, 0, 0, 1, 1, 2, 3, 4, 6, 7, 8, 8, 7, 6, 5, 4, 2, 1, 1, 1, 1, 1, 0, 0 # B
    ]) * 2.0) + (np.array([
        3, 3, 3, 3, 5, 8, 10, 12, 8, 6, 4, 3, 2, 2, 2, 2, 2, 1, 1, 1, 1, 1, 2, 3 # C
    ]) * 0.5)
    expected_A = expected_A / np.mean(expected_A)

    # For POI "B", sum contributions from A and C
    # - A's contribution to B: array * (10/20) = array * 0.5 
    # - C's contribution to B: array * (5/20) = array * 0.25
    expected_B = (np.array([
        1, 1, 1, 2, 2, 2, 4, 4, 5, 5, 4, 3, 2, 1, 1, 1, 0, 0, 0, 1, 2, 2, 1, 1 # A
    ]) * 0.5) + (np.array([
        3, 3, 3, 3, 5, 8, 10, 12, 8, 6, 4, 3, 2, 2, 2, 2, 2, 1, 1, 1, 1, 1, 2, 3 # C
    ]) * 0.25)

    expected_B = expected_B / np.mean(expected_B)


    # For POI "C", sum contributions from A and B
    # - A's contribution to C: array * (10/5) = array * 2.0
    # - B's contribution to C: array * (20/5) = array * 4.0
    expected_C = (np.array([
        1, 1, 1, 2, 2, 2, 4, 4, 5, 5, 4, 3, 2, 1, 1, 1, 0, 0, 0, 1, 2, 2, 1, 1 # A
    ]) * 2.0) + (np.array([
        0, 0, 0, 1, 1, 2, 3, 4, 6, 7, 8, 8, 7, 6, 5, 4, 2, 1, 1, 1, 1, 1, 0, 0 # B
    ]) * 4.0)
    expected_C = expected_C / np.mean(expected_C)

    np.testing.assert_allclose(result["A"]["bike"], expected_A)
    np.testing.assert_allclose(result["B"]["bike"], expected_B)
    np.testing.assert_allclose(result["C"]["bike"], expected_C)
    
