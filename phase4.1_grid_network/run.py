#!/usr/bin/env python3
"""Phase 4.1 - 网格路网交通仿真 (with phase3.2 multi-modal features)

车道布局 (SUMO索引,右→左):
  lane0=人行道  lane1=非机动车  lane2=右转  lane3-4=直行  lane5=左转 (arterial)
  lane0=人行道  lane1=非机动车  lane2=直右  lane3=直  lane4=直左 (collector)

车辆类型: car / truck_small / truck_medium / bus / bicycle / ebike / pedestrian

用法:
  python run.py                                    # 默认3x3 GUI模式
  python run.py --no-gui --max-steps 1000          # 命令行
  python run.py --grid-rows 4 --grid-cols 4 --no-gui --vph 800
  python run.py --config configs/example_4x4_protected.json
  python run.py --left-protect --offset-fraction 0.2
"""

import os
import sys
import json
import time
import random
import traci

from config import (
    load_config, save_config, DEFAULT_GRID_CONFIG, ROAD_HIERARCHY,
    total_lanes, bike_lane_index, motor_lane_range,
    right_turn_lane, left_turn_lane, straight_lanes,
)
from network_generator import generate_network
from signal_controller import SignalController

BASE = os.path.dirname(os.path.abspath(__file__)) or "."
OUTPUT_DIR = os.path.join(BASE, "output")

VEHICLE_TYPES = {
    "car":          {"vClass": "passenger", "length": 5.0,  "maxSpeed": 13.89, "accel": 2.6, "decel": 4.5, "sigma": 0.5, "color": "0,0,1"},
    "truck_small":  {"vClass": "truck",     "length": 6.5,  "maxSpeed": 11.11, "accel": 1.8, "decel": 3.5, "sigma": 0.5, "color": "0,0.6,0"},
    "truck_medium": {"vClass": "truck",     "length": 8.5,  "maxSpeed": 9.72,  "accel": 1.2, "decel": 3.0, "sigma": 0.5, "color": "0,0.4,0"},
    "bus":          {"vClass": "bus",        "length": 12.0, "maxSpeed": 8.33,  "accel": 1.0, "decel": 2.5, "sigma": 0.3, "color": "0,1,0"},
    "bicycle":      {"vClass": "bicycle",    "length": 1.8,  "maxSpeed": 5.56,  "accel": 1.5, "decel": 3.0, "sigma": 0.3, "color": "1,0.5,0"},
    "ebike":        {"vClass": "bicycle",    "length": 1.8,  "maxSpeed": 6.94,  "accel": 2.0, "decel": 3.5, "sigma": 0.3, "color": "1,0.8,0"},
}

DEFAULT_VEHICLE_RATIOS = {"car": 0.45, "truck_small": 0.15, "truck_medium": 0.08,
                          "bus": 0.07, "bicycle": 0.12, "ebike": 0.13}
PEDESTRIAN_SPEED = 1.34

MOTOR_TYPES = ["car", "truck_small", "truck_medium", "bus"]
BIKE_TYPES = ["bicycle", "ebike"]


