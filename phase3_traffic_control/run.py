#!/usr/bin/env python3
"""
阶段3：交通控制 - 实现基本的交通信号灯控制

本脚本演示如何通过Python控制SUMO中的交通信号灯，实现不同的信号控制策略。

网络: 四向十字路口，center节点为traffic_light类型

车流控制参数:
  vehicles_per_hour: 每小时总发车量（默认3600）
  flow_ratio: 方向占比 {'straight': 0.50, 'right': 0.25, 'left': 0.15, 'uturn': 0.10}
"""

import os
import sys
import traci
import random
import math

STATE_NS_GREEN  = "GGggrrrrGGggrrrr"
STATE_NS_YELLOW = "yyyyrrrryyyyrrrr"
STATE_EW_GREEN  = "rrrrGGggrrrrGGgg"
STATE_EW_YELLOW = "rrrryyyyrrrryyyy"

TURN_RULES = {
    "N": {"straight": "N2S", "right": "N2W", "left": "N2E", "uturn": "N2N"},
    "S": {"straight": "S2N", "right": "S2E", "left": "S2W", "uturn": "S2S"},
    "E": {"straight": "E2W", "right": "E2N", "left": "E2S", "uturn": "E2E"},
    "W": {"straight": "W2E", "right": "W2S", "left": "W2N", "uturn": "W2W"},
}

DEFAULT_FLOW_RATIO = {"straight": 0.50, "right": 0.25, "left": 0.15, "uturn": 0.10}


def spawn_vehicles(vehicles_per_hour, flow_ratio, step_length, current_time, step, spawned):
    """根据车流占比参数生成车辆

    总发车量 vehicles_per_hour 均匀分配到 N/S/E/W 四个方向，
    每个方向再按 flow_ratio 分配到 straight/right/left/uturn。

    Args:
        vehicles_per_hour: 每小时总发车量
        flow_ratio: 方向占比字典
        step_length: 仿真步长（秒）
        current_time: 当前仿真时间
        step: 当前步数
        spawned: 已生成车辆集合
    """
    directions = ["N", "S", "E", "W"]
    vph_per_dir = vehicles_per_hour / len(directions)

    for d in directions:
        accum = 0.0
        for turn_type, ratio in flow_ratio.items():
            accum += ratio
            vph = vph_per_dir * ratio
            if vph <= 0:
                continue
            period_seconds = 3600.0 / vph
            period_steps = max(1, int(period_seconds / step_length))
            base_start_step = int(accum * period_steps)
            if step >= base_start_step and (step - base_start_step) % period_steps == 0:
                route_id = TURN_RULES[d][turn_type]
                veh_id = f"{d}_{turn_type}_{step}"
                if veh_id not in spawned:
                    try:
                        traci.vehicle.add(veh_id, route_id, typeID="car")
                        spawned.add(veh_id)
                    except:
                        pass


def apply_fixed_phase(traffic_lights, step, green_steps, yellow_steps):
    cycle_steps = green_steps * 2 + yellow_steps * 2
    pos = step % cycle_steps
    if pos < green_steps:
        state, name = STATE_NS_GREEN, "NS Green"
    elif pos < green_steps + yellow_steps:
        state, name = STATE_NS_YELLOW, "NS Yellow"
    elif pos < green_steps * 2 + yellow_steps:
        state, name = STATE_EW_GREEN, "EW Green"
    else:
        state, name = STATE_EW_YELLOW, "EW Yellow"
    for tl_id in traffic_lights:
        traci.trafficlight.setRedYellowGreenState(tl_id, state)
    return name


def count_direction_vehicles():
    """统计当前各方向直行/右转/左转/调头车辆数"""
    result = {"straight": 0, "right": 0, "left": 0, "uturn": 0}
    for veh_id in traci.vehicle.getIDList():
        route_id = traci.vehicle.getRouteID(veh_id)
        for direction_rules in TURN_RULES.values():
            for turn_type, rid in direction_rules.items():
                if rid == route_id:
                    result[turn_type] += 1
                    break
    return result


