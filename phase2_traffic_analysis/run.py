#!/usr/bin/env python3
"""
阶段2：交通流量分析 - 统计交通流量和车辆行为

本脚本演示如何通过Python收集SUMO仿真中的交通数据，并进行基本的分析。
"""

import os
import sys
import traci
import pandas as pd
import numpy as np

def run_simulation(use_gui=True, step_length=0.1, max_steps=1000, auto_run=True, quit_on_end=True):
    """运行SUMO仿真并收集交通数据

    Args:
        use_gui: 是否使用GUI模式
        step_length: 仿真步长（秒），默认0.1秒
        max_steps: 最大仿真步数，默认1000步
        auto_run: 是否自动运行仿真，False则等待手动开始
        quit_on_end: 仿真结束后是否自动关闭GUI
    """
    # SUMO配置文件路径
    sumo_config = "../phase1_basic/simple.sumocfg"

    # 选择使用sumo还是sumo-gui
    sumo_binary = "sumo-gui" if use_gui else "sumo"
    if not os.system(f"{sumo_binary} --version") == 0:
        print("错误：未找到SUMO可执行文件，请确保SUMO已安装并添加到系统路径中")
        return

    # 构建SUMO启动参数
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

    # 启动SUMO仿真
    traci.start(sumo_args)

    expected_end_time = max_steps * step_length
    print(f"SUMO仿真已启动... (步长={step_length}s)")
    print(f"预计仿真时间: {expected_end_time}s (共{max_steps}步)")
    print(f"设置: auto_run={auto_run}, quit_on_end={quit_on_end}")
    print("提示：在GUI窗口中请将speed slider调到最低(0)以获得最慢速度")
    print("按Ctrl+C可以提前停止仿真\n")

    # 数据收集
    step_data = []
    vehicle_data = {}

    if auto_run:
        # 自动运行仿真
        for step in range(max_steps):
            traci.simulationStep()
            current_time = traci.simulation.getTime()

            # 每步收集的数据
            vehicles = traci.vehicle.getIDList()
            step_data.append({
                'step': step,
                'time': current_time,
                'vehicle_count': len(vehicles),
                'average_speed': np.mean([traci.vehicle.getSpeed(v) for v in vehicles]) if vehicles else 0
            })

            # 收集每辆车的数据
            for vehicle_id in vehicles:
                if vehicle_id not in vehicle_data:
                    vehicle_data[vehicle_id] = {
                        'start_time': step,
                        'route': traci.vehicle.getRoute(vehicle_id),
                        'speeds': [],
                        'positions': []
                    }

                vehicle_data[vehicle_id]['speeds'].append(traci.vehicle.getSpeed(vehicle_id))
                vehicle_data[vehicle_id]['positions'].append(traci.vehicle.getPosition(vehicle_id))

            # 每100步输出一次信息
            if step % 100 == 0:
                print(f"[时间={current_time:.1f}s] 第{step}步: 道路上有{len(vehicles)}辆车")

        # 输出最终统计信息
        current_time = traci.simulation.getTime()
        print(f"\n仿真结束 [时间={current_time:.1f}s] (共{max_steps}步)")

        # 关闭仿真
        traci.close()
        print("SUMO仿真已关闭")

        # 分析数据
        analyze_data(step_data, vehicle_data)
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
                    # 运行一步
                    traci.simulationStep()
                    current_step += 1
                    current_time = traci.simulation.getTime()

                    vehicles = traci.vehicle.getIDList()
                    step_data.append({
                        'step': current_step,
                        'time': current_time,
                        'vehicle_count': len(vehicles),
                        'average_speed': np.mean([traci.vehicle.getSpeed(v) for v in vehicles]) if vehicles else 0
                    })

                    for vehicle_id in vehicles:
                        if vehicle_id not in vehicle_data:
                            vehicle_data[vehicle_id] = {
                                'start_time': current_step,
                                'route': traci.vehicle.getRoute(vehicle_id),
                                'speeds': [],
                                'positions': []
                            }
                        vehicle_data[vehicle_id]['speeds'].append(traci.vehicle.getSpeed(vehicle_id))
                        vehicle_data[vehicle_id]['positions'].append(traci.vehicle.getPosition(vehicle_id))

                    print(f"[时间={current_time:.1f}s] 第{current_step}步: {len(vehicles)}辆车")
                elif cmd.isdigit():
                    # 运行指定步数
                    steps = int(cmd)
                    for i in range(steps):
                        traci.simulationStep()
                        current_step += 1
                        current_time = traci.simulation.getTime()

                        vehicles = traci.vehicle.getIDList()
                        step_data.append({
                            'step': current_step,
                            'time': current_time,
                            'vehicle_count': len(vehicles),
                            'average_speed': np.mean([traci.vehicle.getSpeed(v) for v in vehicles]) if vehicles else 0
                        })

                        for vehicle_id in vehicles:
                            if vehicle_id not in vehicle_data:
                                vehicle_data[vehicle_id] = {
                                    'start_time': current_step,
                                    'route': traci.vehicle.getRoute(vehicle_id),
                                    'speeds': [],
                                    'positions': []
                                }
                            vehicle_data[vehicle_id]['speeds'].append(traci.vehicle.getSpeed(vehicle_id))
                            vehicle_data[vehicle_id]['positions'].append(traci.vehicle.getPosition(vehicle_id))

                    current_time = traci.simulation.getTime()
                    print(f"[时间={current_time:.1f}s] 已运行{steps}步，当前{current_step}步: {len(vehicles)}辆车")
                elif cmd == 'a':
                    print("切换到自动运行模式...")
                    # 自动运行剩余步数
                    for step in range(current_step, max_steps):
                        traci.simulationStep()
                        current_time = traci.simulation.getTime()

                        vehicles = traci.vehicle.getIDList()
                        step_data.append({
                            'step': step,
                            'time': current_time,
                            'vehicle_count': len(vehicles),
                            'average_speed': np.mean([traci.vehicle.getSpeed(v) for v in vehicles]) if vehicles else 0
                        })

                        for vehicle_id in vehicles:
                            if vehicle_id not in vehicle_data:
                                vehicle_data[vehicle_id] = {
                                    'start_time': step,
                                    'route': traci.vehicle.getRoute(vehicle_id),
                                    'speeds': [],
                                    'positions': []
                                }
                            vehicle_data[vehicle_id]['speeds'].append(traci.vehicle.getSpeed(vehicle_id))
                            vehicle_data[vehicle_id]['positions'].append(traci.vehicle.getPosition(vehicle_id))

                        if step % 100 == 0:
                            print(f"[时间={current_time:.1f}s] 第{step}步: {len(vehicles)}辆车")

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

        # 关闭仿真
        traci.close()
        print("SUMO仿真已关闭")

        # 分析数据
        if step_data:
            analyze_data(step_data, vehicle_data)

