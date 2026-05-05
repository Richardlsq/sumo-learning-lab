#!/usr/bin/env python3
"""Phase 3.2 - 多交通参与者混合交通模拟

路网结构（netconvert 自动生成人行道和过街横道）:
  lane0=人行道 lane1=非机动车道 lane2=右转专用 lane3-4=直行 lane5=左转专用
  主干道(N/S): 1非机动车 + 1右转专用 + 2直行 + 1左转专用 + 两侧人行道
  支路(E/W):   1非机动车 + 2机动车道(共享) + 两侧人行道

车辆类型:
  小轿车(car) / 小货车(truck_small) / 中货车(truck_medium) / 公交车(bus)
  自行车(bicycle) / 电动车(ebike) / 行人(person)

用法:
  python run.py --no-gui --max-steps 2000
  python run.py --compare --max-steps 1000 --vph 2400
  python run.py --no-auto-run
  python run.py --car-ratio 0.5 --truck-small-ratio 0.2 --bus-ratio 0.1 --bike-ratio 0.2
"""

import os
import sys
import traci
import json
import time
import subprocess
import random

BASE = os.path.dirname(os.path.abspath(__file__)) or "."
NET = f"{BASE}/intersection.net.xml"
ROU = f"{BASE}/intersection.rou.xml"
CFG = f"{BASE}/intersection.sumocfg"

NS_MOTOR = 4
EW_MOTOR = 2
NS_BIKE = 1
EW_BIKE = 1
SIDEWALK_W = 2.5
SIM_DURATION = 3600

PEDESTRIAN_SPEED = 1.34

VEHICLE_TYPES = {
    "car":          {"vClass": "passenger", "length": 5.0,  "maxSpeed": 13.89, "accel": 2.6, "decel": 4.5, "sigma": 0.5, "color": "0,0,1",   "weight": 0.45},
    "truck_small":  {"vClass": "truck",     "length": 6.5,  "maxSpeed": 11.11, "accel": 1.8, "decel": 3.5, "sigma": 0.5, "color": "0,0.6,0", "weight": 0.15},
    "truck_medium": {"vClass": "truck",     "length": 8.5,  "maxSpeed": 9.72,  "accel": 1.2, "decel": 3.0, "sigma": 0.5, "color": "0,0.4,0", "weight": 0.08},
    "bus":          {"vClass": "bus",        "length": 12.0, "maxSpeed": 8.33,  "accel": 1.0, "decel": 2.5, "sigma": 0.3, "color": "0,1,0",   "weight": 0.07},
    "bicycle":      {"vClass": "bicycle",    "length": 1.8,  "maxSpeed": 5.56,  "accel": 1.5, "decel": 3.0, "sigma": 0.3, "color": "1,0.5,0", "weight": 0.12},
    "ebike":        {"vClass": "bicycle",    "length": 1.8,  "maxSpeed": 6.94,  "accel": 2.0, "decel": 3.5, "sigma": 0.3, "color": "1,0.8,0", "weight": 0.13},
}

DEFAULT_VEHICLE_RATIOS = {
    "car": 0.45, "truck_small": 0.15, "truck_medium": 0.08, "bus": 0.07,
    "bicycle": 0.12, "ebike": 0.13,
}

TURN_RULES = {
    "N": {"straight": ("N2S", [3, 4]), "left": ("N2E", [5]), "right": ("N2W", [2])},
    "S": {"straight": ("S2N", [3, 4]), "left": ("S2W", [5]), "right": ("S2E", [2])},
    "E": {"straight": ("E2W", [2, 3]), "left": ("E2S", [3]), "right": ("E2N", [2])},
    "W": {"straight": ("W2E", [2, 3]), "left": ("W2N", [3]), "right": ("W2S", [2])},
}