def generate_routes_file(config, output_dir, rou_file):
    """生成包含所有车辆类型和网格路由的.rou.xml"""
    g = config["grid"]
    R, C = g["rows"], g["cols"]
    rh = config["road_hierarchy"]

    with open(rou_file, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<routes>\n')
        f.write(f'  <vType id="pedestrian" vClass="pedestrian" width="0.48" '
                f'length="0.30" maxSpeed="{PEDESTRIAN_SPEED}" color="0.8,0.2,0.8"/>\n')
        for vt_id, vt in VEHICLE_TYPES.items():
            shape = "bicycle" if vt["vClass"] == "bicycle" else "passenger"
            f.write(f'  <vType id="{vt_id}" vClass="{vt["vClass"]}" length="{vt["length"]}" '
                    f'maxSpeed="{vt["maxSpeed"]}" accel="{vt["accel"]}" decel="{vt["decel"]}" '
                    f'sigma="{vt["sigma"]}" color="{vt["color"]}" guiShape="{shape}"/>\n')

        CW = config["grid"]["cell_width"]
        CH = config["grid"]["cell_height"]
        _write_grid_routes(f, R, C, "N", "S", config, CW, CH)
        _write_grid_routes(f, R, C, "S", "N", config, CW, CH)
        _write_grid_routes(f, R, C, "E", "W", config, CW, CH)
        _write_grid_routes(f, R, C, "W", "E", config, CW, CH)

        f.write('</routes>\n')


def _write_grid_routes(f, R, C, from_dir, to_dir, config, CW, CH):
    from network_generator import _use_approach, _seq_edges

    if from_dir in ("N", "S"):
        ri_start = 0 if from_dir == "N" else R - 1
        for ci in range(C):
            from_e = f"{from_dir}_{ci}_in"
            ri = ri_start
            edges = [from_e]
            for _ in range(R - 1):
                if from_dir == "N":
                    segs = _seq_edges(ri, ci, "S", False, config, CW, CH)
                    edges.extend(segs)
                    ri += 1
                else:
                    segs = _seq_edges(ri - 1, ci, "N", False, config, CW, CH)
                    edges.extend(segs)
                    ri -= 1
            edges.append(f"{to_dir}_{ci}_out")
            _write_route(f, f"R_{from_dir}{ci}_{to_dir}{ci}_through", edges)
    else:
        for ri in range(R):
            from_e = f"{from_dir}_{ri}_in"
            edges = [from_e]
            if from_dir == "W":
                for ci in range(C - 1):
                    segs = _seq_edges(ri, ci, "E", True, config, CW, CH)
                    edges.extend(segs)
            else:
                for ci in range(C - 2, -1, -1):
                    segs = _seq_edges(ri, ci, "W", True, config, CW, CH)
                    edges.extend(segs)
            edges.append(f"{to_dir}_{ri}_out")
            _write_route(f, f"R_{from_dir}{ri}_{to_dir}{ri}_through", edges)


def _write_route(f, rid, edge_list):
    edges_str = " ".join(edge_list)
    f.write(f'  <route id="{rid}" edges="{edges_str}"/>\n')


def setup_lane_restrictions():
    """设置车道权限: 非机动车=非机动车道, 机动车=机动车道, 人行道=行人"""
    edge_ids = traci.edge.getIDList()
    for eid in edge_ids:
        if eid.startswith(":"):
            continue
        nlanes = traci.edge.getLaneNumber(eid)
        if nlanes <= 1:
            continue
        try:
            traci.lane.setDisallowed(f"{eid}_0", ["passenger", "truck", "bus", "bicycle"])
        except Exception:
            pass
        if nlanes >= 3:
            try:
                traci.lane.setAllowed(f"{eid}_1", ["bicycle"])
                traci.lane.setDisallowed(f"{eid}_1", ["passenger", "truck", "bus", "trailer", "motorcycle"])
            except Exception:
                pass
        for li in range(2, nlanes):
            try:
                traci.lane.setDisallowed(f"{eid}_{li}", ["bicycle"])
            except Exception:
                pass


def select_vehicle_type(vehicle_ratios):
    r = random.random()
    motor_ratio = sum(vehicle_ratios.get(t, 0) for t in MOTOR_TYPES)
    bike_ratio = sum(vehicle_ratios.get(t, 0) for t in BIKE_TYPES)
    if r < motor_ratio and motor_ratio > 0:
        r2 = r / motor_ratio
        cumulative = 0.0
        for vt in MOTOR_TYPES:
            cumulative += vehicle_ratios.get(vt, 0) / motor_ratio
            if r2 <= cumulative:
                return vt
        return MOTOR_TYPES[-1]
    elif bike_ratio > 0:
        r2 = (r - motor_ratio) / bike_ratio
        cumulative = 0.0
        for vt in BIKE_TYPES:
            cumulative += vehicle_ratios.get(vt, 0) / bike_ratio
            if r2 <= cumulative:
                return vt
        return BIKE_TYPES[-1]
    return "car"


def spawn_vehicles(config, step, step_len, spawned_set, vehicle_ratios):
    """在网格边界生成机动车"""
    vph = config["simulation"].get("vph", 600)
    g = config["grid"]
    R, C = g["rows"], g["cols"]

    for direc, count in [("N", C), ("S", C), ("E", R), ("W", R)]:
        for idx in range(count):
            for turn in ["through"]:
                rid = f"R_{direc}{idx}_{_opposite(direc)}{idx}_through"
                v = vph / (2 * C + 2 * R)
                if v <= 0:
                    continue
                ps = max(1, int(3600.0 / v / step_len))
                if step % ps != 0:
                    continue
                vt_id = select_vehicle_type(vehicle_ratios)
                if vt_id in BIKE_TYPES:
                    continue
                vid = f"{direc}{idx}_{turn}_{vt_id}_{step}"
                if vid in spawned_set:
                    continue
                try:
                    if direc in ("N", "S"):
                        level = config["road_hierarchy"]["col_types"].get(idx, "collector") if isinstance(config["road_hierarchy"]["col_types"], dict) else config["road_hierarchy"]["col_types"][idx]
                    else:
                        level = config["road_hierarchy"]["row_types"].get(idx, "collector") if isinstance(config["road_hierarchy"]["row_types"], dict) else config["road_hierarchy"]["row_types"][idx]
                    ms, _ = motor_lane_range(level)
                    traci.vehicle.add(vid, rid, typeID=vt_id, departLane=str(ms))
                    spawned_set.add(vid)
                except Exception:
                    pass


def spawn_bikes(config, step, step_len, spawned_set, vehicle_ratios):
    """在边界生成非机动车"""
    vph = config["simulation"].get("vph", 600) * 0.18
    g = config["grid"]
    R, C = g["rows"], g["cols"]

    for direc, count in [("N", C), ("S", C), ("E", R), ("W", R)]:
        for idx in range(count):
            for turn in ["through"]:
                rid = f"R_{direc}{idx}_{_opposite(direc)}{idx}_through"
                v = vph / (2 * C + 2 * R)
                if v <= 0:
                    continue
                ps = max(1, int(3600.0 / v / step_len))
                if step % ps != 0:
                    continue
                vt_id = select_vehicle_type(vehicle_ratios)
                if vt_id not in BIKE_TYPES:
                    continue
                vid = f"{direc}{idx}_{vt_id}_{step}"
                if vid in spawned_set:
                    continue
                try:
                    traci.vehicle.add(vid, rid, typeID=vt_id, departLane="1")
                    spawned_set.add(vid)
                except Exception:
                    pass


def spawn_pedestrians(config, step, step_len, spawned_set):
    """在网格边界生成行人"""
    ped_vph = config["simulation"].get("ped_vph", 200)
    if ped_vph <= 0:
        return
    g = config["grid"]
    R, C = g["rows"], g["cols"]
    ps = max(1, int(3600.0 / ped_vph / step_len))
    if step % ps != 0:
        return

    ped_entries = []
    for c in range(C):
        ped_entries.append((f"N_{c}_ext", 120.0))
        ped_entries.append((f"S_{c}_ext", 120.0))
    for r in range(R):
        ped_entries.append((f"W_{r}_ext", 100.0))
        ped_entries.append((f"E_{r}_ext", 100.0))

    idx = step % len(ped_entries)
    from_edge, arr_pos = ped_entries[idx]

    pid = f"ped_{step}_{from_edge}"
    if pid in spawned_set:
        return
    try:
        traci.person.add(pid, from_edge, 8.0, typeID="pedestrian")
        traci.person.appendWalkingStage(pid, [from_edge], arr_pos)
        spawned_set.add(pid)
    except Exception:
        pass


def _opposite(direction):
    return {"N": "S", "S": "N", "E": "W", "W": "E"}[direction]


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
            if vt in BIKE_TYPES:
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
    for pid in pers_ids:
        try:
            ped_wait += traci.person.getWaitingTime(pid)
        except Exception:
            pass

    nv = max(len(veh_ids), 1)
    np = max(len(pers_ids), 1)
    return {
        "vehicles": len(veh_ids), "pedestrians": len(pers_ids),
        "total_wait": total_wait, "avg_wait": total_wait / nv,
        "motor_avg_wait": motor_wait / max(motor_n, 1),
        "bike_avg_wait": bike_wait / max(bike_n, 1),
        "ped_avg_wait": ped_wait / np,
        "avg_speed": total_speed / nv,
        "stopped": stopped, "stop_ratio": stopped / nv,
    }


def _validate_routes(rou_file, net_file):
    """验证 rou.xml 中所有路由 edge 在 net.xml 中存在，防止路由/路网不匹配"""
    from xml.etree import ElementTree as ET
    route_tree = ET.parse(rou_file)
    net_tree = ET.parse(net_file)

    net_edges = set()
    for e in net_tree.getroot().findall('edge'):
        eid = e.get('id', '')
        if eid and not eid.startswith(':'):
            net_edges.add(eid)

    errors = []
    for route_el in route_tree.getroot().findall('route'):
        rid = route_el.get('id', '?')
        edges_str = route_el.get('edges', '')
        for edge_name in edges_str.split():
            if edge_name not in net_edges and not edge_name.startswith(':'):
                errors.append(f"  Route '{rid}': edge '{edge_name}' NOT in net.xml")
    if errors:
        print(f"[FATAL] {len(errors)} route edges not found in net.xml!")
        for e in errors[:10]:
            print(e)
        print("  请手动删除 output/ 目录后重新运行")
        sys.exit(1)


def run_simulation(config, gui=True, max_steps=None, auto_run=True, vehicle_ratios=None):
    if vehicle_ratios is None:
        vehicle_ratios = DEFAULT_VEHICLE_RATIOS.copy()

    step_len = config["simulation"].get("step_length", 1.0)
    if max_steps is None:
        max_steps = int(config["simulation"].get("duration", 3600) / step_len)

    G = config["grid"]
    R, C = G["rows"], G["cols"]

    net_file, _, cfg_file = generate_network(config, OUTPUT_DIR)
    rou_file = os.path.join(OUTPUT_DIR, "grid.rou.xml")
    generate_routes_file(config, OUTPUT_DIR, rou_file)

    _validate_routes(rou_file, net_file)

    sb = "sumo-gui" if gui else "sumo"
    if os.system(f'{sb} --version >nul 2>nul') != 0 and os.system(f'{sb} --version > /dev/null 2>&1') != 0:
        print(f"ERROR: {sb} not found"); return

    traci.start([sb, "-c", cfg_file, "--step-length", str(step_len),
                  "--begin", "0", "--end", str(max_steps * step_len), "--start"])

    setup_lane_restrictions()

    sig_ctrl = SignalController(config)
    sig_ctrl.initialize(config, net_file)

    print(f"\n{'='*65}")
    print(f"  Phase 4.1 网格路网 + 混合交通仿真")
    print(f"  路网: {R}x{C} ({G['cell_width']}x{G['cell_height']}m/cell)")
    print(f"  信号灯: {len(sig_ctrl._tl_ids or [])}个  周期={sig_ctrl.cycle_time:.0f}s")
    print(f"  VPH={config['simulation'].get('vph',600)}  "
          f"行人={config['simulation'].get('ped_vph',200)}vph")
    print(f"  车辆: {', '.join(f'{k}={v:.0%}' for k,v in sorted(vehicle_ratios.items()))}")
    print(f"  步数={max_steps}  模式={'GUI' if gui else 'CLI'}")
    print(f"{'='*65}")

    spawned_v = set()
    spawned_p = set()
    cum_d, cum_a = 0, 0

    if auto_run:
        for step in range(max_steps):
            traci.simulationStep()
            spawn_vehicles(config, step, step_len, spawned_v, vehicle_ratios)
            spawn_bikes(config, step, step_len, spawned_v, vehicle_ratios)
            spawn_pedestrians(config, step, step_len, spawned_p)
            sig_ctrl.apply(step, config)
            cum_d += traci.simulation.getDepartedNumber()
            cum_a += traci.simulation.getArrivedNumber()

            if step % 200 == 0:
                m = collect_metrics()
                t = traci.simulation.getTime()
                coll = traci.simulation.getCollidingVehiclesNumber()
                print(f"  [t={t:6.0f}s step={step:5d}] "
                      f"车={m['vehicles']:3d} 人={m['pedestrians']:2d} "
                      f"碰={coll:1d} 等={m['avg_wait']:4.1f}s 速={m['avg_speed']:4.1f}m/s")
            if step % 600 == 0:
                sig_ctrl.print_all_states(step, config)
    else:
        print("  命令: s=单步 N=N步 a=自动 q=退出")
        cs = 0
        while cs < max_steps:
            try:
                cmd = input("命令> ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print("\n  中断"); break
            if cmd == 'q':
                break
            elif cmd in ('s', ''):
                _do_step(cs, config, step_len, spawned_v, spawned_p, sig_ctrl, vehicle_ratios)
                cs += 1
            elif cmd.isdigit():
                for _ in range(min(int(cmd), max_steps - cs)):
                    _do_step(cs, config, step_len, spawned_v, spawned_p, sig_ctrl, vehicle_ratios)
                    cs += 1
            elif cmd == 'a':
                for step in range(cs, max_steps):
                    traci.simulationStep()
                    spawn_vehicles(config, step, step_len, spawned_v, vehicle_ratios)
                    spawn_bikes(config, step, step_len, spawned_v, vehicle_ratios)
                    spawn_pedestrians(config, step, step_len, spawned_p)
                    sig_ctrl.apply(step, config)
                    cum_d += traci.simulation.getDepartedNumber()
                    cum_a += traci.simulation.getArrivedNumber()
                cs = max_steps; break
            else:
                print("  未知命令")
        cum_d = traci.simulation.getDepartedNumber()
        cum_a = traci.simulation.getArrivedNumber()

    final = collect_metrics()
    collisions = traci.simulation.getCollidingVehiclesNumber()
    print(f"\n  >>> 完成: 车={final['vehicles']} 人={final['pedestrians']} "
          f"碰撞={collisions} 出发={cum_d} 到达={cum_a} "
          f"均等={final['avg_wait']:.1f}s 机等={final['motor_avg_wait']:.1f}s 非等={final['bike_avg_wait']:.1f}s")
    traci.close()
    return {"vehicles": final["vehicles"], "pedestrians": final["pedestrians"],
            "collisions": collisions, "departed": cum_d, "arrived": cum_a,
            "avg_wait": final["avg_wait"], "motor_wait": final["motor_avg_wait"],
            "bike_wait": final["bike_avg_wait"]}


def _do_step(cs, config, step_len, sv, sp, sig_ctrl, vehicle_ratios):
    traci.simulationStep()
    spawn_vehicles(config, cs, step_len, sv, vehicle_ratios)
    spawn_bikes(config, cs, step_len, sv, vehicle_ratios)
    spawn_pedestrians(config, cs, step_len, sp)
    sig_ctrl.apply(cs, config)


def parse_args():
    import argparse
    ap = argparse.ArgumentParser(
        prog="python run.py",
        description="Phase 4.1 - \u7f51\u683c\u8def\u7f51\u4ea4\u901a\u4eff\u771f\u7cfb\u7edf\n\n"
                    "\u57fa\u4e8e SUMO \u7684\u5fae\u89c2\u4ea4\u901a\u4eff\u771f\uff0c\u652f\u6301\uff1a\n"
                    "  - \u53c2\u6570\u5316\u7f51\u683c\u8def\u7f51\u751f\u6210 (R x C \u4ea4\u53c9\u53e3)\n"
                    "  - \u591a\u5c42\u6b21\u9053\u8def\u7b49\u7ea7 (arterial / collector / local)\n"
                    "  - \u8fdb\u53e3\u9053\u5c55\u5bbd (\u63a5\u8fd1\u8def\u53e3\u8f66\u9053\u589e\u52a0)\n"
                    "  - \u72ec\u7acb\u4fe1\u53f7\u706f\u63a7\u5236 + \u7eff\u6ce2\u534f\u540c\n"
                    "  - \u6df7\u5408\u4ea4\u901a\u53c2\u4e0e\u8005 (car/truck/bus/bicycle/ebike/pedestrian)",
        epilog="\u4f7f\u7528\u793a\u4f8b:\n"
               "  python run.py                                           # GUI \u6a21\u5f0f, \u9ed8\u8ba4 3x3\n"
               "  python run.py --no-gui --max-steps 500                   # \u547d\u4ee4\u884c\u5feb\u901f\u6d4b\u8bd5\n"
               "  python run.py --grid-rows 4 --grid-cols 4                # 4x4 \u5927\u578b\u8def\u7f51\n"
               "  python run.py --vph 800 --ped-vph 200                     # \u8c03\u8282\u4ea4\u901a\u9700\u6c42\n"
               "  python run.py --left-protect --offset-fraction 0.2        # \u4fdd\u62a4\u5de6\u8f6c+\u7eff\u6ce2\n"
               "  python run.py --config configs/example_4x4_protected.json # \u52a0\u8f7d\u914d\u7f6e\u6587\u4ef6\n"
               "  python run.py --export-config my_config.json              # \u5bfc\u51fa\u914d\u7f6e\u6a21\u677f\n"
               "  python run.py --no-auto-run                               # \u624b\u52a8\u6b65\u8fdb\u4ea4\u4e92\u6a21\u5f0f\n"
               "  python run.py --no-approach                               # \u7981\u7528\u8fdb\u53e3\u9053\u5c55\u5bbd\n"
               "\n\u914d\u7f6e\u6587\u4ef6: \u53ef\u901a\u8fc7 --config \u52a0\u8f7d JSON \u6587\u4ef6, \u652f\u6301\u7684\u5b57\u6bb5\u89c1 --export-config \u7684\u8f93\u51fa",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    grid_g = ap.add_argument_group("\u8def\u7f51\u53c2\u6570")
    grid_g.add_argument("--grid-rows", type=int, default=None, metavar="R",
                        help="\u7f51\u683c\u884c\u6570 (\u5357\u5317\u5411\u4ea4\u53c9\u53e3\u6570\u91cf), \u9ed8\u8ba4: 3")
    grid_g.add_argument("--grid-cols", type=int, default=None, metavar="C",
                        help="\u7f51\u683c\u5217\u6570 (\u4e1c\u897f\u5411\u4ea4\u53c9\u53e3\u6570\u91cf), \u9ed8\u8ba4: 3")
    grid_g.add_argument("--cell-width", type=int, default=None, metavar="W",
                        help="\u7f51\u683c\u5355\u5143\u683c\u5bbd\u5ea6(\u7c73), \u4e1c\u897f\u5411\u8def\u6bb5\u957f\u5ea6, \u9ed8\u8ba4: 400")
    grid_g.add_argument("--cell-height", type=int, default=None, metavar="H",
                        help="\u7f51\u683c\u5355\u5143\u683c\u9ad8\u5ea6(\u7c73), \u5357\u5317\u5411\u8def\u6bb5\u957f\u5ea6, \u9ed8\u8ba4: 400")
    grid_g.add_argument("--no-approach", action="store_true",
                        help="\u7981\u7528\u8fdb\u53e3\u9053\u5c55\u5bbd (\u6240\u6709\u8def\u6bb5\u4fdd\u6301\u7b49\u5bbd, \u63d0\u5347\u8def\u7f51\u751f\u6210\u901f\u5ea6)")

    sim_g = ap.add_argument_group("\u4eff\u771f\u63a7\u5236")
    sim_g.add_argument("--no-gui", action="store_true",
                       help="\u547d\u4ee4\u884c\u6a21\u5f0f (\u4e0d\u542f\u52a8 SUMO GUI), \u9002\u5408\u6279\u91cf\u6d4b\u8bd5")
    sim_g.add_argument("--max-steps", type=int, default=1000, metavar="N",
                       help="\u6700\u5927\u4eff\u771f\u6b65\u6570, \u9ed8\u8ba4: 1000 (1\u6b65=1s, \u7ea617\u5206\u949f)")
    sim_g.add_argument("--no-auto-run", action="store_true",
                       help="\u624b\u52a8\u6b65\u8fdb\u4ea4\u4e92\u6a21\u5f0f: s=\u5355\u6b65, N=\u8dd1N\u6b65, a=\u81ea\u52a8, q=\u9000\u51fa")

    demand_g = ap.add_argument_group("\u4ea4\u901a\u9700\u6c42")
    demand_g.add_argument("--vph", type=int, default=None, metavar="V",
                          help="\u673a\u52a8\u8f66\u5c0f\u65f6\u6d41\u91cf(\u8f86/\u5c0f\u65f6), \u9ed8\u8ba4: 600")
    demand_g.add_argument("--ped-vph", type=int, default=None, metavar="P",
                          help="\u884c\u4eba\u5c0f\u65f6\u6d41\u91cf(\u4eba/\u5c0f\u65f6), \u9ed8\u8ba4: 200")

    sig_g = ap.add_argument_group("\u4fe1\u53f7\u63a7\u5236")
    sig_g.add_argument("--green-time", type=int, default=None, metavar="T",
                       help="\u7eff\u706f\u65f6\u957f(\u79d2), \u9ed8\u8ba4: 30")
    sig_g.add_argument("--left-protect", action="store_true", default=None,
                       help="\u542f\u7528\u4fdd\u62a4\u5de6\u8f6c\u76f8\u4f4d, \u9ed8\u8ba4\u5173\u95ed (\u4f7f\u7528\u8bb8\u53ef\u5de6\u8f6c)")
    sig_g.add_argument("--offset-fraction", type=float, default=None, metavar="F",
                       help="\u7eff\u6ce2\u534f\u540c\u504f\u79fb\u7cfb\u6570 (0.0~1.0), \u9ed8\u8ba4: 0.0")

    cfg_g = ap.add_argument_group("\u914d\u7f6e\u6587\u4ef6")
    cfg_g.add_argument("--config", type=str, default=None, metavar="FILE",
                       help="\u52a0\u8f7d JSON \u914d\u7f6e\u6587\u4ef6 (\u8986\u76d6\u9ed8\u8ba4\u53c2\u6570), \u914d\u7f6e\u793a\u4f8b\u89c1 configs/ \u76ee\u5f55")
    cfg_g.add_argument("--export-config", type=str, default=None, metavar="FILE",
                       help="\u5bfc\u51fa\u9ed8\u8ba4\u914d\u7f6e\u4e3a JSON \u6587\u4ef6, \u53ef\u4f5c\u4e3a\u81ea\u5b9a\u4e49\u914d\u7f6e\u6a21\u677f")

    return ap.parse_args()


def main():
    args = parse_args()

    if args.export_config:
        save_config(DEFAULT_GRID_CONFIG, args.export_config)
        print(f"配置已导出: {args.export_config}")
        return

    config = load_config(args.config)
    if args.grid_rows is not None: config["grid"]["rows"] = args.grid_rows
    if args.grid_cols is not None: config["grid"]["cols"] = args.grid_cols
    if args.cell_width is not None: config["grid"]["cell_width"] = args.cell_width
    if args.cell_height is not None: config["grid"]["cell_height"] = args.cell_height
    if args.vph is not None: config["simulation"]["vph"] = args.vph
    if args.ped_vph is not None: config["simulation"]["ped_vph"] = args.ped_vph
    if args.green_time is not None: config["signal"]["green_time"] = args.green_time
    if args.left_protect is not None: config["signal"]["use_protected_left"] = args.left_protect
    if args.offset_fraction is not None: config["signal"]["offset_fraction"] = args.offset_fraction
    if args.no_approach: config["approach"]["enabled"] = False

    run_simulation(config, gui=not args.no_gui, max_steps=args.max_steps,
                   auto_run=not args.no_auto_run)


if __name__ == "__main__":
    main()
