# SUMO Learning Lab

A step-by-step SUMO (Simulation of Urban MObility) + Python traffic simulation learning project, progressing from basic concepts to advanced multi-modal grid network simulation.

## Overview

This project is structured as a progressive learning curriculum with 6 phases, each building upon the previous one. Every phase contains self-contained, runnable Python scripts that demonstrate specific SUMO capabilities through TraCI (Traffic Control Interface).

## Project Structure

```
sumo-learning-lab/
├── phase1_basic/                  # Basic SUMO concepts & Python integration
├── phase2_traffic_analysis/       # Traffic flow data collection & analysis
├── phase3_traffic_control/        # Traffic signal control (fixed & adaptive)
├── phase3.1_lane_analysis/        # Multi-lane intersection analysis
├── phase3.2_mixed_traffic/        # Mixed traffic participants simulation
├── phase4_advanced_simulation/    # Complex networks & multi-vehicle types
├── phase4.1_grid_network/         # Parametric grid network generation
├── phase5_visualization/          # Real-time data visualization
├── phase6_optimization/           # Signal optimization & route planning
├── requirements.txt
└── .gitignore
```

## Phases

### Phase 1: Basic
Learn SUMO fundamentals — road network definition (nodes, edges, routes), configuration files, and how to launch/control simulations via Python + TraCI.

```bash
cd phase1_basic
python run.py
```

### Phase 2: Traffic Analysis
Collect real-time traffic data (vehicle count, speed, positions) during simulation and perform statistical analysis. Supports both automatic and manual step-through modes.

```bash
cd phase2_traffic_analysis
python run.py
```

### Phase 3: Traffic Control
Implement traffic signal control strategies at a four-way intersection:
- **Fixed-phase control**: Configurable green/yellow cycle timing
- **Adaptive control**: Dynamic green time allocation based on queue length
- Customizable traffic flow ratios (straight/right/left/U-turn)

```bash
cd phase3_traffic_control
python run.py
```

### Phase 3.1: Lane Analysis
Multi-lane intersection simulation with parameterized lane configurations:
- Left-turn dedicated lane & protected signal phase
- Right-turn dedicated lane
- 8-configuration comparison mode with automated reporting

```bash
cd phase3.1_lane_analysis

# Single run
python run.py --no-gui

# Full comparison (8 configurations)
python run.py --compare --max-steps 2000 --vph 3000
```

### Phase 3.2: Mixed Traffic
Simulate diverse road users at intersections:
- **Vehicle types**: car, small truck, medium truck, bus, bicycle, e-bike, pedestrian
- Physical lane separation (sidewalk / bike lane / motor vehicle lanes)
- Right-turn vs. pedestrian conflict detection
- Customizable vehicle type ratios

```bash
cd phase3.2_mixed_traffic

# Single run
python run.py --no-gui --max-steps 2000

# Comparison mode
python run.py --compare --max-steps 1000 --vph 2400

# Custom vehicle ratios
python run.py --car-ratio 0.5 --truck-small-ratio 0.2 --bus-ratio 0.1 --bike-ratio 0.2
```

### Phase 4: Advanced Simulation
Complex road networks with multiple vehicle types and detailed behavioral analysis.

```bash
cd phase4_advanced_simulation
python run.py
```

### Phase 4.1: Grid Network
Parametric grid network generation with full multi-modal support:
- Configurable R×C grid of intersections
- Road hierarchy (arterial / collector / local)
- Approach lane widening near intersections
- Independent signal controllers with green-wave coordination
- JSON configuration file support

```bash
cd phase4.1_grid_network

# Default 3×3 grid
python run.py

# 4×4 grid, headless mode
python run.py --grid-rows 4 --grid-cols 4 --no-gui --vph 800

# Load config file
python run.py --config configs/example_4x4_protected.json

# Export config template
python run.py --export-config my_config.json
```

### Phase 5: Visualization
Real-time data collection and visualization during simulation using matplotlib — monitor vehicle count, average speed, and other metrics with live-updating charts.

```bash
cd phase5_visualization
python run.py
```

### Phase 6: Optimization
Traffic signal optimization algorithms and vehicle route planning to improve overall traffic efficiency.

```bash
cd phase6_optimization
python run.py
```

## Prerequisites

1. **SUMO**: Install from [sumo.dlr.de](https://sumo.dlr.de/docs/Downloads.php)
2. **Python 3.8+**
3. Ensure SUMO's `bin/` directory is in your system `PATH`

## Installation

```bash
git clone https://github.com/<your-username>/sumo-learning-lab.git
cd sumo-learning-lab
pip install -r requirements.txt
```

### Python Dependencies

```
numpy
pandas
matplotlib
seaborn
```

> **Note**: `traci` and `sumolib` are bundled with SUMO — no separate pip install needed. Just make sure SUMO's `bin/` directory is on your `PATH`.

## Common Features Across Phases

Most phases support these runtime options:

| Feature | Description |
|---------|-------------|
| GUI mode | Default — launches `sumo-gui` for visual simulation |
| `--no-gui` | Headless mode using `sumo` (faster, for batch runs) |
| `--no-auto-run` | Manual step-through mode (s = single step, N = N steps, a = auto, q = quit) |
| `--max-steps N` | Limit simulation to N steps |
| `--step-length T` | Set simulation step length in seconds |

## Learning Path

1. **Phase 1** → SUMO basics: network definition, config files, Python + TraCI
2. **Phase 2** → Data collection: real-time traffic metrics and statistical analysis
3. **Phase 3** → Signal control: fixed timing and adaptive strategies
4. **Phase 3.1** → Lane design: dedicated turn lanes and protected phases
5. **Phase 3.2** → Mixed traffic: multi-modal simulation with pedestrians & cyclists
6. **Phase 4** → Complex networks: multi-vehicle types on larger networks
7. **Phase 4.1** → Grid networks: parametric generation with road hierarchy
8. **Phase 5** → Visualization: real-time charts and data monitoring
9. **Phase 6** → Optimization: signal timing optimization and route planning

## References

- [SUMO Official Documentation](https://sumo.dlr.de/docs/)
- [SUMO TraCI Python API](https://sumo.dlr.de/docs/Python.html)
- [SUMO Tutorials](https://sumo.dlr.de/docs/Tutorials.html)

## License

MIT
