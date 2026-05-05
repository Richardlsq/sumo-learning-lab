#!/usr/bin/env python3
"""Phase 3.1 - 多车道十字路口交通模拟对比分析

车道配置:
  主干道(N/S): 4车道 (lane0=左转, lane1-2=直行, lane3=右转)
  支路(E/W):   2车道 (lane0=左转+直行, lane1=直行+右转)

可调参数:
  --left-turn-lane    主干道左转专用道启用 (默认False, 启用后lane0仅左转+调头)
  --left-turn-protect 主干道左转保护信号 (默认False, 启用后增加左转专用信号相位)
  --right-turn-lane   主干道右转专用道启用 (默认False, 启用后lane3仅右转)

对比模式:
  --compare           运行所有8种参数组合并生成对比报告
"""

import os
import sys
import traci
import json
import time

BASE = os.path.dirname(os.path.abspath(__file__)) or "."
NET = f"{BASE}/intersection.net.xml"
ROU = f"{BASE}/intersection.rou.xml"
CFG = f"{BASE}/intersection.sumocfg"

NS_LANES = 4
EW_LANES = 2
SIM_DURATION = 3600

TURN_RULES = {
    "N": {
        "straight": ("N2S", [0, 1, 2, 3]),
        "left":     ("N2E", [3]),
        "right":    ("N2W", [0]),
    },
    "S": {
        "straight": ("S2N", [0, 1, 2, 3]),
        "left":     ("S2W", [3]),
        "right":    ("S2E", [0]),
    },
    "E": {
        "straight": ("E2W", [0, 1]),
        "left":     ("E2S", [1]),
        "right":    ("E2N", [0]),
    },
    "W": {
        "straight": ("W2E", [0, 1]),
        "left":     ("W2N", [1]),
        "right":    ("W2S", [0]),
    },
}


