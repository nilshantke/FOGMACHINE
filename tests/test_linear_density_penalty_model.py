import pytest
from unittest.mock import Mock
from des4sg.linear_density_penalty_model import LinearDensityPenaltyModel


@pytest.fixture
def mock_sim():
    sim = Mock()
    sim.sim_state.config.adr_velocity = 1.67  # m/s
    return sim


@pytest.fixture
def model(mock_sim):
    return LinearDensityPenaltyModel(mock_sim)


def test_setup_values(model):
    assert model.walkway_length == 20
    assert model.adr_width == 1.0
    assert model.walkway_width == 1.8
    assert model.available_area == 36.0 - 20.0
    assert model.default_travel_time == 20 / 1.67


def test_additional_travel_time(model):
    ratio = 0.6
    expected_velocity = 1.67 * (1 - ratio)
    expected_travel_time = 20 / expected_velocity
    expected_extra_time = expected_travel_time - model.default_travel_time
    assert pytest.approx(model.get_additional_travel_time(ratio)) == expected_extra_time


def test_get_node_penalty_zero_occupied_area(model):
    node = {
        'children': []
    }
    model.update_node_penalty((123, node))
    penalty = model.get_node_penalty((123, node), node_arrival_timestamp=0)
    assert penalty == 0


def test_get_node_penalty_velocity_ratio_below_1(model):
    node = {
        'children': [
            {'footprint': 5.0}
        ]
    }
    model.update_node_penalty((123, node))
    penalty = model.get_node_penalty((123, node), node_arrival_timestamp=0)

    ratio = 5.0 / (36.0 - 20.0)
    expected_velocity = 1.67 * (1 - ratio)
    expected_travel_time = 20 / expected_velocity
    expected_extra_time = expected_travel_time - model.default_travel_time

    assert penalty == expected_extra_time


def test_get_node_penalty_velocity_ratio_above_1(model):
    # Add multiple children so initial velocity ratio >= 1
    node = {
        'children': [
            # the total footprint of the objects which live longer must be smaller than available_area in this test
            {'footprint': 12.0, 'spawn_time': 0, 'lifetime': 500000},
            {'footprint': 3.0, 'spawn_time': 0, 'lifetime': 500000},
            {'footprint': 8.0, 'spawn_time': 0, 'lifetime': 3}
        ]
    }
    timestamp = 2
    model.update_node_penalty((123, node))
    penalty = model.get_node_penalty((123, node), node_arrival_timestamp=timestamp)
    assert penalty > 1
    assert penalty < 500000 - timestamp


def test_lifetime_sort():
    children = [
        {'spawn_time': 2, 'lifetime': 3},
        {'spawn_time': 1, 'lifetime': 2},
        {'spawn_time': 0, 'lifetime': 5}
    ]
    sorted_children = sorted(children, key=LinearDensityPenaltyModel.lifetime_sort)
    assert sorted_children == [
        {'spawn_time': 1, 'lifetime': 2},  # total = 3
        {'spawn_time': 2, 'lifetime': 3},  # total = 5
        {'spawn_time': 0, 'lifetime': 5}   # total = 5
    ]
