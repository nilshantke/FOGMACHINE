# Discrete-event Simulation for Scene Graphs

This simulation is based on https://gitlab.kit.edu/kit/ifl/abschlussarbeiten/bachelorarbeiten/501_600/amr_simulation_urban_scenarios/code.


## Description
The discrete-event simulation is used to simulate the operation of autonomous delivery robots (ADRs) which process
logistics tasks in urban areas. The operation area is represented by a (probabilistic) scene graph. During operation,
the robots may take observations to update the current internal scene graph estimation.

## Installation
To run the simulation, installation is not necessary. If you plan to reuse the simulation or any components in another
project, installation is possible with:
```
pip install -e /path/to/des4sg
```

## Usage
First run simulation to generate results:

```
python3 run_sim.py
```

Then run the visualization:
```
python3 vis_sim.py
```
## Config
For a more realistic flow of objects, ensure that each object type has arrivals at all relevant POIs.
For determining the number of adrs needed to manage the orders determined by your configuration you can use the script tools/mean_order_time.py and adjust the path to your resluts folder. It calculates the number of adrs using the mean time an adr needs to process an order and how many orders are generated in the given timeframe. 

### Arrivals
The simulation framework models the appearance of semi-static objects (e.g., bicycles, trashcans, cars) by assigning arrival processes to Points of Interest (POIs). Each POI type (e.g., housing, retail, education) is associated with an arrival distribution that governs how frequently new objects are spawned over time.
The Arrival rates for the POI Types is defined by following Process:
1. Select sources for data: 
    - Arrival rates were parameterized from mobility survey data by grouping trips by arrival time, trip purpose (MOP categories), and main transport mode, normalized as column percentages: https://mobilitaet-in-tabellen.bast.de/login.html?brd
    -The total number of arrivals per day per transport mode was derived from: https://www.mobilitaet-in-deutschland.de/archive/pdf/MiD2017_Ergebnisbericht.pdf
    - number of buildings per poi type in germany:
        - Housing (19957268): https://ergebnisse.zensus2022.de/datenbank/online/statistic/3000G/table/3000G-1010
        - Education (only schools: 42600): https://de.wikipedia.org/wiki/Schule
        - Retail (335000): https://www.ihk.de/blueprint/servlet/resource/blob/5357964/341dab7674658eacd502bd6ad047b4eb/studie-einzelhandel-2021-data.pdf
        - Leisure (food and drinks: 137284): https://www.dehoga-bundesverband.de/zahlen-fakten/anzahl-der-unternehmen/
        - Work (office: 323700, assumtion: same for industrial --> total: 2*323700 ): https://www.dena.de/fileadmin/dena/Publikationen/PDFs/2024/GEFO_Fokusthemen_Buerogebaeude.pdf
    - calculate hourly arrival rate for poi type (every trip with a car/bicycel ends with it parking):
        1. **Share per POI type**  
        $$
        \text{share}_{m,k} = \frac{\text{trips}_{m,k}}{\text{trips}_{m,\text{total}}}
        $$
        where $\text{trips}_{m,k}$ are all trips made with mode $m$ to POI type $k$.

        2. **Daily arrivals per POI building**  
        $$
        \text{daily\_arrivals}_{m,k} = 
        \frac{\text{trips}_{m,\text{total}} \cdot \text{share}_{m,k}}{N_k}
        $$
        where $N_k$ is the number of buildings of POI type $k$.

        3. **Hourly arrival rate per POI building**  
        $$
        \lambda_{m,k}(t) = \text{daily\_arrivals}_{m,k} \cdot f_{p}(t)
        $$
        where $f_{p}(t)$ is the fraction of arrivals for purpose $p$ (mapped to POI type $k$) that occur at time $t$, with  
        $$
        \sum_{t=0}^{23} f_p(t) = 1
        $$
        
