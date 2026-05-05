#!/usr/bin/env python3
"""
阶段6：优化算法 - 交通信号优化和路径规划

本脚本演示如何实现交通信号的优化和车辆路径的规划，以提高交通效率。
"""

import os
import sys
import traci
import numpy as np
import random

def run_traffic_light_optimization(use_gui=True, step_length=0.1, max_steps=1500, auto_run=True, quit_on_end=True):
    """运行交通信号优化仿真

    Args:
        use_gui: 是否使用GUI模式
        step_length: 仿真步长（秒），默认0.1秒
        max_steps: 最大仿真步数，默认1500步
        auto_run: 是否自动运行仿真，False则等待手动开始
        quit_on_end: 仿真结束后是否自动关闭GUI
    """
    sumo_config = "../phase1_basic/simple.sumocfg"

    sumo_binary = "sumo-gui" if use_gui else "sumo"
    if not os.system(f"{sumo_binary} --version") == 0:
        print("错误：未找到SUMO可执行文件，请确保SUMO已安装并添加到系统路径中")
        return

    sumo_args = [
        sumo_binary,
        "-c", sumo_config,
        "--step-length", str(step_length),
        "--begin", "0",
        "--end", str(max_steps * step_length),
        "--start"
    ]

    if not quit_on_end:
        sumo_args.append("--quit-on-end")

    traci.start(sumo_args)

    expected_end_time = max_steps * step_length
    print(f"交通信号优化仿真已启动... (步长={step_length}s)")
    print(f"预计仿真时间: {expected_end_time}s (共{max_steps}步)")
    print(f"设置: auto_run={auto_run}, quit_on_end={quit_on_end}")
    print("提示：在GUI窗口中请将speed slider调到最低(0)以获得最慢速度")
    print("按Ctrl+C可以提前停止仿真\n")

    traffic_lights = traci.trafficlight.getIDList()

    waiting_times = {tl_id: [] for tl_id in traffic_lights}
    average_waiting_times = []

    if auto_run:
        for step in range(max_steps):
            traci.simulationStep()
            current_time = traci.simulation.getTime()

            if step % 100 == 0:
                vehicles = traci.vehicle.getIDList()
                print(f"[时间={current_time:.1f}s] 第{step}步: 道路上有{len(vehicles)}辆车")

            for tl_id in traffic_lights:
                lanes = traci.trafficlight.getControlledLanes(tl_id)

                total_waiting_time = 0
                for lane in lanes:
                    total_waiting_time += traci.lane.getWaitingTime(lane)

                waiting_times[tl_id].append(total_waiting_time)

                recent_waiting = waiting_times[tl_id][-10:] if len(waiting_times[tl_id]) >= 10 else waiting_times[tl_id]
                avg_waiting = sum(recent_waiting) / len(recent_waiting)

                if avg_waiting > 100:
                    traci.trafficlight.setRedYellowGreenState(tl_id, "GGGG")
                elif avg_waiting > 50:
                    traci.trafficlight.setRedYellowGreenState(tl_id, "GYYG")
                else:
                    traci.trafficlight.setRedYellowGreenState(tl_id, "RRRR")

            total_waiting = sum(sum(times) for times in waiting_times.values())
            avg_waiting = total_waiting / len(traffic_lights) if traffic_lights else 0
            average_waiting_times.append(avg_waiting)

        current_time = traci.simulation.getTime()
        print(f"\n仿真结束 [时间={current_time:.1f}s] (共{max_steps}步)")

        traci.close()
        print("交通信号优化仿真已关闭")

        print(f"\n优化后平均等待时间: {sum(average_waiting_times[-100:])/100:.2f} 秒")
        print("交通信号优化完成")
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

                    for tl_id in traffic_lights:
                        lanes = traci.trafficlight.getControlledLanes(tl_id)

                        total_waiting_time = 0
                        for lane in lanes:
                            total_waiting_time += traci.lane.getWaitingTime(lane)

                        waiting_times[tl_id].append(total_waiting_time)

                        recent_waiting = waiting_times[tl_id][-10:] if len(waiting_times[tl_id]) >= 10 else waiting_times[tl_id]
                        avg_waiting = sum(recent_waiting) / len(recent_waiting)

                        if avg_waiting > 100:
                            traci.trafficlight.setRedYellowGreenState(tl_id, "GGGG")
                        elif avg_waiting > 50:
                            traci.trafficlight.setRedYellowGreenState(tl_id, "GYYG")
                        else:
                            traci.trafficlight.setRedYellowGreenState(tl_id, "RRRR")

                    total_waiting = sum(sum(times) for times in waiting_times.values())
                    avg_waiting = total_waiting / len(traffic_lights) if traffic_lights else 0
                    average_waiting_times.append(avg_waiting)

                    vehicles = traci.vehicle.getIDList()
                    print(f"[时间={current_time:.1f}s] 第{current_step}步: {len(vehicles)}辆车")
                elif cmd.isdigit():
                    steps = int(cmd)
                    for i in range(steps):
                        traci.simulationStep()
                        current_step += 1
                        current_time = traci.simulation.getTime()

                        for tl_id in traffic_lights:
                            lanes = traci.trafficlight.getControlledLanes(tl_id)

                            total_waiting_time = 0
                            for lane in lanes:
                                total_waiting_time += traci.lane.getWaitingTime(lane)

                            waiting_times[tl_id].append(total_waiting_time)

                            recent_waiting = waiting_times[tl_id][-10:] if len(waiting_times[tl_id]) >= 10 else waiting_times[tl_id]
                            avg_waiting = sum(recent_waiting) / len(recent_waiting)

                            if avg_waiting > 100:
                                traci.trafficlight.setRedYellowGreenState(tl_id, "GGGG")
                            elif avg_waiting > 50:
                                traci.trafficlight.setRedYellowGreenState(tl_id, "GYYG")
                            else:
                                traci.trafficlight.setRedYellowGreenState(tl_id, "RRRR")

                        total_waiting = sum(sum(times) for times in waiting_times.values())
                        avg_waiting = total_waiting / len(traffic_lights) if traffic_lights else 0
                        average_waiting_times.append(avg_waiting)

                    vehicles = traci.vehicle.getIDList()
                    print(f"[时间={current_time:.1f}s] 已运行{steps}步，当前{current_step}步: {len(vehicles)}辆车")
                elif cmd == 'a':
                    print("切换到自动运行模式...")
                    for step in range(current_step, max_steps):
                        traci.simulationStep()
                        current_time = traci.simulation.getTime()

                        if step % 100 == 0:
                            vehicles = traci.vehicle.getIDList()
                            print(f"[时间={current_time:.1f}s] 第{step}步: 道路上有{len(vehicles)}辆车")

                        for tl_id in traffic_lights:
                            lanes = traci.trafficlight.getControlledLanes(tl_id)

                            total_waiting_time = 0
                            for lane in lanes:
                                total_waiting_time += traci.lane.getWaitingTime(lane)

                            waiting_times[tl_id].append(total_waiting_time)

                            recent_waiting = waiting_times[tl_id][-10:] if len(waiting_times[tl_id]) >= 10 else waiting_times[tl_id]
                            avg_waiting = sum(recent_waiting) / len(recent_waiting)

                            if avg_waiting > 100:
                                traci.trafficlight.setRedYellowGreenState(tl_id, "GGGG")
                            elif avg_waiting > 50:
                                traci.trafficlight.setRedYellowGreenState(tl_id, "GYYG")
                            else:
                                traci.trafficlight.setRedYellowGreenState(tl_id, "RRRR")

                        total_waiting = sum(sum(times) for times in waiting_times.values())
                        avg_waiting = total_waiting / len(traffic_lights) if traffic_lights else 0
                        average_waiting_times.append(avg_waiting)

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
        print("交通信号优化仿真已关闭")

        if average_waiting_times:
            print(f"\n优化后平均等待时间: {sum(average_waiting_times[-100:])/100:.2f} 秒")
            print("交通信号优化完成")

