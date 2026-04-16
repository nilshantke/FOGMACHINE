from dataclasses import dataclass, fields, asdict
from typing import List, Literal

import csv
import io
import simpy
import random
from des4sg.adr import ADR, Depot
from des4sg.environment import MonitoredEnvironment
from des4sg.logging import SimpyLogger
from des4sg.order import Order
from des4sg.simulation_config import SimulationConfig
from des4sg.states import SimulationState, OrderState, OrderStatus
from des4sg.state_records import ADRStateRecord
from des4sg.route_planner import RoutePlanner
from des4sg.simple_route_planner import SimpleRoutePlanner
from des4sg.max_lifetime_penalty_model import MaxLifetimePenaltyModel
from scene_graph_generator.scene_graph import SceneGraph
from des4sg.observation_model import ObservationModel
from des4sg.utils import seconds_to_hour, get_pull_distribution_for_objects
from des4sg.simple_distribution_server import SimpleDistributionServer

import math
import numpy as np
import pandas as pd

from pathlib import Path
import json
import random
from uuid import uuid4

class SimulationManager:
    config: SimulationConfig

    def __init__(self, config_directory: str, output_directory: str = "results") -> None:
        # set config and output variables
        self.config_directory = Path(config_directory)
        self.output_directory = Path(output_directory).joinpath(self.config_directory.name)

        # load config
        with self.config_directory.joinpath('config.json').open() as config_file:
            self.config = SimulationConfig.from_json(config_file.read())

        # setup random number generator
        np.random.seed(self.config.random_seed)
        random.seed(self.config.random_seed)


    def create_simulation(self,
                          name: str,
                          route_planner_class: type = SimpleRoutePlanner,
                          penalty_model_class: type = MaxLifetimePenaltyModel,
                          distribution_server_class: type = SimpleDistributionServer,
                          console_output: bool=True,
                          save_scene_graphs: bool = True,
                          save_adr_states: bool = True,
                          enable_logging: bool = False,
                          random_seed_offset: int = 0,
                          flush_to_disk: bool = False,
                          output_format: Literal['csv', 'parquet'] = 'csv') -> 'Simulation':
        # create an output directory for simulation
        sim_dir = self.output_directory.joinpath(name)
        try:
            sim_dir.mkdir(parents=True, exist_ok=False)
        except OSError:
            if sim_dir.is_dir():
                for file_path in sim_dir.rglob('*'):
                    if file_path.is_file():
                        file_path.unlink()
            else:
                raise

        path_to_scene_graph = self.config_directory.joinpath(self.config.path_to_scene_graph)
        path_to_observation_dependencies = self.config_directory.joinpath(self.config.path_to_observation_dependencies)

        return Simulation(name,
                          sim_dir,
                          self.config,
                          path_to_scene_graph,
                          path_to_observation_dependencies,
                          route_planner_class,
                          penalty_model_class,
                          distribution_server_class,
                          console_output,
                          save_scene_graphs,
                          save_adr_states,
                          enable_logging,
                          random_seed=self.config.random_seed + random_seed_offset,
                          flush_to_disk=flush_to_disk,
                          output_format=output_format)

    def simulation_completed(self, name: str, save_adr_state = True, enable_logging = False) -> bool:
        """Check if a simulation with the given name has been completed."""
        sim_dir = self.output_directory.joinpath(name)
        
        # check if the simulation directory exists
        if not sim_dir.exists():
            return False
        
        # check if the log file exists
        if enable_logging:
            log_file = sim_dir.joinpath('log.csv')
            if not log_file.exists():
                return False
        
        if save_adr_state:
            # check if an output for ADR states exists
            adr_states = [file for file in sim_dir.glob('ADR_*.csv')]
            if len(adr_states) == 0:
                return False
        
        # check if the gt_objects.csv file exists
        gt_objects_file = sim_dir.joinpath('gt_objects.csv')
        if not gt_objects_file.exists():
            return False
        
        # check if the nodes_observed.csv file exists
        nodes_observed_file = sim_dir.joinpath('nodes_observed.csv')
        if not nodes_observed_file.exists():
            return False
        
        # check if the orders.csv file exists
        orders_file = sim_dir.joinpath('orders.csv')
        if not orders_file.exists():
            return False
        
        # if all checks passed, the simulation is considered completed
        return True


