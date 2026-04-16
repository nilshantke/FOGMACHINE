from pathlib import Path
from des4sg.simulation_config import SimulationConfig
from des4sg.utils import get_pull_distribution_for_objects
from pytest import approx
import numpy as np

class Parameter:
    def __init__(self):
        self.number_of_daily_bicycle_ways = 28000000
        self.number_of_daily_car_ways = 111000000
        counted_bicycles = 102317
        counted_cars = 357277
        self.work_percentage_of_bicycle = 11734/counted_bicycles
        self.education_percentage_of_bicycle = 6007 / counted_bicycles
        self.retail_percentage_of_bicycle = 22812 / counted_bicycles
        self.laisure_percentage_of_bicycle = 19721 / counted_bicycles
        self.home_percentage_of_bicycles = 42043 / counted_bicycles
        self.work_percentage_of_cars = 61415 / counted_cars
        self.education_percentage_of_cars = 3306 / counted_cars
        self.retail_percentage_of_cars = 106374 / counted_cars
        self.laisure_percentage_of_cars = 41756 / counted_cars
        self.home_percentage_of_cars = 141426 / counted_cars

def test_config():
    params = Parameter()
    # set config and output variables
    config_directory = "configs/bruchsal"
    config_directory = Path(config_directory)
    # load config
    with config_directory.joinpath('config.json').open() as config_file:
        config = SimulationConfig.from_json(config_file.read())
    assert np.mean(config.pois_for_semi_static_objects[0].arriving_objects[1].hourly_arrival_rate) * 24 * config.pois_for_semi_static_objects[0].num_of_buildings == approx(params.number_of_daily_bicycle_ways * params.home_percentage_of_bicycles, rel=0.1)
    assert np.mean(config.pois_for_semi_static_objects[1].arriving_objects[1].hourly_arrival_rate) * 24 * config.pois_for_semi_static_objects[1].num_of_buildings == approx(params.number_of_daily_bicycle_ways * params.work_percentage_of_bicycle, rel=0.1)
    assert np.mean(config.pois_for_semi_static_objects[2].arriving_objects[1].hourly_arrival_rate) * 24 * config.pois_for_semi_static_objects[2].num_of_buildings == approx(params.number_of_daily_bicycle_ways * params.education_percentage_of_bicycle, rel=0.1)
    assert np.mean(config.pois_for_semi_static_objects[3].arriving_objects[1].hourly_arrival_rate) * 24 * config.pois_for_semi_static_objects[3].num_of_buildings == approx(params.number_of_daily_bicycle_ways * params.retail_percentage_of_bicycle, rel=0.1)
    assert np.mean(config.pois_for_semi_static_objects[4].arriving_objects[1].hourly_arrival_rate) * 24 * config.pois_for_semi_static_objects[4].num_of_buildings == approx(params.number_of_daily_bicycle_ways * params.laisure_percentage_of_bicycle, rel=0.1)
    assert np.mean(config.pois_for_semi_static_objects[0].arriving_objects[2].hourly_arrival_rate) * 24 * config.pois_for_semi_static_objects[0].num_of_buildings == approx(params.number_of_daily_car_ways * params.home_percentage_of_cars, rel=0.1)
    assert np.mean(config.pois_for_semi_static_objects[1].arriving_objects[2].hourly_arrival_rate) * 24 * config.pois_for_semi_static_objects[1].num_of_buildings == approx(params.number_of_daily_car_ways * params.work_percentage_of_cars, rel=0.1)
    assert np.mean(config.pois_for_semi_static_objects[2].arriving_objects[2].hourly_arrival_rate) * 24 * config.pois_for_semi_static_objects[2].num_of_buildings == approx(params.number_of_daily_car_ways * params.education_percentage_of_cars, rel=0.1)
    assert np.mean(config.pois_for_semi_static_objects[3].arriving_objects[2].hourly_arrival_rate) * 24 * config.pois_for_semi_static_objects[3].num_of_buildings == approx(params.number_of_daily_car_ways * params.retail_percentage_of_cars, rel=0.1)
    assert np.mean(config.pois_for_semi_static_objects[4].arriving_objects[2].hourly_arrival_rate) * 24 * config.pois_for_semi_static_objects[4].num_of_buildings == approx(params.number_of_daily_car_ways * params.laisure_percentage_of_cars, rel=0.1)


    
    
    