def generate_files():
    if os.path.exists(NET) and os.path.exists(ROU) and os.path.exists(CFG):
        return

    ns_ttl = NS_MOTOR + NS_BIKE
    ew_ttl = EW_MOTOR + EW_BIKE

    with open(f"{BASE}/nodes.xml", "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<nodes>\n')
        f.write('  <node id="center" x="0" y="0" type="traffic_light"/>\n')
        for nid, x, y in [("north", 0, 200), ("north2", 0, 400),
                           ("south", 0, -200), ("south2", 0, -400),
                           ("east", 200, 0), ("east2", 400, 0),
                           ("west", -200, 0), ("west2", -400, 0)]:
            f.write(f'  <node id="{nid}" x="{x}" y="{y}" type="priority"/>\n')
        f.write('</nodes>\n')

    with open(f"{BASE}/edges.xml", "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<edges>\n')
        for eid, frm, to, nln, spd in [
            ("N_in", "north", "center", ns_ttl, 60), ("S_in", "south", "center", ns_ttl, 60),
            ("E_in", "east", "center", ew_ttl, 40),  ("W_in", "west", "center", ew_ttl, 40),
            ("N_out", "center", "north", ns_ttl, 60), ("S_out", "center", "south", ns_ttl, 60),
            ("E_out", "center", "east", ew_ttl, 40),  ("W_out", "center", "west", ew_ttl, 40),
            ("N_ext", "north2", "north", ns_ttl, 60), ("S_ext", "south2", "south", ns_ttl, 60),
            ("E_ext", "east2", "east", ew_ttl, 40),   ("W_ext", "west2", "west", ew_ttl, 40),
        ]:
            f.write(f'  <edge id="{eid}" from="{frm}" to="{to}" numLanes="{nln}" '
                    f'speed="{spd}" spreadType="center" sidewalkWidth="{SIDEWALK_W}"/>\n')
        f.write('</edges>\n')

    if not os.path.exists(f"{BASE}/connections.xml"):
        with open(f"{BASE}/connections.xml", "w", encoding="utf-8") as f:
            f.write("""<?xml version="1.0" encoding="UTF-8"?>
<connections>
  <connection from="N_in" to="S_out" fromLane="1" toLane="1" dir="s" state="o"/>
  <connection from="N_in" to="S_out" fromLane="3" toLane="3" dir="s" state="o"/>
  <connection from="N_in" to="S_out" fromLane="4" toLane="4" dir="s" state="o"/>
  <connection from="N_in" to="W_out" fromLane="1" toLane="1" dir="r" state="o"/>
  <connection from="N_in" to="W_out" fromLane="2" toLane="2" dir="r" state="o"/>
  <connection from="N_in" to="E_out" fromLane="1" toLane="1" dir="l" state="o"/>
  <connection from="N_in" to="E_out" fromLane="5" toLane="3" dir="l" state="o"/>
  <connection from="S_in" to="N_out" fromLane="1" toLane="1" dir="s" state="o"/>
  <connection from="S_in" to="N_out" fromLane="3" toLane="3" dir="s" state="o"/>
  <connection from="S_in" to="N_out" fromLane="4" toLane="4" dir="s" state="o"/>
  <connection from="S_in" to="E_out" fromLane="1" toLane="1" dir="r" state="o"/>
  <connection from="S_in" to="E_out" fromLane="2" toLane="2" dir="r" state="o"/>
  <connection from="S_in" to="W_out" fromLane="1" toLane="1" dir="l" state="o"/>
  <connection from="S_in" to="W_out" fromLane="5" toLane="3" dir="l" state="o"/>
  <connection from="E_in" to="W_out" fromLane="1" toLane="1" dir="s" state="o"/>
  <connection from="E_in" to="W_out" fromLane="2" toLane="2" dir="s" state="o"/>
  <connection from="E_in" to="W_out" fromLane="3" toLane="3" dir="s" state="o"/>
  <connection from="E_in" to="N_out" fromLane="1" toLane="1" dir="r" state="o"/>
  <connection from="E_in" to="N_out" fromLane="2" toLane="2" dir="r" state="o"/>
  <connection from="E_in" to="N_out" fromLane="2" toLane="3" dir="r" state="o"/>
  <connection from="E_in" to="S_out" fromLane="1" toLane="1" dir="l" state="o"/>
  <connection from="E_in" to="S_out" fromLane="3" toLane="5" dir="l" state="o"/>
  <connection from="W_in" to="E_out" fromLane="1" toLane="1" dir="s" state="o"/>
  <connection from="W_in" to="E_out" fromLane="2" toLane="2" dir="s" state="o"/>
  <connection from="W_in" to="E_out" fromLane="3" toLane="3" dir="s" state="o"/>
  <connection from="W_in" to="S_out" fromLane="1" toLane="1" dir="r" state="o"/>
  <connection from="W_in" to="S_out" fromLane="2" toLane="2" dir="r" state="o"/>
  <connection from="W_in" to="S_out" fromLane="2" toLane="3" dir="r" state="o"/>
  <connection from="W_in" to="N_out" fromLane="1" toLane="1" dir="l" state="o"/>
  <connection from="W_in" to="N_out" fromLane="3" toLane="5" dir="l" state="o"/>
</connections>
""")

    result = subprocess.run([
        "netconvert",
        "--node-files", f"{BASE}/nodes.xml",
        "--edge-files", f"{BASE}/edges.xml",
        "--connection-files", f"{BASE}/connections.xml",
        "--output-file", NET,
        "--tls.guess", "true",
        "--tls.green.time", "30",
        "--no-turnarounds", "true",
        "--sidewalks.guess", "true",
        "--crossings.guess", "true",
    ], capture_output=True, text=True)
    if result.returncode != 0:
        print(f"netconvert error:\n{result.stderr}")
        sys.exit(1)

    with open(ROU, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<routes>\n')
        for vt_id, vt in VEHICLE_TYPES.items():
            shape = "bicycle" if vt["vClass"] == "bicycle" else "passenger"
            f.write(f'  <vType id="{vt_id}" vClass="{vt["vClass"]}" '
                    f'length="{vt["length"]}" maxSpeed="{vt["maxSpeed"]}" '
                    f'accel="{vt["accel"]}" decel="{vt["decel"]}" '
                    f'sigma="{vt["sigma"]}" color="{vt["color"]}" '
                    f'guiShape="{shape}"/>\n')
        f.write(f'  <vType id="pedestrian" vClass="pedestrian" width="0.48" length="0.30" '
                f'maxSpeed="{PEDESTRIAN_SPEED}" color="0.8,0.2,0.8"/>\n')
        for r in ["N2S N_in S_out", "S2N S_in N_out", "E2W E_in W_out", "W2E W_in E_out",
                  "N2W N_in W_out", "W2S W_in S_out", "S2E S_in E_out", "E2N E_in N_out",
                  "N2E N_in E_out", "E2S E_in S_out", "S2W S_in W_out", "W2N W_in N_out"]:
            rid, edges = r.split(" ", 1)
            f.write(f'  <route id="{rid}" edges="{edges}"/>\n')
        f.write('</routes>\n')

    with open(CFG, "w", encoding="utf-8") as f:
        f.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<configuration>\n'
                f'  <input><net-file value="intersection.net.xml"/>'
                f'<route-files value="intersection.rou.xml"/></input>\n'
                f'  <time><begin value="0"/><end value="{SIM_DURATION}"/></time>\n'
                f'</configuration>\n')


def get_motor_lanes(direction, turn_type, ltl, rtl):
    """N/S 车道已物理分离(lane2=右转,lane3-4=直行,lane5=左转),rtl/ltl仅用于E/W"""
    base = list(TURN_RULES[direction][turn_type][1])
    if direction in ("E", "W"):
        if turn_type == "right" and rtl:
            return [2]
        if turn_type == "left" and ltl:
            return [3]
        if rtl and turn_type != "right":
            base = [l for l in base if l != 2]
        if ltl and turn_type != "left":
            base = [l for l in base if l != 3]
    return base


def setup_lane_restrictions():
    ns_edges = ["N_in", "N_out", "N_ext", "S_in", "S_out", "S_ext"]
    ew_edges = ["E_in", "E_out", "E_ext", "W_in", "W_out", "W_ext"]

    for eid in ns_edges:
        for lane_idx in range(2, NS_MOTOR + 2):
            lid = f"{eid}_{lane_idx}"
            try:
                traci.lane.setDisallowed(lid, ["bicycle"])
            except Exception:
                pass
        bike_lid = f"{eid}_1"
        try:
            traci.lane.setAllowed(bike_lid, ["bicycle"])
            traci.lane.setDisallowed(bike_lid, ["passenger", "truck", "bus", "trailer", "motorcycle"])
        except Exception:
            pass

    for eid in ew_edges:
        for lane_idx in range(2, EW_MOTOR + 2):
            lid = f"{eid}_{lane_idx}"
            try:
                traci.lane.setDisallowed(lid, ["bicycle"])
            except Exception:
                pass
        bike_lid = f"{eid}_1"
        try:
            traci.lane.setAllowed(bike_lid, ["bicycle"])
            traci.lane.setDisallowed(bike_lid, ["passenger", "truck", "bus", "trailer", "motorcycle"])
        except Exception:
            pass


def select_vehicle_type(ratios):
    r = random.random()
    cumulative = 0.0
    motor_types = ["car", "truck_small", "truck_medium", "bus"]
    bike_types = ["bicycle", "ebike"]

    all_types = list(VEHICLE_TYPES.keys())
    motor_ratio = sum(ratios.get(t, VEHICLE_TYPES[t]["weight"]) for t in motor_types)
    bike_ratio = sum(ratios.get(t, VEHICLE_TYPES[t]["weight"]) for t in bike_types)

    if r < motor_ratio:
        r2 = r / motor_ratio if motor_ratio > 0 else 0
        per_motor = {t: ratios.get(t, VEHICLE_TYPES[t]["weight"]) / motor_ratio for t in motor_types}
        cumulative = 0.0
        for vt in motor_types:
            cumulative += per_motor.get(vt, 0)
            if r2 <= cumulative:
                return vt
        return motor_types[-1]
    else:
        r2 = (r - motor_ratio) / bike_ratio if bike_ratio > 0 else 0
        per_bike = {t: ratios.get(t, VEHICLE_TYPES[t]["weight"]) / bike_ratio for t in bike_types}
        cumulative = 0.0
        for vt in bike_types:
            cumulative += per_bike.get(vt, 0)
            if r2 <= cumulative:
                return vt
        return bike_types[-1]


def spawn_motor_vehicles(vph, ratio, step_len, step, spawned, ltl, rtl, ns_fr, vehicle_ratios):
    vph_ns = vph * ns_fr
    vph_ew = vph * (1 - ns_fr)
    vph_per = {"N": vph_ns / 2, "S": vph_ns / 2, "E": vph_ew / 2, "W": vph_ew / 2}

    for d in ["N", "S", "E", "W"]:
        for tt, rr in ratio.items():
            v = vph_per[d] * rr
            if v <= 0:
                continue
            ps = max(1, int(3600.0 / v / step_len))
            if step % ps == 0:
                vt_id = select_vehicle_type(vehicle_ratios)
                if vt_id in ("bicycle", "ebike"):
                    continue
                rid = TURN_RULES[d][tt][0]
                vid = f"{d}_{tt}_{vt_id}_{step}"
                if vid not in spawned:
                    try:
                        lanes = get_motor_lanes(d, tt, ltl, rtl)
                        traci.vehicle.add(vid, rid, typeID=vt_id, departLane=str(lanes[step % len(lanes)]))
                        spawned.add(vid)
                    except Exception:
                        pass


def spawn_bikes(vph, step_len, step, spawned, ns_fr, vehicle_ratios):
    bike_vph = vph * 0.18
    vph_ns = bike_vph * ns_fr
    vph_ew = bike_vph * (1 - ns_fr)
    vph_per = {"N": vph_ns / 2, "S": vph_ns / 2, "E": vph_ew / 2, "W": vph_ew / 2}

    bike_lane_idx = {"N": 1, "S": 1, "E": 1, "W": 1}
    bike_routes = {"N": ["N2S", "N2W", "N2E"], "S": ["S2N", "S2E", "S2W"],
                   "E": ["E2W", "E2N", "E2S"], "W": ["W2E", "W2S", "W2N"]}

    bike_types = ["bicycle", "ebike"]
    bike_ratio_total = sum(vehicle_ratios.get(t, VEHICLE_TYPES[t]["weight"]) for t in bike_types)

    for d in ["N", "S", "E", "W"]:
        for bt in bike_types:
            bw = vehicle_ratios.get(bt, VEHICLE_TYPES[bt]["weight"]) / bike_ratio_total if bike_ratio_total > 0 else 0.5
            v = vph_per[d] * bw
            if v <= 0:
                continue
            ps = max(1, int(3600.0 / v / step_len))
            if step % ps == 0:
                rid = bike_routes[d][step % 3]
                vid = f"{d}_{bt}_{step}"
                if vid not in spawned:
                    try:
                        traci.vehicle.add(vid, rid, typeID=bt, departLane=str(bike_lane_idx[d]))
                        spawned.add(vid)
                    except Exception:
                        pass


def spawn_pedestrians(ped_vph, step_len, step, spawned, rtl):
    if ped_vph <= 0:
        return
    ps = max(1, int(3600.0 / ped_vph / step_len))
    if step % ps != 0:
        return

    ped_sidewalks = {
        "N": "N_in",
        "S": "S_in",
        "E": "E_in",
        "W": "W_in",
    }

    ped_routes = [
        ("N", "E"),
        ("N", "W"),
        ("S", "E"),
        ("S", "W"),
        ("E", "N"),
        ("E", "S"),
        ("W", "N"),
        ("W", "S"),
    ]

    idx = step % len(ped_routes)
    from_d, to_d = ped_routes[idx]

    from_edge = ped_sidewalks[from_d]
    to_edge = ped_sidewalks[to_d]

    pid = f"ped_{step}_{from_d}{to_d}"
    if pid in spawned:
        return

    arr_pos = 140.0 if to_d in ("E", "W") else 160.0

    try:
        traci.person.add(pid, from_edge, 8.0, typeID="pedestrian")
        traci.person.appendWalkingStage(pid, [from_edge, to_edge], arr_pos)
        spawned.add(pid)
    except Exception as e:
        pass


def apply_signal_phase(tls_id, step, step_len, ltp, rtl):
    """信号灯控制

    车道布局: lane0=人行道 lane1=非机动车 lane2=右转专用 lane3-4=直行 lane5=左转专用
    受控 linkIndex (0-29车辆, 30-33行人过街):
      N_in: 0=右(非) 1=直(非) 2=左(非)  3=右(机)  4-5=直(机)  6=左(机)
      E_in: 7=右(非) 8=直(非) 9=左(非)  10-11=右(机)  12-13=直(机)  14=左(机)
      S_in: 15=右(非) 16=直(非) 17=左(非)  18=右(机)  19-20=直(机)  21=左(机)
      W_in: 22=右(非) 23=直(非) 24=左(非)  25-26=右(机)  27-28=直(机)  29=左(机)
      过街: 30-33
    """
    n = len(traci.trafficlight.getControlledLinks(tls_id))
    CROSSINGS = [30, 31, 32, 33]

    ns_all = [0,1,3,4,5, 15,16,18,19,20] + CROSSINGS
    ns_left = [2,6,17,21]
    ew_all = [7,8,10,11,12,13, 22,23,25,26,27,28] + CROSSINGS
    ew_left = [9,14,24,29]

    if ltp:
        left_steps = int(10 / step_len)
        thru_steps = int(28 / step_len)
        yel_steps  = int(3 / step_len)
        cycle = (left_steps + thru_steps + yel_steps) * 2
        pos = step % cycle

        if pos < left_steps:
            _set_phase(tls_id, n, G=ns_left)
        elif pos < left_steps + thru_steps:
            _set_phase(tls_id, n, G=ns_all)
        elif pos < left_steps + thru_steps + yel_steps:
            _set_phase(tls_id, n, y=ns_all + ns_left)
        elif pos < left_steps * 2 + thru_steps + yel_steps:
            _set_phase(tls_id, n, G=ew_left)
        elif pos < left_steps * 2 + thru_steps * 2 + yel_steps:
            _set_phase(tls_id, n, G=ew_all)
        else:
            _set_phase(tls_id, n, y=ew_all + ew_left)
    else:
        green_steps = int(30 / step_len)
        yel_steps = int(3 / step_len)
        cycle = (green_steps + yel_steps) * 2
        pos = step % cycle

        if pos < green_steps:
            _set_phase(tls_id, n, G=ns_all, g=ns_left)
        elif pos < green_steps + yel_steps:
            _set_phase(tls_id, n, y=ns_all + ns_left)
        elif pos < green_steps * 2 + yel_steps:
            _set_phase(tls_id, n, G=ew_all, g=ew_left)
        else:
            _set_phase(tls_id, n, y=ew_all + ew_left)

    if rtl:
        pass


def _set_phase(tls_id, n, G=None, g=None, y=None):
    state = ["r"] * n
    for indices, char in [(G, "G"), (g, "g"), (y, "y")]:
        if indices:
            for i in indices:
                if i < n:
                    state[i] = char
    traci.trafficlight.setRedYellowGreenState(tls_id, "".join(state))


def collect_metrics():
    veh_ids = traci.vehicle.getIDList()
    pers_ids = traci.person.getIDList()
    total_wait = 0.0
    total_speed = 0.0
    stopped = 0
    bike_wait = 0.0
    bike_n = 0
    motor_wait = 0.0
    motor_n = 0

    for vid in veh_ids:
        try:
            vt = traci.vehicle.getTypeID(vid)
            w = traci.vehicle.getWaitingTime(vid)
            s = traci.vehicle.getSpeed(vid)
            if vt in ("bicycle", "ebike"):
                bike_wait += w
                bike_n += 1
            else:
                motor_wait += w
                motor_n += 1
            total_wait += w
            total_speed += s
            if s < 0.1:
                stopped += 1
        except Exception:
            pass

    ped_wait = 0.0
    ped_at_crossing = 0
    for pid in pers_ids:
        try:
            ped_wait += traci.person.getWaitingTime(pid)
            stage = traci.person.getStage(pid)
            if stage.type == 2:
                ped_at_crossing += 1
        except Exception:
            pass

    nv = max(len(veh_ids), 1)
    np = len(pers_ids)
    return {
        "vehicles": len(veh_ids), "pedestrians": np,
        "ped_at_crossing": ped_at_crossing,
        "total_wait": total_wait, "avg_wait": total_wait / nv,
        "motor_avg_wait": motor_wait / max(motor_n, 1),
        "bike_avg_wait": bike_wait / max(bike_n, 1),
        "ped_avg_wait": ped_wait / max(np, 1),
        "avg_speed": total_speed / nv,
        "stopped": stopped, "stop_ratio": stopped / nv,
    }


def run_simulation(name, gui, step_len, max_steps, vph, ped_vph, ratio,
                   ltl, ltp, rtl, auto_run=True, quit_on_end=True,
                   ns_fr=0.7, collect=True, vehicle_ratios=None):
    if vehicle_ratios is None:
        vehicle_ratios = DEFAULT_VEHICLE_RATIOS.copy()

    sb = "sumo-gui" if gui else "sumo"
    if os.system(f"{sb} --version >nul 2>&1") != 0:
        print("SUMO not found"); return None

    args = [sb, "-c", CFG, "--step-length", str(step_len),
            "--begin", "0", "--end", str(max_steps * step_len), "--start"]
    if not quit_on_end:
        args.append("--quit-on-end")
    traci.start(args)

    setup_lane_restrictions()

    print(f"\n{'='*60}\n  配置: {name}\n  左专={ltl} 左保={ltp} 右专={rtl}"
          f"\n  机动车={vph}vph 行人={ped_vph}vph  步数={max_steps}"
          f"\n  车辆比例: {', '.join(f'{k}={v:.0%}' for k,v in vehicle_ratios.items())}"
          f"\n  模式: {'自动' if auto_run else '手动步进'}\n{'='*60}")

    tls_list = traci.trafficlight.getIDList()
    if not tls_list:
        print("ERROR: no TL"); traci.close(); return None
    tls_id = tls_list[0]

    spawned_v = set()
    spawned_p = set()
    metrics_log = []
    cum_d = 0
    cum_a = 0

    if auto_run:
        for step in range(max_steps):
            traci.simulationStep()
            spawn_motor_vehicles(vph, ratio, step_len, step, spawned_v, ltl, rtl, ns_fr, vehicle_ratios)
            spawn_bikes(vph, step_len, step, spawned_v, ns_fr, vehicle_ratios)
            spawn_pedestrians(ped_vph, step_len, step, spawned_p, rtl)
            apply_signal_phase(tls_id, step, step_len, ltp, rtl)
            cum_d += traci.simulation.getDepartedNumber()
            cum_a += traci.simulation.getArrivedNumber()

            if step % 200 == 0 and collect:
                m = collect_metrics()
                m["step"] = step; m["departed"] = cum_d; m["arrived"] = cum_a
                metrics_log.append(m)
                ct = traci.simulation.getTime()
                print(f"  [t={ct:6.1f}s step={step:5d}] "
                      f"车={m['vehicles']:3d} 人={m['pedestrians']:2d} "
                      f"等={m['avg_wait']:4.1f}s 速={m['avg_speed']:4.1f}m/s")
    else:
        print("  命令: s/回车=单步 | N=跑N步 | a=自动 | q=退出\n")
        cs = 0
        while cs < max_steps:
            try:
                cmd = input("命令> ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print("\n  中断"); break
            if cmd == 'q':
                print("  退出"); break
            elif cmd == 's' or cmd == '':
                _do_step(cs, vph, ped_vph, ratio, step_len, spawned_v, spawned_p, ltl, rtl, ns_fr, tls_id, step_len, ltp, vehicle_ratios)
                cs += 1; _print_brief(cs)
                cum_d += traci.simulation.getDepartedNumber()
                cum_a += traci.simulation.getArrivedNumber()
            elif cmd.isdigit():
                n = min(int(cmd), max_steps - cs)
                for _ in range(n):
                    _do_step(cs, vph, ped_vph, ratio, step_len, spawned_v, spawned_p, ltl, rtl, ns_fr, tls_id, step_len, ltp, vehicle_ratios)
                    cs += 1
                _print_brief(cs)
                cum_d += traci.simulation.getDepartedNumber()
                cum_a += traci.simulation.getArrivedNumber()
            elif cmd == 'a':
                print("  切换到自动运行...")
                for step in range(cs, max_steps):
                    traci.simulationStep()
                    spawn_motor_vehicles(vph, ratio, step_len, step, spawned_v, ltl, rtl, ns_fr, vehicle_ratios)
                    spawn_bikes(vph, step_len, step, spawned_v, ns_fr, vehicle_ratios)
                    spawn_pedestrians(ped_vph, step_len, step, spawned_p, rtl)
                    apply_signal_phase(tls_id, step, step_len, ltp, rtl)
                    cum_d += traci.simulation.getDepartedNumber()
                    cum_a += traci.simulation.getArrivedNumber()
                    if step % 200 == 0 and collect:
                        m = collect_metrics(); m["step"] = step; metrics_log.append(m)
                        print(f"  [t={traci.simulation.getTime():6.1f}s] "
                              f"车={m['vehicles']:3d} 人={m['pedestrians']:2d}")
                cs = max_steps
                print(f"\n  结束 [t={traci.simulation.getTime():.1f}s] ({max_steps}步)"); break
            else:
                print("  未知命令")

    final = collect_metrics()
    right_turn_conflicts = _check_right_turn_ped_conflicts()

    result = {
        "name": name, "ltl": ltl, "ltp": ltp, "rtl": rtl,
        "vph": vph, "ped_vph": ped_vph,
        "departed": cum_d, "arrived": cum_a,
        "collisions": traci.simulation.getCollidingVehiclesNumber(),
        "right_turn_ped_conflicts": right_turn_conflicts,
        "final_vehicles": final["vehicles"],
        "final_pedestrians": final["pedestrians"],
        "final_avg_wait": final["avg_wait"],
        "motor_avg_wait": final["motor_avg_wait"],
        "bike_avg_wait": final["bike_avg_wait"],
        "ped_avg_wait": final["ped_avg_wait"],
        "final_avg_speed": final["avg_speed"],
        "final_stop_ratio": final["stop_ratio"],
        "step_metrics": metrics_log,
    }
    print(f"\n  >>> [{name}] 完成: 车={final['vehicles']} 人={final['pedestrians']} "
          f"碰撞={result['collisions']} 右转行人冲突={right_turn_conflicts} 均等={final['avg_wait']:.1f}s")
    traci.close()
    return result


def _check_right_turn_ped_conflicts():
    conflicts = 0
    try:
        internal_edges = set()
        for lane_id in traci.lane.getIDList():
            if lane_id.startswith(":center_"):
                edge_id = traci.lane.getEdgeID(lane_id)
                internal_edges.add(edge_id)

        ped_crossings = {":center_c0", ":center_c1", ":center_c2", ":center_c3"}

        for pid in traci.person.getIDList():
            try:
                stage = traci.person.getStage(pid)
                if stage.type == 2:
                    current_edge = stage.edge
                    if current_edge in ped_crossings:
                        for vid in traci.vehicle.getIDList():
                            try:
                                vid_lane = traci.vehicle.getLaneID(vid)
                                if vid_lane.startswith(":center_"):
                                    vid_edge = traci.lane.getEdgeID(vid_lane)
                                    if vid_edge in internal_edges:
                                        pos = traci.vehicle.getLanePosition(vid)
                                        if 3.0 < pos < 25.0:
                                            conflicts += 1
                                            break
                            except Exception:
                                pass
            except Exception:
                pass
    except Exception:
        pass
    return conflicts


def _do_step(cs, vph, ped_vph, ratio, sl, sv, sp, ltl, rtl, ns_fr, tls_id, step_len, ltp, vehicle_ratios):
    traci.simulationStep()
    spawn_motor_vehicles(vph, ratio, sl, cs, sv, ltl, rtl, ns_fr, vehicle_ratios)
    spawn_bikes(vph, sl, cs, sv, ns_fr, vehicle_ratios)
    spawn_pedestrians(ped_vph, sl, cs, sp, rtl)
    apply_signal_phase(tls_id, cs, step_len, ltp, rtl)


def _print_brief(cs):
    print(f"  [t={traci.simulation.getTime():.1f}s] step={cs}: "
          f"{len(traci.vehicle.getIDList())}车 {len(traci.person.getIDList())}人")


def run_comparison(args, vehicle_ratios):
    configs = [
        ("A_基线", False, False, False), ("B_仅右专", False, False, True),
        ("C_仅左保", False, True, False), ("D_左保+右专", False, True, True),
        ("E_仅左专", True, False, False), ("F_左专+右专", True, False, True),
        ("G_左专+左保", True, True, False), ("H_全优化", True, True, True),
    ]

    results = []
    print("\n" + "=" * 60 + "\n  对比分析: 8种配置\n" + "=" * 60)
    for name, ltl, ltp, rtl in configs:
        print(f"\n--- {name} ---")
        r = run_simulation(name=name, gui=False, step_len=args.step_length,
                           max_steps=args.max_steps, vph=args.vph, ped_vph=args.ped_vph,
                           ratio={"straight": 0.55, "right": 0.25, "left": 0.20},
                           ltl=ltl, ltp=ltp, rtl=rtl,
                           auto_run=True, quit_on_end=True, ns_fr=args.ns_flow_ratio, collect=True,
                           vehicle_ratios=vehicle_ratios)
        if r:
            results.append(r)
        time.sleep(0.3)

    _print_report(results, args)
    return results


def _print_report(results, args):
    if not results:
        return
    path = f"{BASE}/comparison_report.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False, default=str)

    print("\n" + "=" * 80)
    print("        Phase 3.2 混合交通模拟对比报告")
    print("=" * 80)
    print(f"  步长={args.step_length}s  步数={args.max_steps}  机动车={args.vph}vph  行人={args.ped_vph}vph")
    print(f"  报告: {path}")
    print("-" * 80)
    hdr = f"{'配置':16s} {'碰撞':4s} {'右转冲突':6s} {'均等':6s} {'机等':6s} {'非等':6s} {'人等':6s} {'均速':6s}"
    print(hdr); print("-" * 80)
    for r in results:
        print(f"{r['name']:16s} {r['collisions']:4d} {r['right_turn_ped_conflicts']:6d} "
              f"{r['final_avg_wait']:6.1f}s {r['motor_avg_wait']:6.1f}s {r['bike_avg_wait']:6.1f}s "
              f"{r['ped_avg_wait']:6.1f}s {r['final_avg_speed']:5.1f}")
    print("-" * 80)

    for key, label in [("ltl", "左转专用道"), ("ltp", "左转保护信号"), ("rtl", "右转专用道")]:
        on = [r for r in results if r[key]]
        off = [r for r in results if not r[key]]
        if on and off:
            ow = sum(r["final_avg_wait"] for r in on) / len(on)
            fw = sum(r["final_avg_wait"] for r in off) / len(on)
            pct = (ow - fw) / max(fw, 0.001) * 100
            print(f"\n  {label}: 启用等待={ow:.1f}s vs 未启用={fw:.1f}s ({pct:+.1f}%)")

    best = min(results, key=lambda r: r["final_avg_wait"])
    print(f"\n  最优: {best['name']} (均等={best['final_avg_wait']:.1f}s)")
    print("=" * 80)


def run_single(args, vehicle_ratios):
    gui = not args.no_gui
    run_simulation(name="Manual", gui=gui, step_len=args.step_length,
                   max_steps=args.max_steps, vph=args.vph, ped_vph=args.ped_vph,
                   ratio={"straight": 0.55, "right": 0.25, "left": 0.20},
                   ltl=args.left_turn_lane, ltp=args.left_turn_protect, rtl=args.right_turn_lane,
                   auto_run=args.auto_run, quit_on_end=not args.no_quit_on_end,
                   ns_fr=args.ns_flow_ratio, collect=True,
                   vehicle_ratios=vehicle_ratios)


def _build_vehicle_ratios(args):
    ratios = {}
    if hasattr(args, 'car_ratio') and args.car_ratio is not None:
        ratios["car"] = args.car_ratio
    if hasattr(args, 'truck_small_ratio') and args.truck_small_ratio is not None:
        ratios["truck_small"] = args.truck_small_ratio
    if hasattr(args, 'truck_medium_ratio') and args.truck_medium_ratio is not None:
        ratios["truck_medium"] = args.truck_medium_ratio
    if hasattr(args, 'bus_ratio') and args.bus_ratio is not None:
        ratios["bus"] = args.bus_ratio
    if hasattr(args, 'bicycle_ratio') and args.bicycle_ratio is not None:
        ratios["bicycle"] = args.bicycle_ratio
    if hasattr(args, 'ebike_ratio') and args.ebike_ratio is not None:
        ratios["ebike"] = args.ebike_ratio

    if not ratios:
        return DEFAULT_VEHICLE_RATIOS.copy()

    total = sum(ratios.values())
    if total > 1.0:
        for k in ratios:
            ratios[k] /= total

    motor_types = ["car", "truck_small", "truck_medium", "bus"]
    bike_types = ["bicycle", "ebike"]
    motor_sum = sum(ratios.get(t, 0) for t in motor_types)
    bike_sum = sum(ratios.get(t, 0) for t in bike_types)

    if motor_sum > 0 and bike_sum > 0:
        return ratios

    if motor_sum == 0:
        motor_default = DEFAULT_VEHICLE_RATIOS["car"] + DEFAULT_VEHICLE_RATIOS["truck_small"] + \
                        DEFAULT_VEHICLE_RATIOS["truck_medium"] + DEFAULT_VEHICLE_RATIOS["bus"]
        for t in motor_types:
            if t not in ratios:
                ratios[t] = DEFAULT_VEHICLE_RATIOS[t]
    if bike_sum == 0:
        for t in bike_types:
            if t not in ratios:
                ratios[t] = DEFAULT_VEHICLE_RATIOS[t]

    return ratios


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Phase 3.2 - 混合交通参与者路口仿真")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--left-turn-lane", action="store_true", default=False)
    ap.add_argument("--left-turn-protect", action="store_true", default=False)
    ap.add_argument("--right-turn-lane", action="store_true", default=False)
    ap.add_argument("--max-steps", type=int, default=2000)
    ap.add_argument("--step-length", type=float, default=0.1)
    ap.add_argument("--vph", type=int, default=3000)
    ap.add_argument("--ped-vph", type=int, default=600)
    ap.add_argument("--no-gui", action="store_true")
    ap.add_argument("--no-auto-run", dest="auto_run", action="store_false", default=True)
    ap.add_argument("--no-quit-on-end", action="store_true", default=False)
    ap.add_argument("--ns-flow-ratio", type=float, default=0.7)
    ap.add_argument("--car-ratio", type=float, default=None)
    ap.add_argument("--truck-small-ratio", type=float, default=None)
    ap.add_argument("--truck-medium-ratio", type=float, default=None)
    ap.add_argument("--bus-ratio", type=float, default=None)
    ap.add_argument("--bicycle-ratio", type=float, default=None)
    ap.add_argument("--ebike-ratio", type=float, default=None)
    args = ap.parse_args()

    vehicle_ratios = _build_vehicle_ratios(args)

    generate_files()
    run_comparison(args, vehicle_ratios) if args.compare else run_single(args, vehicle_ratios)