class Simulation:
    name: str
    output_directory: Path
    sim_state: SimulationState
    route_planner: RoutePlanner

    def __init__(self,
                 name,
                 output_directory,
                 config,
                 path_to_scene_graph,
                 path_to_observation_dependencies,
                 route_planner_class,
                 penalty_model_class,
                 distribution_server_class,
                 console_output=False,
                 save_scene_graphs=True,
                 save_adr_states=True,
                 enable_logging=False,
                 random_seed: int = None,
                 flush_to_disk: bool = False,
                 output_format: Literal['csv', 'parquet'] = 'csv') -> None:
        self.name = name
        self.output_directory = output_directory
        self.flush_to_disk = flush_to_disk
        self.output_format = output_format
        self.gt_records = []
        self.observed_records = []
        self.observed_arrivals = {}
        self.adr_state_records = {}
        self.order_state_records = {}
        self.nodes_observed_records = {}
        # file handles and writers used in flush_to_disk mode
        self._stream_files = {}
        self._stream_writers = {}
        
        # override random seed if provided
        if random_seed is not None:
            np.random.seed(random_seed)
            random.seed(random_seed)
            self.random_seed = random_seed
        else:
            self.random_seed = config.random_seed

        # create simulation environment
        self.save_ard_states = save_adr_states
        if save_scene_graphs:
            self.env = MonitoredEnvironment(callback=self.save_scene_graphs)
        elif self.save_ard_states:
            # for faster simulation runs without scene graphs as json
            self.env = MonitoredEnvironment(callback=self.save_system_state)
        else:
            #for even faster simulation runs without scene graphs and ADR states
            self.env = MonitoredEnvironment(callback=None)

        self.sim_state = SimulationState(
            config=config,
            time=self.env.now,
            gt_scene_graph=SceneGraph(path_to_scene_graph),
            observed_scene_graph=SceneGraph(path_to_scene_graph)
        )
        # TODO: check if observed_scene_graph is valid (only if json scene graph does not contain information related to semi-static objects)

        # logging
        self.logger = SimpyLogger(self.env, self.output_directory.joinpath('log.csv'), log_to_console=console_output, enable_logging=enable_logging)
        infos = self.sim_state.gt_scene_graph.get_basic_infos()
        for line in infos["node_types_with_quantity"]:
            self.logger.log(line)

        self.penalty_model_gt = penalty_model_class(self)
        self.penalty_model_gt.update_all_penalties(self.sim_state.gt_scene_graph.nodes(data=True))
        self.penalty_model_obs = penalty_model_class(self)
        self.penalty_model_obs.update_all_penalties(self.sim_state.observed_scene_graph.nodes(data=True))

        #observation_model
        self.observation_model = ObservationModel(self, path_to_observation_dependencies)
        #distribution_server
        self.distribution_server = distribution_server_class(self)
        # add resources
        n_adrs_scaled = math.ceil(self.sim_state.config.n_adrs * self.sim_state.config.order_generation_scaling_factor)
        self.depot = Depot(sim=self, gt_scene_graph=self.sim_state.gt_scene_graph, capactiy=n_adrs_scaled)
        self.adrs = [ADR(self, 'ADR_' + str(uuid4()), self.depot, route_planner_class) for _ in range(n_adrs_scaled)]
        for adr in self.adrs:
            self.adr_state_records[adr.state.adr_uuid] = []
        self.order_store = simpy.Store(self.env)

        if self.flush_to_disk:
            self._open_stream_writers()

        # add processes
        self.pull_distribution_for_objects = get_pull_distribution_for_objects(self.sim_state.config)
        self.object_generation_process()

        for order_category in self.sim_state.config.order_categories:
            # building has id and type, example: (""building_('way', 173779243)"", 'university')
            for building in self.sim_state.gt_scene_graph.nodes(data="type"):
                if building[1] in order_category.building_types:
                    self.env.process(self.order_generation_process(building[0], order_category))
                    # self.logger.log("order generation process for " + str(building) + " with category " + order_category.name)
        


    def _open_stream_writers(self):
        """Open buffered CSV writers for all output files. Called once at sim start."""
        _GT_FIELDS = ['id', 'type', 'spawn_time', 'deletion_time', 'parent_node_id', 'footprint']
        _OBS_FIELDS = ['id', 'type', 'spawn_time', 'deletion_time', 'parent_node_id',
                       'footprint', 'last_not_seen_before_arrival', 'last_observed_alive']
        _ORDER_FIELDS = ['order_uuid', 'status', 'time_issued', 'adr_uuid',
                         'expected_completion', 'no_objects_completion',
                         'time_started', 'time_completed', 'time_returned_to_depot']
        _NODES_OBS_FIELDS = ['timestamp', 'observed_nodes']

        def _open(fname, fieldnames):
            fh = open(self.output_directory / fname, 'w', newline='', buffering=65536)
            writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            return fh, writer

        fh, w = _open('gt_objects.csv', _GT_FIELDS)
        self._stream_files['gt'] = fh
        self._stream_writers['gt'] = w

        fh, w = _open('observed_objects.csv', _OBS_FIELDS)
        self._stream_files['obs'] = fh
        self._stream_writers['obs'] = w

        fh, w = _open('orders.csv', _ORDER_FIELDS)
        self._stream_files['orders'] = fh
        self._stream_writers['orders'] = w

        fh, w = _open('nodes_observed.csv', _NODES_OBS_FIELDS)
        self._stream_files['nodes_obs'] = fh
        self._stream_writers['nodes_obs'] = w

        if self.save_ard_states:
            for uuid in self.adr_state_records:
                _ADR_FIELDS = ['timestamp', 'status', 'current_node', 'current_edge',
                               'node_exit_time', 'edge_travel_time', 'path']
                fh, w = _open(f'{uuid}.csv', _ADR_FIELDS)
                self._stream_files[f'adr_{uuid}'] = fh
                self._stream_writers[f'adr_{uuid}'] = w
                # keep only last record for deduplication; list still used as sentinel
                self.adr_state_records[uuid] = []

    def _close_stream_writers(self):
        """Flush and close all open stream file handles."""
        for fh in self._stream_files.values():
            fh.flush()
            fh.close()
        self._stream_files.clear()
        self._stream_writers.clear()

    def _convert_csv_to_parquet(self):
        """Convert all CSV output files to parquet and remove the originals."""
        csv_files = [
            'gt_objects.csv', 'observed_objects.csv', 'orders.csv', 'nodes_observed.csv',
        ] + [f for f in self.output_directory.glob('ADR_*.csv')]

        for csv_path in csv_files:
            path = self.output_directory / csv_path if isinstance(csv_path, str) else csv_path
            if path.exists():
                df = pd.read_csv(path)
                df.to_parquet(path.with_suffix('.parquet'), index=False)
                path.unlink()

    def run(self):
        # store initial state
        self.save_system_state(None)

        # run simulation
        self.env.run(self.sim_state.config.max_time)

        self.logger.close()
        self.save_system_state_as_csv()

    def save_system_state_as_csv(self):
        if self.flush_to_disk:
            # flush remaining in-flight observed_arrivals (objects still alive at sim end)
            for arrival in self.observed_arrivals.values():
                self._stream_writers['obs'].writerow(arrival)
            # flush final order states
            for order_state in self.order_state_records.values():
                self._stream_writers['orders'].writerow(asdict(order_state))
            self._close_stream_writers()
        else:
            # ---------- original in-memory path ----------
            gt_df = pd.DataFrame(self.gt_records)
            for arrival in self.observed_arrivals.values():
                self.observed_records.append(arrival)
            observed_df = pd.DataFrame(self.observed_records)
            if not observed_df.empty:
                observed_df.sort_values(by=['spawn_time'], inplace=True)

            if self.save_ard_states:
                adr_state_dfs = {}
                for key in self.adr_state_records.keys():
                    adr_state_dfs[key] = pd.DataFrame(self.adr_state_records[key])
            orders_list = [self.order_state_records[key] for key in self.order_state_records.keys()]
            orders_df = pd.DataFrame(orders_list)
            nodes_observed_df = pd.DataFrame(list(self.nodes_observed_records.items()), columns=['timestamp', 'observed_nodes'])

            gt_df.to_csv(self.output_directory.joinpath('gt_objects.csv'), index=False)
            if not observed_df.empty:
                observed_df.to_csv(self.output_directory.joinpath('observed_objects.csv'), index=False)
            if self.save_ard_states:
                for key in adr_state_dfs.keys():
                    adr_state_dfs[key].to_csv(self.output_directory.joinpath(str(key) + '.csv'), index=False)
            orders_df.to_csv(self.output_directory.joinpath('orders.csv'), index=False)
            nodes_observed_df.to_csv(self.output_directory.joinpath('nodes_observed.csv'), index=False)

        if self.output_format == 'parquet':
            self._convert_csv_to_parquet()

    def object_generation_process(self):
        '''Generates semi-static objects in the scene graph based on the Type of PoIs, valid parent nodes of the objects and an arrival rate.'''
        #for each POI type, start object spawning processes at each node of the scene graph that has this type
        for poi in self.sim_state.config.pois_for_semi_static_objects:
            for type in poi.types:
                for node_id, data in self.sim_state.gt_scene_graph.nodes(data=True):
                    if data["type"] == type:
                        for object in poi.arriving_objects:
                            if len(object.hourly_arrival_rate) != 24:
                                raise ValueError(f"Hourly arrival rate for {object.type} for POI  must have 24 values, one for each hour of the day.")
                            # start processes for existing objects with exponential arrival rate depending on the time of day
                            self.env.process(self.poi_spawning_process(object, node_id, poi.name, object.arrival_spawn_factor))


        return
    
    def poi_spawning_process(self, object, node_id, poi_name, arrival_spawn_factor):
        '''Spawns semi-static objects at the current time of day based on the hourly arrival rate.'''
        while True:
            #apply thinning to the hourly arrival rate
            max_hourly_rate = max([rate / 3600 for rate in object.hourly_arrival_rate]) #/3600 for arrivals per hour to arrivals per second
            arrival_time = self.sample_arrival_time(max_hourly_rate, [rate / 3600 for rate in object.hourly_arrival_rate])
            yield self.env.timeout(arrival_time)

            # arrival_spawn_factor reduces the share of objects which are spawned in front of PoIs. This can be useful
            # e.g. in the rural context where bicycles are usually parked on private properties instead of side walks.
            if (random.uniform(0.0, 1.0) < arrival_spawn_factor):
                # create a process for the object
                self.env.process(self.create_semi_static_object(object, node_id, poi_name))

    def create_semi_static_object(self, object, node_id, poi_name):
        '''Creates a semi-static object and adds it to the nearest fiting node in the scene graph.'''
        #search for nearest available parent node (distance on edges)
        parent_node, parent_id = self.sim_state.gt_scene_graph.find_nearest_node_with_type(node_id, object.possible_parent_nodes_with_capacity)
        spwan_time = self.env.now

        #yield til the lifetime of the object is over, life_span is exponentially distributed and thinned by other poi arrivals
        deletion_distribution = self.pull_distribution_for_objects[poi_name][object.type] * 1 / object.lifetime
        life_span = self.sample_arrival_time(np.max(deletion_distribution), deletion_distribution)
        max_footprint = self.sim_state.config.objects_footprint[str(object.type)]
        footprint = np.random.uniform(0,max_footprint)

        object_dict = {"id": str(uuid4()), "type": object.type, "lifetime": life_span, "spawn_time": spwan_time, "parent_node_id": parent_id, "footprint": footprint, "expected_lifetime": object.lifetime}

        parent_node["children"].append(object_dict)
        self.penalty_model_gt.update_node_penalty((parent_id, parent_node))

        gt_row = {
            "id": object_dict["id"],
            "type": object.type,
            "spawn_time": spwan_time,
            "deletion_time": spwan_time+life_span,
            "parent_node_id": parent_id,
            "footprint": footprint
        }
        if self.flush_to_disk:
            self._stream_writers['gt'].writerow(gt_row)
        else:
            self.gt_records.append(gt_row)
        self.logger.log(f'Created {object.type} with id {object_dict["id"]} at node {node_id} with type {self.sim_state.gt_scene_graph.nodes[node_id]["type"]} and lifetime of {life_span:.2f} seconds.')
        yield self.env.timeout(life_span)
        # remove object from parent node
        self.logger.log(f'Removing {object.type} with id {object_dict["id"]} from node {parent_node["type"]} after lifetime of {life_span:.2f} seconds.')
        parent_node["children"].remove(object_dict)
        self.penalty_model_gt.update_node_penalty((parent_id, parent_node))
        return
    
    def order_generation_process(self, node_id, order_category):
        if order_category == None:
            self.logger.log("Invalid order category.")
            return
        elif order_category.distribution != "exponential":
            self.logger.log("Unknown order probability distribution.")
            return
        rates = [rate * self.sim_state.config.order_generation_scaling_factor / 3600 for rate in order_category.hourly_rates]
        max_rate = max(rates)

        while True:
            # sample arrival time for next order
            arrival_time = self.sample_arrival_time(max_rate, rates)

            try:
                yield self.env.timeout(arrival_time)

                order = Order(destination=node_id)
                self.logger.log(f'New Order {order.id} from category {order_category.name} with destination node {node_id}.')
                self.order_store.put(order)
                order_state = OrderState(
                    order_uuid=order.id,
                    status=OrderStatus.PENDING,
                    time_issued=self.env.now
                )
                self.sim_state.orders.append(order_state)

                # record order state for csv file saving (written at sim end)
                self.order_state_records[order_state.order_uuid] = order_state

                # trigger order handling
                self.env.process(self.order_handling_process())
            except simpy.Interrupt:
                print('Interrupted')

    def sample_arrival_time(self, max_rate, hourly_rates):
        """
        use the concept of thinning to sample arrival times
        """
        elapsed_time = 0
        thinning_successful = False
        sample_time = self.env.now

        while not thinning_successful:
            
            arrival_time = np.random.exponential(scale=1/max_rate)
            hour = seconds_to_hour(sample_time + elapsed_time + arrival_time) % 24
            rate = hourly_rates[hour]

            if np.random.uniform(0, max_rate) < rate:
                thinning_successful = True
            else:
                elapsed_time += arrival_time

        return elapsed_time + arrival_time
    
    def order_handling_process(self):
        # if no orders are available, return immediately
        if len(self.order_store.items) == 0:
            return

        # wait until ADR available in depot
        adr = yield self.depot.adr_storage.get()

        order = yield self.order_store.get()
        order_state = next((o for o in self.sim_state.orders if o.order_uuid == order.id), None)
        order_state.status = OrderStatus.IN_PROGRESS
        order_state.adr_uuid = adr.state.adr_uuid
        order_state.time_started = self.env.now

        # update order state for csv file saving
        self.order_state_records[order_state.order_uuid] = order_state

        # let adr process order
        yield self.env.process(adr.order_execution_process(order))

    def register_order_completion_estimation(self, order: Order, expected_completion_time: float,
                                             no_objects_completion_time: float):
        order_state = next((o for o in self.sim_state.orders if o.order_uuid == order.id), None)
        order_state.expected_completion = expected_completion_time
        order_state.no_objects_completion = no_objects_completion_time
        self.logger.log(f'Expected completion of Order {order.id} at {order_state.expected_completion:.2f}.'
                        + f' No objects completion would be at {order_state.no_objects_completion:.2f}.')

    def finish_order(self, order: Order):
        order_state = next((o for o in self.sim_state.orders if o.order_uuid == order.id), None)
        order_state.status = OrderStatus.COMPLETED
        order_state.time_completed = self.env.now
        self.logger.log(f'Finished Order {order.id}')

        # update order state for csv file saving
        self.order_state_records[order_state.order_uuid] = order_state

    def register_returned_to_depot(self, order: Order):
        order_state = next((o for o in self.sim_state.orders if o.order_uuid == order.id), None)
        order_state.time_returned_to_depot = self.env.now

    def save_system_state(self, event):
        self.sim_state.time = self.env.now
        self.sim_state.adr_states = [adr.state for adr in self.adrs]
        
        for adr in self.adrs:
            adr_state_record = ADRStateRecord(
                timestamp=self.sim_state.time,
                status=adr.state.status,
                current_node=adr.state.current_node,
                current_edge=adr.state.current_edge,
                node_exit_time=adr.state.node_exit_time,
                edge_travel_time=adr.state.edge_travel_time,
                path=adr.state.path
            )

            # save adr state if it is either the initial state or a new state
            last = (self.adr_state_records[adr.state.adr_uuid][-1]
                    if self.adr_state_records[adr.state.adr_uuid] else None)
            if last is None or not adr_state_record.has_same_state_as(last):
                if self.flush_to_disk and self.save_ard_states:
                    self._stream_writers[f'adr_{adr.state.adr_uuid}'].writerow(asdict(adr_state_record))
                    # keep only the tail for the deduplication check
                    self.adr_state_records[adr.state.adr_uuid] = [adr_state_record]
                else:
                    self.adr_state_records[adr.state.adr_uuid].append(adr_state_record)

    def save_scene_graphs(self, event):
        self.save_system_state(event)
        # saves system state, ground truth scene graph and observed scene graph as json files
        self.sim_state.to_json(self.output_directory)