def run_simulation(use_gui=True, step_length=0.1, max_steps=1000,
                   auto_run=True, quit_on_end=True,
                   vehicles_per_hour=3600, flow_ratio=None):
    """运行固定周期交通信号灯控制

    Args:
        use_gui: 是否使用GUI模式
        step_length: 仿真步长（秒），默认0.1秒
        max_steps: 最大仿真步数
        auto_run: 是否自动运行仿真
        quit_on_end: 仿真结束后是否自动关闭GUI
        vehicles_per_hour: 每小时总发车量，默认3600
        flow_ratio: 方向占比字典，默认 {'straight':0.50, 'right':0.25, 'left':0.15, 'uturn':0.10}
    """
    if flow_ratio is None:
        flow_ratio = DEFAULT_FLOW_RATIO

    total = sum(flow_ratio.values())
    if abs(total - 1.0) > 0.001:
        print(f"警告: flow_ratio 总和 = {total:.2f}，已自动归一化")
        flow_ratio = {k: v / total for k, v in flow_ratio.items()}

    sumo_config = "simple_intersection.sumocfg"
    sumo_binary = "sumo-gui" if use_gui else "sumo"

    if os.system(f"{sumo_binary} --version") != 0:
        print("错误：未找到SUMO可执行文件，请确保SUMO已安装并添加到系统路径中")
        return

    sumo_args = [
        sumo_binary, "-c", sumo_config,
        "--step-length", str(step_length),
        "--begin", "0",
        "--end", str(max_steps * step_length),
        "--start"
    ]
    if not quit_on_end:
        sumo_args.append("--quit-on-end")

    traci.start(sumo_args)

    expected_end_time = max_steps * step_length
    print(f"SUMO仿真已启动... (步长={step_length}s)")
    print(f"预计仿真时间: {expected_end_time}s (共{max_steps}步)")
    print(f"总发车量: {vehicles_per_hour} 辆/时")
    print(f"车流占比: 直行={flow_ratio['straight']:.0%} 右转={flow_ratio['right']:.0%} 左转={flow_ratio['left']:.0%} 调头={flow_ratio['uturn']:.0%}")
    print(f"设置: auto_run={auto_run}, quit_on_end={quit_on_end}")
    print("提示：在GUI窗口中请将speed slider调到最低(0)以获得最慢速度")
    print("按Ctrl+C可以提前停止仿真\n")

    traffic_lights = traci.trafficlight.getIDList()
    print(f"发现 {len(traffic_lights)} 个交通信号灯: {traffic_lights}")

    for tl_id in traffic_lights:
        traci.trafficlight.setProgram(tl_id, "0")

    green_steps = int(30 / step_length)
    yellow_steps = int(5 / step_length)
    spawned = set()

    if auto_run:
        for step in range(max_steps):
            traci.simulationStep()
            current_time = traci.simulation.getTime()

            spawn_vehicles(vehicles_per_hour, flow_ratio, step_length, current_time, step, spawned)
            phase_name = apply_fixed_phase(traffic_lights, step, green_steps, yellow_steps)

            if step % 200 == 0:
                vehicles = traci.vehicle.getIDList()
                counts = count_direction_vehicles()
                print(f"[时间={current_time:.1f}s] 第{step}步 [{phase_name}]: "
                      f"{len(vehicles)}辆车 "
                      f"(直:{counts['straight']} 右:{counts['right']} 左:{counts['left']} 调:{counts['uturn']})")

        current_time = traci.simulation.getTime()
        vehicles = traci.vehicle.getIDList()
        counts = count_direction_vehicles()
        print(f"\n仿真结束 [时间={current_time:.1f}s] (共{max_steps}步)")
        print(f"当前车辆: {len(vehicles)} (直:{counts['straight']} 右:{counts['right']} 左:{counts['left']} 调:{counts['uturn']})")

        traci.close()
        print("SUMO仿真已关闭")
    else:
        print("仿真已暂停，等待手动开始...")
        print("在GUI中点击播放按钮或手动输入命令来控制仿真")
        print("  - 输入 's' 或直接按回车: 运行一步仿真")
        print("  - 输入数字(如100): 运行指定步数")
        print("  - 输入 'a': 切换到自动运行模式")
        print("  - 输入 'q': 退出并关闭")
        print()

        current_step = 0
        while True:
            try:
                cmd = input("命令> ").strip().lower()

                if cmd == 'q':
                    print("退出仿真...")
                    break
                elif cmd == 's' or cmd == '':
                    traci.simulationStep()
                    current_step += 1
                    current_time = traci.simulation.getTime()

                    spawn_vehicles(vehicles_per_hour, flow_ratio, step_length, current_time, current_step, spawned)
                    phase_name = apply_fixed_phase(traffic_lights, current_step, green_steps, yellow_steps)

                    vehicles = traci.vehicle.getIDList()
                    print(f"[时间={current_time:.1f}s] 第{current_step}步 [{phase_name}]: {len(vehicles)}辆车")
                elif cmd.isdigit():
                    steps = int(cmd)
                    for i in range(steps):
                        traci.simulationStep()
                        current_step += 1
                        current_time = traci.simulation.getTime()
                        spawn_vehicles(vehicles_per_hour, flow_ratio, step_length, current_time, current_step, spawned)
                        apply_fixed_phase(traffic_lights, current_step, green_steps, yellow_steps)

                    vehicles = traci.vehicle.getIDList()
                    print(f"[时间={current_time:.1f}s] 已运行{steps}步，当前{current_step}步: {len(vehicles)}辆车")
                elif cmd == 'a':
                    print("切换到自动运行模式...")
                    for step in range(current_step, max_steps):
                        traci.simulationStep()
                        current_time = traci.simulation.getTime()

                        spawn_vehicles(vehicles_per_hour, flow_ratio, step_length, current_time, step, spawned)
                        phase_name = apply_fixed_phase(traffic_lights, step, green_steps, yellow_steps)

                        if step % 200 == 0:
                            vehicles = traci.vehicle.getIDList()
                            print(f"[时间={current_time:.1f}s] 第{step}步 [{phase_name}]: {len(vehicles)}辆车")

                    current_time = traci.simulation.getTime()
                    print(f"\n仿真结束 [时间={current_time:.1f}s] (共{max_steps}步)")
                    break
                else:
                    print("未知命令，有效命令: s/回车(单步), 数字(运行N步), a(自动), q(退出)")
            except EOFError:
                print("\n输入结束，退出...")
                break
            except KeyboardInterrupt:
                print("\n中断退出...")
                break

        traci.close()
        print("SUMO仿真已关闭")