def generate_files():
    if os.path.exists(NET) and os.path.exists(ROU) and os.path.exists(CFG):
        return

    import subprocess

    with open(f"{BASE}/nodes.xml", "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<nodes>\n')
        f.write('  <node id="center" x="0" y="0" type="traffic_light"/>\n')
        f.write('  <node id="north" x="0" y="200" type="priority"/>\n')
        f.write('  <node id="north2" x="0" y="400" type="priority"/>\n')
        f.write('  <node id="south" x="0" y="-200" type="priority"/>\n')
        f.write('  <node id="south2" x="0" y="-400" type="priority"/>\n')
        f.write('  <node id="east" x="200" y="0" type="priority"/>\n')
        f.write('  <node id="east2" x="400" y="0" type="priority"/>\n')
        f.write('  <node id="west" x="-200" y="0" type="priority"/>\n')
        f.write('  <node id="west2" x="-400" y="0" type="priority"/>\n')
        f.write('</nodes>\n')

    with open(f"{BASE}/edges.xml", "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<edges>\n')
        f.write('  <edge id="N_in" from="north" to="center" numLanes="4" speed="60" spreadType="center"/>\n')
        f.write('  <edge id="S_in" from="south" to="center" numLanes="4" speed="60" spreadType="center"/>\n')
        f.write('  <edge id="E_in" from="east" to="center" numLanes="2" speed="40" spreadType="center"/>\n')
        f.write('  <edge id="W_in" from="west" to="center" numLanes="2" speed="40" spreadType="center"/>\n')
        f.write('  <edge id="N_out" from="center" to="north" numLanes="4" speed="60" spreadType="center"/>\n')
        f.write('  <edge id="S_out" from="center" to="south" numLanes="4" speed="60" spreadType="center"/>\n')
        f.write('  <edge id="E_out" from="center" to="east" numLanes="2" speed="40" spreadType="center"/>\n')
        f.write('  <edge id="W_out" from="center" to="west" numLanes="2" speed="40" spreadType="center"/>\n')
        f.write('  <edge id="N_ext" from="north2" to="north" numLanes="4" speed="60" spreadType="center"/>\n')
        f.write('  <edge id="S_ext" from="south2" to="south" numLanes="4" speed="60" spreadType="center"/>\n')
        f.write('  <edge id="E_ext" from="east2" to="east" numLanes="2" speed="40" spreadType="center"/>\n')
        f.write('  <edge id="W_ext" from="west2" to="west" numLanes="2" speed="40" spreadType="center"/>\n')
        f.write('</edges>\n')

    result = subprocess.run([
        "netconvert",
        "--node-files", f"{BASE}/nodes.xml",
        "--edge-files", f"{BASE}/edges.xml",
        "--output-file", NET,
        "--tls.guess", "true",
        "--tls.green.time", "30",
        "--tls.left-green.time", "10",
        "--no-turnarounds", "true",
    ], capture_output=True, text=True)
    if result.returncode != 0:
        print(f"netconvert error:\n{result.stderr}")
        sys.exit(1)
    warnings = result.stderr.strip()
    if warnings:
        for line in warnings.split("\n")[:5]:
            print(f"  [netconvert] {line}")
        if len(warnings.split("\n")) > 5:
            print(f"  ... ({len(warnings.split('\n'))} warnings total)")

    write_rou_xml()
    write_cfg_xml()


def write_rou_xml():
    with open(ROU, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<routes>\n')
        f.write('  <vType id="car" accel="2.6" decel="4.5" sigma="0.5" length="5" maxSpeed="50"/>\n')
        routes = [
            "N2S N_in S_out", "S2N S_in N_out", "E2W E_in W_out", "W2E W_in E_out",
            "N2W N_in W_out", "W2S W_in S_out", "S2E S_in E_out", "E2N E_in N_out",
            "N2E N_in E_out", "E2S E_in S_out", "S2W S_in W_out", "W2N W_in N_out",
        ]
        for r in routes:
            rid, edges = r.split(" ", 1)
            f.write(f'  <route id="{rid}" edges="{edges}"/>\n')
        f.write('</routes>\n')


def write_cfg_xml():
    with open(CFG, "w", encoding="utf-8") as f:
        f.write(
            '<?xml version="1.0" encoding="UTF-8"?>\n<configuration>\n'
            '  <input><net-file value="intersection.net.xml"/>'
            '<route-files value="intersection.rou.xml"/></input>\n'
            f'  <time><begin value="0"/><end value="{SIM_DURATION}"/></time>\n'
            '</configuration>\n'
        )


def get_depart_lanes(direction, turn_type, ltl, rtl):
    """根据参数返回出发车道列表

    ltl: left_turn_lane - 主干道左转专用道启用时，左转车辆仅使用lane 3
    rtl: right_turn_lane - 主干道右转专用道启用时，右转车辆仅使用lane 0
    """
    base = list(TURN_RULES[direction][turn_type][1])
    if direction in ("N", "S"):
        if turn_type == "left" and ltl:
            return [3]
        if turn_type == "right" and rtl:
            return [0]
    return base


def spawn_vehicles(vph, ratio, step_len, step, spawned, ltl, rtl, ns_flow_ratio=0.7):
    """生成车辆

    ns_flow_ratio: 主干道(N/S)占总流量的比例，默认0.7即N+S占70%，E+W占30%
    """
    vph_ns = vph * ns_flow_ratio
    vph_ew = vph * (1 - ns_flow_ratio)
    vph_per = {"N": vph_ns / 2, "S": vph_ns / 2, "E": vph_ew / 2, "W": vph_ew / 2}
    for d in ["N", "S", "E", "W"]:
        acc = 0.0
        for tt, rr in ratio.items():
            acc += rr
            v = vph_per[d] * rr
            if v <= 0:
                continue
            ps = max(1, int(3600.0 / v / step_len))
            bs = int(acc * ps)
            if step >= bs and (step - bs) % ps == 0:
                rid, lanes_cfg = TURN_RULES[d][tt]
                vid = f"{d}_{tt}_{step}"
                if vid not in spawned:
                    try:
                        lanes = get_depart_lanes(d, tt, ltl, rtl)
                        lane = lanes[step % len(lanes)]
                        traci.vehicle.add(vid, rid, typeID="car", departLane=str(lane))
                        spawned.add(vid)
                    except Exception:
                        pass


def apply_signal_phase(tls_id, step, step_len, ltp):
    """应用信号灯相位

    受控连接(likIndex顺序):
      N_in: 0=右转 1-4=直行 5=左转
      E_in: 6=右转 7-8=直行 9=左转
      S_in: 10=右转 11-14=直行 15=左转
      W_in: 16=右转 17-18=直行 19=左转

    ltp: left_turn_protect - 是否启用左转保护信号
    """
    controlled = traci.trafficlight.getControlledLanes(tls_id)
    n = len(controlled)

    if ltp:
        ns_left_green = int(10 / step_len)
        ns_thru_green = int(30 / step_len)
        ns_yellow = int(3 / step_len)
        ew_left_green = int(10 / step_len)
        ew_thru_green = int(30 / step_len)
        ew_yellow = int(3 / step_len)

        cycle = ns_left_green + ns_thru_green + ns_yellow + ew_left_green + ew_thru_green + ew_yellow
        pos = step % cycle

        if pos < ns_left_green:
            state = ["r"] * n
            for i in [5, 15]:
                state[i] = "G"
        elif pos < ns_left_green + ns_thru_green:
            state = ["r"] * n
            for i in [0, 1, 2, 3, 4, 10, 11, 12, 13, 14]:
                state[i] = "G"
        elif pos < ns_left_green + ns_thru_green + ns_yellow:
            state = ["r"] * n
            for i in range(6):
                state[i] = "y"
            for i in range(10, 16):
                state[i] = "y"
        elif pos < ns_left_green + ns_thru_green + ns_yellow + ew_left_green:
            state = ["r"] * n
            for i in [9, 19]:
                state[i] = "G"
        elif pos < ns_left_green + ns_thru_green + ns_yellow + ew_left_green + ew_thru_green:
            state = ["r"] * n
            for i in [6, 7, 8, 16, 17, 18]:
                state[i] = "G"
        else:
            state = ["r"] * n
            for i in range(6, 10):
                state[i] = "y"
            for i in range(16, 20):
                state[i] = "y"
    else:
        green_ns = int(30 / step_len)
        yellow_ns = int(3 / step_len)
        green_ew = int(30 / step_len)
        yellow_ew = int(3 / step_len)

        cycle = green_ns + yellow_ns + green_ew + yellow_ew
        pos = step % cycle

        if pos < green_ns:
            state = ["r"] * n
            for i in [0, 1, 2, 3, 4, 10, 11, 12, 13, 14]:
                state[i] = "G"
            for i in [5, 15]:
                state[i] = "g"
        elif pos < green_ns + yellow_ns:
            state = ["r"] * n
            for i in range(6):
                state[i] = "y"
            for i in range(10, 16):
                state[i] = "y"
        elif pos < green_ns + yellow_ns + green_ew:
            state = ["r"] * n
            for i in [6, 7, 8, 16, 17, 18]:
                state[i] = "G"
            for i in [9, 19]:
                state[i] = "g"
        else:
            state = ["r"] * n
            for i in range(6, 10):
                state[i] = "y"
            for i in range(16, 20):
                state[i] = "y"

    traci.trafficlight.setRedYellowGreenState(tls_id, "".join(state))


def collect_metrics():
    """收集当前仿真的关键指标"""
    veh_ids = traci.vehicle.getIDList()
    total_wait = 0.0
    total_speed = 0.0
    stopped = 0
    for vid in veh_ids:
        try:
            total_wait += traci.vehicle.getWaitingTime(vid)
            total_speed += traci.vehicle.getSpeed(vid)
            if traci.vehicle.getSpeed(vid) < 0.1:
                stopped += 1
        except Exception:
            pass
    n = max(len(veh_ids), 1)
    return {
        "vehicles": len(veh_ids),
        "total_wait": total_wait,
        "avg_wait": total_wait / n,
        "avg_speed": total_speed / n,
        "stopped": stopped,
        "stop_ratio": stopped / n,
    }


def run_simulation(name, gui, step_len, max_steps, vph, ratio,
                   ltl, ltp, rtl, auto_run=True, quit_on_end=True,
                   ns_flow_ratio=0.7, collect_data=True):
    """运行一次仿真并返回指标数据

    Args:
        auto_run: True=自动运行至结束, False=手动步进模式
        quit_on_end: 自动运行结束后是否自动关闭SUMO进程
        ns_flow_ratio: 主干道流量占比 (默认0.7=70%)
    """
    sb = "sumo-gui" if gui else "sumo"
    check = os.system(f"{sb} --version >nul 2>&1")
    if check != 0:
        print("ERROR: SUMO not found in PATH")
        return None

    sumo_args = [sb, "-c", CFG, "--step-length", str(step_len),
                 "--begin", "0", "--end", str(max_steps * step_len),
                 "--start"]
    if not quit_on_end:
        sumo_args.append("--quit-on-end")
    traci.start(sumo_args)

    print(f"\n{'='*60}")
    print(f"  配置: {name}")
    print(f"  左转专用道={ltl}  左转保护信号={ltp}  右转专用道={rtl}")
    print(f"  车流量={vph} vph  步长={step_len}s  步数={max_steps}")
    print(f"  模式: {'自动运行' if auto_run else '手动步进'}")
    print(f"{'='*60}")

    tls_list = traci.trafficlight.getIDList()
    if not tls_list:
        print("ERROR: no traffic lights found!")
        traci.close()
        return None

    tls_id = tls_list[0]
    controlled = traci.trafficlight.getControlledLanes(tls_id)
    print(f"  受控车道数: {len(controlled)}")

    spawned = set()
    step_metrics = []
    cum_departed = 0
    cum_arrived = 0

    if auto_run:
        for step in range(max_steps):
            traci.simulationStep()
            spawn_vehicles(vph, ratio, step_len, step, spawned, ltl, rtl, ns_flow_ratio)
            apply_signal_phase(tls_id, step, step_len, ltp)
            cum_departed += traci.simulation.getDepartedNumber()
            cum_arrived += traci.simulation.getArrivedNumber()

            if step % 200 == 0 and collect_data:
                m = collect_metrics()
                m["step"] = step
                m["departed"] = traci.simulation.getDepartedNumber()
                m["arrived"] = traci.simulation.getArrivedNumber()
                step_metrics.append(m)
                ct = traci.simulation.getTime()
                print(f"  [t={ct:6.1f}s step={step:5d}] "
                      f"车辆={m['vehicles']:3d} 等待={m['avg_wait']:5.1f}s "
                      f"速度={m['avg_speed']:5.1f}m/s 停={m['stop_ratio']:.0%}")

        final = collect_metrics()
        collisions = traci.simulation.getCollidingVehiclesNumber()
        current_step = max_steps
    else:
        print("  仿真已暂停，等待手动开始...")
        print("  输入 's' 或回车: 运行一步仿真")
        print("  输入 数字(如100): 运行指定步数")
        print("  输入 'a': 切换到自动运行模式")
        print("  输入 'q': 退出并关闭")
        print()

        current_step = 0
        while True:
            try:
                cmd = input("命令> ").strip().lower()

                if cmd == 'q':
                    print("  退出仿真...")
                    break
                elif cmd == 's' or cmd == '':
                    if current_step >= max_steps:
                        print(f"  已达最大步数 {max_steps}")
                        continue
                    traci.simulationStep()
                    spawn_vehicles(vph, ratio, step_len, current_step, spawned, ltl, rtl, ns_flow_ratio)
                    apply_signal_phase(tls_id, current_step, step_len, ltp)
                    cum_departed += traci.simulation.getDepartedNumber()
                    cum_arrived += traci.simulation.getArrivedNumber()

                    if collect_data and current_step % 200 == 0:
                        m = collect_metrics()
                        m["step"] = current_step
                        m["departed"] = traci.simulation.getDepartedNumber()
                        m["arrived"] = traci.simulation.getArrivedNumber()
                        step_metrics.append(m)
                        ct = traci.simulation.getTime()
                        print(f"  [t={ct:6.1f}s step={current_step:5d}] "
                              f"车辆={m['vehicles']:3d} 等待={m['avg_wait']:5.1f}s")

                    current_step += 1
                    ct = traci.simulation.getTime()
                    veh_cnt = len(traci.vehicle.getIDList())
                    print(f"  [t={ct:.1f}s] step={current_step}: {veh_cnt}辆车")
                elif cmd.isdigit():
                    n = min(int(cmd), max_steps - current_step)
                    for _ in range(n):
                        traci.simulationStep()
                        spawn_vehicles(vph, ratio, step_len, current_step, spawned, ltl, rtl, ns_flow_ratio)
                        apply_signal_phase(tls_id, current_step, step_len, ltp)
                        cum_departed += traci.simulation.getDepartedNumber()
                        cum_arrived += traci.simulation.getArrivedNumber()

                        if collect_data and current_step % 200 == 0:
                            m = collect_metrics()
                            m["step"] = current_step
                            m["departed"] = traci.simulation.getDepartedNumber()
                            m["arrived"] = traci.simulation.getArrivedNumber()
                            step_metrics.append(m)
                            ct = traci.simulation.getTime()
                            print(f"  [t={ct:6.1f}s step={current_step:5d}] "
                                  f"车辆={m['vehicles']:3d} 等待={m['avg_wait']:5.1f}s")
                        current_step += 1
                    ct = traci.simulation.getTime()
                    veh_cnt = len(traci.vehicle.getIDList())
                    print(f"  [t={ct:.1f}s] 已运行{n}步, step={current_step}: {veh_cnt}辆车")
                elif cmd == 'a':
                    print("  切换到自动运行模式...")
                    for step in range(current_step, max_steps):
                        traci.simulationStep()
                        spawn_vehicles(vph, ratio, step_len, step, spawned, ltl, rtl, ns_flow_ratio)
                        apply_signal_phase(tls_id, step, step_len, ltp)
                        cum_departed += traci.simulation.getDepartedNumber()
                        cum_arrived += traci.simulation.getArrivedNumber()

                        if step % 200 == 0 and collect_data:
                            m = collect_metrics()
                            m["step"] = step
                            m["departed"] = traci.simulation.getDepartedNumber()
                            m["arrived"] = traci.simulation.getArrivedNumber()
                            step_metrics.append(m)
                            ct = traci.simulation.getTime()
                            print(f"  [t={ct:6.1f}s step={step:5d}] "
                                  f"车辆={m['vehicles']:3d} 等待={m['avg_wait']:5.1f}s "
                                  f"速度={m['avg_speed']:5.1f}m/s 停={m['stop_ratio']:.0%}")
                    current_step = max_steps
                    print(f"\n  仿真结束 [t={traci.simulation.getTime():.1f}s] (共{max_steps}步)")
                    break
                else:
                    print("  未知命令，有效命令: s/回车(单步), 数字(运行N步), a(自动), q(退出)")
            except (EOFError, KeyboardInterrupt):
                print("\n  中断退出...")
                break

        final = collect_metrics()
        collisions = traci.simulation.getCollidingVehiclesNumber()

    result = {
        "name": name,
        "ltl": ltl, "ltp": ltp, "rtl": rtl,
        "vph": vph,
        "departed": cum_departed,
        "arrived": cum_arrived,
        "throughput": cum_arrived,
        "collisions": collisions,
        "final_vehicles": final["vehicles"],
        "final_avg_wait": final["avg_wait"],
        "final_avg_speed": final["avg_speed"],
        "final_stop_ratio": final["stop_ratio"],
        "max_wait": max((m["avg_wait"] for m in step_metrics), default=0),
        "step_metrics": step_metrics,
    }

    if auto_run:
        print(f"\n  >>> [{name}] 完成: "
              f"发出={cum_departed} 到达={cum_arrived} "
              f"剩余={final['vehicles']} 碰撞={collisions} "
              f"平均等待={final['avg_wait']:.1f}s")
    else:
        print(f"\n  >>> [{name}] 手动模式结束: "
              f"发出={cum_departed} 到达={cum_arrived} "
              f"剩余={final['vehicles']} 步数={current_step}/{max_steps}")

    traci.close()
    return result


def run_comparison(args):
    """运行所有8种参数组合的对比分析"""
    configs = [
        ("A_基线",         False, False, False),
        ("B_仅右转专用道",   False, False, True),
        ("C_仅左转保护",     False, True,  False),
        ("D_左保护+右专",    False, True,  True),
        ("E_仅左转专用道",   True,  False, False),
        ("F_左专+右专",      True,  False, True),
        ("G_左专+左保护",    True,  True,  False),
        ("H_全优化",         True,  True,  True),
    ]

    results = []
    print("\n" + "=" * 70)
    print("  开始对比分析: 8种参数组合 x 每次仿真")
    print("=" * 70)
    print(f"  步长={args.step_length}s  步数={args.max_steps}  vph={args.vph}")
    print(f"  预计仿真时间: {args.max_steps * args.step_length}s\n")

    for name, ltl, ltp, rtl in configs:
        print(f"\n--- 运行配置: {name} ---")
        r = run_simulation(
            name=name,
            gui=False,
            step_len=args.step_length,
            max_steps=args.max_steps,
            vph=args.vph,
            ratio={"straight": 0.55, "right": 0.25, "left": 0.20},
            ltl=ltl, ltp=ltp, rtl=rtl,
            auto_run=True, quit_on_end=True,
            ns_flow_ratio=args.ns_flow_ratio,
            collect_data=True,
        )
        if r:
            results.append(r)
        time.sleep(0.5)

    generate_report(results, args)
    return results


def generate_report(results, args):
    """生成详细调试报告"""
    if not results:
        print("\n无结果可生成报告")
        return

    report_path = f"{BASE}/comparison_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False, default=str)

    print("\n")
    print("=" * 80)
    print("                    交通模拟对比分析报告")
    print("=" * 80)
    print(f"  仿真参数: 步长={args.step_length}s  步数={args.max_steps}  vph={args.vph}")
    print(f"  车道配置: NS主干道={NS_LANES}车道  EW支路={EW_LANES}车道")
    print(f"  报告保存: {report_path}")
    print("-" * 80)

    header = f"{'配置':20s} {'左专':4s} {'左保':4s} {'右专':4s} {'发出':6s} {'到达':6s} {'通过率':7s} {'碰撞':4s} {'均等s':7s} {'均速':6s}"
    print(header)
    print("-" * 80)

    for r in results:
        tr = r["arrived"] / max(r["departed"], 1)
        print(f"{r['name']:20s} {r['ltl']!s:4s} {r['ltp']!s:4s} {r['rtl']!s:4s} "
              f"{r['departed']:6d} {r['arrived']:6d} {tr:6.1%} "
              f"{r['collisions']:4d} {r['final_avg_wait']:6.1f}s {r['final_avg_speed']:5.1f}")

    print("-" * 80)

    print("\n--- 对比分析: 左转专用道影响 ---")
    analyze_factor(results, "ltl", "主干道左转专用道")

    print("\n--- 对比分析: 左转保护信号影响 ---")
    analyze_factor(results, "ltp", "主干道左转红灯保护")

    print("\n--- 对比分析: 右转专用道影响 ---")
    analyze_factor(results, "rtl", "主干道右转专用道")

    print("\n--- 最优配置 ---")
    best = max(results, key=lambda r: (r["arrived"], -r["final_avg_wait"]))
    print(f"  最高通过量: {best['name']} (到达={best['arrived']}, 等待={best['final_avg_wait']:.1f}s)")

    best_wait = min(results, key=lambda r: r["final_avg_wait"])
    print(f"  最低等待时间: {best_wait['name']} (等待={best_wait['final_avg_wait']:.1f}s, 到达={best_wait['arrived']})")

    best_speed = max(results, key=lambda r: r["final_avg_speed"])
    print(f"  最高平均速度: {best_speed['name']} (速度={best_speed['final_avg_speed']:.1f}m/s)")

    print("\n" + "=" * 80)
    print("  报告结束")
    print("=" * 80)


def analyze_factor(results, factor_key, factor_name):
    """分析单个因素对交通效率的影响"""
    on_results = [r for r in results if r[factor_key]]
    off_results = [r for r in results if not r[factor_key]]

    if not on_results or not off_results:
        print("  数据不足，无法完成分析")
        return

    on_avg_arrived = sum(r["arrived"] for r in on_results) / len(on_results)
    off_avg_arrived = sum(r["arrived"] for r in off_results) / len(off_results)
    on_avg_wait = sum(r["final_avg_wait"] for r in on_results) / len(on_results)
    off_avg_wait = sum(r["final_avg_wait"] for r in off_results) / len(off_results)
    on_avg_speed = sum(r["final_avg_speed"] for r in on_results) / len(on_results)
    off_avg_speed = sum(r["final_avg_speed"] for r in off_results) / len(off_results)
    on_avg_collisions = sum(r["collisions"] for r in on_results) / len(on_results)
    off_avg_collisions = sum(r["collisions"] for r in off_results) / len(off_results)

    throughput_change = (on_avg_arrived - off_avg_arrived) / max(off_avg_arrived, 1) * 100
    wait_change = (on_avg_wait - off_avg_wait) / max(off_avg_wait, 0.001) * 100
    speed_change = (on_avg_speed - off_avg_speed) / max(off_avg_speed, 0.001) * 100

    print(f"  {factor_name}启用:")
    print(f"    平均到达车辆: {on_avg_arrived:.1f} vs {off_avg_arrived:.1f} "
          f"({throughput_change:+.1f}%)")
    print(f"    平均等待时间: {on_avg_wait:.1f}s vs {off_avg_wait:.1f}s "
          f"({wait_change:+.1f}%)")
    print(f"    平均速度:     {on_avg_speed:.1f}m/s vs {off_avg_speed:.1f}m/s "
          f"({speed_change:+.1f}%)")
    print(f"    平均碰撞次数: {on_avg_collisions:.1f} vs {off_avg_collisions:.1f}")
    print(f"    样本数: 启用={len(on_results)} 未启用={len(off_results)}")


def run_single(args):
    """运行单个配置的仿真"""
    gui = not args.no_gui
    run_simulation(
        name="Manual",
        gui=gui,
        step_len=args.step_length,
        max_steps=args.max_steps,
        vph=args.vph,
        ratio={"straight": 0.55, "right": 0.25, "left": 0.20},
        ltl=args.left_turn_lane,
        ltp=args.left_turn_protect,
        rtl=args.right_turn_lane,
        auto_run=args.auto_run,
        quit_on_end=not args.no_quit_on_end,
        ns_flow_ratio=args.ns_flow_ratio,
        collect_data=True,
    )


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(
        description="Phase 3.1 - 多车道十字路口交通模拟对比分析"
    )
    ap.add_argument("--compare", action="store_true",
                    help="运行所有8种参数组合的对比分析")
    ap.add_argument("--left-turn-lane", action="store_true", default=False,
                    help="启用主干道左转专用道")
    ap.add_argument("--left-turn-protect", action="store_true", default=False,
                    help="启用主干道左转保护信号")
    ap.add_argument("--right-turn-lane", action="store_true", default=False,
                    help="启用主干道右转专用道")
    ap.add_argument("--max-steps", type=int, default=2000,
                    help="最大仿真步数 (默认2000)")
    ap.add_argument("--step-length", type=float, default=0.1,
                    help="仿真步长秒 (默认0.1)")
    ap.add_argument("--vph", type=int, default=3600,
                    help="每小时发车量 (默认3600)")
    ap.add_argument("--no-gui", action="store_true",
                    help="使用命令行模式 (sumo) 而非GUI")
    ap.add_argument("--no-auto-run", dest="auto_run", action="store_false",
                    default=True,
                    help="禁用自动运行，启用手动步进模式（回车单步/数字N步/a自动/q退出）")
    ap.add_argument("--no-quit-on-end", action="store_true", default=False,
                    help="仿真结束后不自动关闭SUMO进程")
    ap.add_argument("--ns-flow-ratio", type=float, default=0.7,
                    help="主干道(N/S)车流占总流量的比例 (默认0.7=70%%, 支路占30%%)")

    args = ap.parse_args()

    generate_files()

    if args.compare:
        run_comparison(args)
    else:
        run_single(args)