def analyze_data(step_data, vehicle_data):
    """分析收集到的交通数据"""
    step_df = pd.DataFrame(step_data)

    step_df['step_group'] = step_df['step'] // 100
    group_stats = step_df.groupby('step_group').agg({
        'vehicle_count': 'mean',
        'average_speed': 'mean'
    }).reset_index()

    print("\n=== 每100步交通统计 ===")
    for _, row in group_stats.iterrows():
        print(f"第{row['step_group']*100}-{(row['step_group']+1)*100}步: 平均车辆数={row['vehicle_count']:.2f}, 平均速度={row['average_speed']:.2f} m/s")

    print("\n=== 车辆行驶分析 ===")
    print(f"总车辆数: {len(vehicle_data)}")

    if vehicle_data:
        avg_speeds = []
        for vid, data in vehicle_data.items():
            if data['speeds']:
                avg_speed = np.mean(data['speeds'])
                avg_speeds.append(avg_speed)

        if avg_speeds:
            print(f"所有车辆的平均速度: {np.mean(avg_speeds):.2f} m/s")
            print(f"车辆速度范围: {min(avg_speeds):.2f} - {max(avg_speeds):.2f} m/s")

    step_df.to_csv('traffic_analysis.csv', index=False)
    print("\n数据已保存到 traffic_analysis.csv 文件")

if __name__ == "__main__":
    # 示例1：手动控制模式
    run_simulation(use_gui=True, step_length=0.1, max_steps=1000, auto_run=False, quit_on_end=False)

    # 示例2：自动运行
    # run_simulation(use_gui=True, step_length=0.1, max_steps=1000, auto_run=True, quit_on_end=True)

    # 示例3：无GUI快速运行
    # run_simulation(use_gui=False, step_length=0.1, max_steps=1000, auto_run=True, quit_on_end=True)