def run_adaptive_control(use_gui=True, step_length=0.1, max_steps=1000,
                         auto_run=True, quit_on_end=True,
                         vehicles_per_hour=3600, flow_ratio=None):
    """运行自适应交通信号灯控制 - 根据等待车辆数分配绿灯"""
    if flow_ratio is None:
        flow_ratio = DEFAULT_FLOW_RATIO

    total = sum(flow_ratio.values())
    if abs(total - 1.0) > 0.001:
        flow_ratio = {k: v / total for k, v in flow_ratio.items()}

    sumo_config = "simple_intersection.sumocfg"
    sumo_binary = "sumo-gui" if use_gui else "sumo"

    if os.system(f"{sumo_binary} --version") != 0:
        print("错误：未找到SUMO可执行文件，请确保SUMO已安装并添加到系统路径中")
        return

    sumo_args = [
        sumo_binary, "-c", sumo_config,
        "--step-length", str(step_length),
        "--begin", "0",
        "--end", str(max_steps * step_length),
        "--start"
    ]
    if not quit_on_end:
        sumo_args.append("--quit-on-end")

    traci.start(sumo_args)

    expected_end_time = max_steps * step_length
    print(f"\n自适应交通信号灯控制... (步长={step_length}s)")
    print(f"预计仿真时间: {expected_end_time}s (共{max_steps}步)")
    print(f"总发车量: {vehicles_per_hour} 辆/时")
    print(f"车流占比: 直行={flow_ratio['straight']:.0%} 右转={flow_ratio['right']:.0%} 左转={flow_ratio['left']:.0%} 调头={flow_ratio['uturn']:.0%}")

    traffic_lights = traci.trafficlight.getIDList()
    print(f"交通信号灯: {traffic_lights}")

    min_green_steps = int(5 / step_length)
    current_phase = 0
    phase_timer = 0
    spawned = set()

    def adaptive_step_logic():
        nonlocal current_phase, phase_timer
        if phase_timer <= 0:
            ns_waiting = 0
            ew_waiting = 0
            for tl_id in traffic_lights:
                for lane in traci.trafficlight.getControlledLanes(tl_id):
                    veh_count = traci.lane.getLastStepVehicleNumber(lane)
                    if 'N_' in lane or 'S_' in lane:
                        ns_waiting += veh_count
                    elif 'E_' in lane or 'W_' in lane:
                        ew_waiting += veh_count

            if ns_waiting == 0 and ew_waiting == 0:
                phase_timer = min_green_steps
            elif ns_waiting >= ew_waiting:
                current_phase = 0
                phase_timer = max(min_green_steps, ns_waiting * 4)
            else:
                current_phase = 1
                phase_timer = max(min_green_steps, ew_waiting * 4)

        phase_timer -= 1
        for tl_id in traffic_lights:
            if current_phase == 0:
                traci.trafficlight.setRedYellowGreenState(tl_id, STATE_NS_GREEN)
            else:
                traci.trafficlight.setRedYellowGreenState(tl_id, STATE_EW_GREEN)

        return "NS Green" if current_phase == 0 else "EW Green"

    if auto_run:
        for step in range(max_steps):
            traci.simulationStep()
            current_time = traci.simulation.getTime()

            spawn_vehicles(vehicles_per_hour, flow_ratio, step_length, current_time, step, spawned)
            phase_label = adaptive_step_logic()

            if step % 200 == 0:
                vehicles = traci.vehicle.getIDList()
                counts = count_direction_vehicles()
                print(f"[时间={current_time:.1f}s] 第{step}步 [{phase_label}]: "
                      f"{len(vehicles)}辆车 "
                      f"(直:{counts['straight']} 右:{counts['right']} 左:{counts['left']} 调:{counts['uturn']})")

        current_time = traci.simulation.getTime()
        print(f"\n仿真结束 [时间={current_time:.1f}s] (共{max_steps}步)")

        traci.close()
        print("自适应控制仿真已关闭")
    else:
        print("仿真已暂停，等待手动开始...")
        print("  - 输入 's' 或直接按回车: 运行一步仿真")
        print("  - 输入数字(如100): 运行指定步数")
        print("  - 输入 'a': 切换到自动运行模式")
        print("  - 输入 'q': 退出并关闭")
        print()

        current_step = 0
        while True:
            try:
                cmd = input("命令> ").strip().lower()

                if cmd == 'q':
                    print("退出仿真...")
                    break
                elif cmd == 's' or cmd == '':
                    traci.simulationStep()
                    current_step += 1
                    current_time = traci.simulation.getTime()

                    spawn_vehicles(vehicles_per_hour, flow_ratio, step_length, current_time, current_step, spawned)
                    phase_label = adaptive_step_logic()

                    vehicles = traci.vehicle.getIDList()
                    print(f"[时间={current_time:.1f}s] 第{current_step}步 [{phase_label}]: {len(vehicles)}辆车")
                elif cmd.isdigit():
                    steps = int(cmd)
                    for i in range(steps):
                        traci.simulationStep()
                        current_step += 1
                        current_time = traci.simulation.getTime()
                        spawn_vehicles(vehicles_per_hour, flow_ratio, step_length, current_time, current_step, spawned)
                        adaptive_step_logic()

                    vehicles = traci.vehicle.getIDList()
                    print(f"[时间={current_time:.1f}s] 已运行{steps}步，当前{current_step}步 [{phase_label}]: {len(vehicles)}辆车")
                elif cmd == 'a':
                    print("切换到自动运行模式...")
                    for step in range(current_step, max_steps):
                        traci.simulationStep()
                        current_time = traci.simulation.getTime()

                        spawn_vehicles(vehicles_per_hour, flow_ratio, step_length, current_time, step, spawned)
                        phase_label = adaptive_step_logic()

                        if step % 200 == 0:
                            vehicles = traci.vehicle.getIDList()
                            print(f"[时间={current_time:.1f}s] 第{step}步 [{phase_label}]: {len(vehicles)}辆车")

                    current_time = traci.simulation.getTime()
                    print(f"\n仿真结束 [时间={current_time:.1f}s] (共{max_steps}步)")
                    break
                else:
                    print("未知命令，有效命令: s/回车(单步), 数字(运行N步), a(自动), q(退出)")
            except EOFError:
                print("\n输入结束，退出...")
                break
            except KeyboardInterrupt:
                print("\n中断退出...")
                break

        traci.close()
        print("自适应控制仿真已关闭")


if __name__ == "__main__":
    # 示例1：手动控制，默认车流占比 (直行50%, 右转25%, 左转15%, 调头10%)
    run_simulation(use_gui=True, step_length=0.1, max_steps=2000, auto_run=False, quit_on_end=False)

    # 示例2：自动运行，自定义车流占比
    # run_simulation(
    #     use_gui=True, step_length=0.1, max_steps=2000, auto_run=True, quit_on_end=True,
    #     vehicles_per_hour=2400,
    #     flow_ratio={"straight": 0.60, "right": 0.20, "left": 0.15, "uturn": 0.05}
    # )

    # 示例3：自适应控制 + 自定义车流
    # run_adaptive_control(
    #     use_gui=True, step_length=0.1, max_steps=2000, auto_run=True, quit_on_end=True,
    #     vehicles_per_hour=3600,
    #     flow_ratio={"straight": 0.50, "right": 0.25, "left": 0.15, "uturn": 0.10}
    # )

    # 示例4：无GUI快速运行
    # run_simulation(use_gui=False, step_length=0.1, max_steps=1000, auto_run=True, quit_on_end=True)