def run_route_optimization(use_gui=True, step_length=0.1, max_steps=1500, auto_run=True, quit_on_end=True):
    """运行路径规划优化仿真"""
    sumo_config = "../phase1_basic/simple.sumocfg"

    sumo_binary = "sumo-gui" if use_gui else "sumo"
    if not os.system(f"{sumo_binary} --version") == 0:
        print("错误：未找到SUMO可执行文件，请确保SUMO已安装并添加到系统路径中")
        return

    sumo_args = [
        sumo_binary,
        "-c", sumo_config,
        "--step-length", str(step_length),
        "--begin", "0",
        "--end", str(max_steps * step_length),
        "--start"
    ]

    if not quit_on_end:
        sumo_args.append("--quit-on-end")

    traci.start(sumo_args)

    expected_end_time = max_steps * step_length
    print(f"\n路径规划优化仿真已启动... (步长={step_length}s)")
    print(f"预计仿真时间: {expected_end_time}s (共{max_steps}步)")

    possible_routes = [
        ["edge1", "edge2", "edge3"],
        ["edge1", "edge4", "edge3"],
        ["edge3", "edge2", "edge1"],
        ["edge3", "edge4", "edge1"]
    ]

    route_choices = {}

    if auto_run:
        for step in range(max_steps):
            traci.simulationStep()
            current_time = traci.simulation.getTime()

            if step % 100 == 0:
                vehicles = traci.vehicle.getIDList()
                print(f"[时间={current_time:.1f}s] 第{step}步: 道路上有{len(vehicles)}辆车")

            vehicles = traci.vehicle.getIDList()
            for vehicle_id in vehicles:
                if vehicle_id not in route_choices:
                    route_scores = []
                    for route in possible_routes:
                        congestion_score = 0
                        for edge in route:
                            congestion_score += traci.edge.getLastStepVehicleNumber(edge)
                        route_scores.append(congestion_score)

                    best_route_idx = np.argmin(route_scores)
                    best_route = possible_routes[best_route_idx]

                    traci.vehicle.setRoute(vehicle_id, best_route)
                    route_choices[vehicle_id] = best_route

                    if len(route_choices) <= 10:
                        print(f"为车辆 {vehicle_id} 分配最优路径: {' -> '.join(best_route)}")

        current_time = traci.simulation.getTime()
        print(f"\n仿真结束 [时间={current_time:.1f}s] (共{max_steps}步)")

        traci.close()
        print("路径规划优化仿真已关闭")

        print(f"\n共为 {len(route_choices)} 辆车分配了最优路径")
        print("路径规划优化完成")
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

                    vehicles = traci.vehicle.getIDList()
                    for vehicle_id in vehicles:
                        if vehicle_id not in route_choices:
                            route_scores = []
                            for route in possible_routes:
                                congestion_score = 0
                                for edge in route:
                                    congestion_score += traci.edge.getLastStepVehicleNumber(edge)
                                route_scores.append(congestion_score)

                            best_route_idx = np.argmin(route_scores)
                            best_route = possible_routes[best_route_idx]

                            traci.vehicle.setRoute(vehicle_id, best_route)
                            route_choices[vehicle_id] = best_route

                    print(f"[时间={current_time:.1f}s] 第{current_step}步: {len(vehicles)}辆车")
                elif cmd.isdigit():
                    steps = int(cmd)
                    for i in range(steps):
                        traci.simulationStep()
                        current_step += 1
                        current_time = traci.simulation.getTime()

                        vehicles = traci.vehicle.getIDList()
                        for vehicle_id in vehicles:
                            if vehicle_id not in route_choices:
                                route_scores = []
                                for route in possible_routes:
                                    congestion_score = 0
                                    for edge in route:
                                        congestion_score += traci.edge.getLastStepVehicleNumber(edge)
                                    route_scores.append(congestion_score)

                                best_route_idx = np.argmin(route_scores)
                                best_route = possible_routes[best_route_idx]

                                traci.vehicle.setRoute(vehicle_id, best_route)
                                route_choices[vehicle_id] = best_route

                    print(f"[时间={current_time:.1f}s] 已运行{steps}步，当前{current_step}步: {len(vehicles)}辆车")
                elif cmd == 'a':
                    print("切换到自动运行模式...")
                    for step in range(current_step, max_steps):
                        traci.simulationStep()
                        current_time = traci.simulation.getTime()

                        if step % 100 == 0:
                            vehicles = traci.vehicle.getIDList()
                            print(f"[时间={current_time:.1f}s] 第{step}步: 道路上有{len(vehicles)}辆车")

                        vehicles = traci.vehicle.getIDList()
                        for vehicle_id in vehicles:
                            if vehicle_id not in route_choices:
                                route_scores = []
                                for route in possible_routes:
                                    congestion_score = 0
                                    for edge in route:
                                        congestion_score += traci.edge.getLastStepVehicleNumber(edge)
                                    route_scores.append(congestion_score)

                                best_route_idx = np.argmin(route_scores)
                                best_route = possible_routes[best_route_idx]

                                traci.vehicle.setRoute(vehicle_id, best_route)
                                route_choices[vehicle_id] = best_route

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
        print("路径规划优化仿真已关闭")

        if route_choices:
            print(f"\n共为 {len(route_choices)} 辆车分配了最优路径")
            print("路径规划优化完成")

if __name__ == "__main__":
    # 示例1：手动控制模式运行交通信号优化
    run_traffic_light_optimization(use_gui=True, step_length=0.1, max_steps=1500, auto_run=False, quit_on_end=False)

    # 示例2：自动运行交通信号优化
    # run_traffic_light_optimization(use_gui=True, step_length=0.1, max_steps=1500, auto_run=True, quit_on_end=True)

    # 示例3：运行路径规划优化
    # run_route_optimization(use_gui=True, step_length=0.1, max_steps=1500, auto_run=True, quit_on_end=True)

    # 示例4：无GUI快速运行
    # run_traffic_light_optimization(use_gui=False, step_length=0.1, max_steps=1000, auto_run=True, quit_on_end=True)