#!/usr/bin/env python3
"""
阶段4：高级仿真 - 多车辆类型和复杂网络

本脚本演示如何在复杂网络中模拟多种类型的车辆，并分析它们的行为。
"""

import os
import sys
import traci
import pandas as pd
import numpy as np

def run_simulation(use_gui=True, step_length=0.1, max_steps=1000, auto_run=True, quit_on_end=True):
    """运行复杂网络的SUMO仿真

    Args:
        use_gui: 是否使用GUI模式
        step_length: 仿真步长（秒），默认0.1秒
        max_steps: 最大仿真步数，默认1000步
        auto_run: 是否自动运行仿真，False则等待手动开始
        quit_on_end: 仿真结束后是否自动关闭GUI
    """
    sumo_config = "complex.sumocfg"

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
    print(f"复杂网络仿真已启动... (步长={step_length}s)")
    print(f"预计仿真时间: {expected_end_time}s (共{max_steps}步)")
    print(f"设置: auto_run={auto_run}, quit_on_end={quit_on_end}")
    print("提示：在GUI窗口中请将speed slider调到最低(0)以获得最慢速度")
    print("按Ctrl+C可以提前停止仿真\n")

    step_data = []
    vehicle_type_data = {}

    if auto_run:
        for step in range(max_steps):
            traci.simulationStep()
            current_time = traci.simulation.getTime()

            vehicles = traci.vehicle.getIDList()

            type_count = {}
            for vehicle_id in vehicles:
                vtype = traci.vehicle.getTypeID(vehicle_id)
                if vtype not in type_count:
                    type_count[vtype] = 0
                type_count[vtype] += 1

            step_data.append({
                'step': step,
                'time': current_time,
                'total_vehicles': len(vehicles),
                'car_count': type_count.get('car', 0),
                'bus_count': type_count.get('bus', 0),
                'truck_count': type_count.get('truck', 0)
            })

            for vehicle_id in vehicles:
                vtype = traci.vehicle.getTypeID(vehicle_id)
                if vtype not in vehicle_type_data:
                    vehicle_type_data[vtype] = []

                vehicle_type_data[vtype].append({
                    'step': step,
                    'speed': traci.vehicle.getSpeed(vehicle_id),
                    'position': traci.vehicle.getPosition(vehicle_id)
                })

            if step % 100 == 0:
                print(f"[时间={current_time:.1f}s] 第{step}步: {len(vehicles)}辆车")

        current_time = traci.simulation.getTime()
        print(f"\n仿真结束 [时间={current_time:.1f}s] (共{max_steps}步)")

        traci.close()
        print("SUMO仿真已关闭")

        analyze_data(step_data, vehicle_type_data)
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

                    vehicles = traci.vehicle.getIDList()

                    type_count = {}
                    for vehicle_id in vehicles:
                        vtype = traci.vehicle.getTypeID(vehicle_id)
                        if vtype not in type_count:
                            type_count[vtype] = 0
                        type_count[vtype] += 1

                    step_data.append({
                        'step': current_step,
                        'time': current_time,
                        'total_vehicles': len(vehicles),
                        'car_count': type_count.get('car', 0),
                        'bus_count': type_count.get('bus', 0),
                        'truck_count': type_count.get('truck', 0)
                    })

                    for vehicle_id in vehicles:
                        vtype = traci.vehicle.getTypeID(vehicle_id)
                        if vtype not in vehicle_type_data:
                            vehicle_type_data[vtype] = []

                        vehicle_type_data[vtype].append({
                            'step': current_step,
                            'speed': traci.vehicle.getSpeed(vehicle_id),
                            'position': traci.vehicle.getPosition(vehicle_id)
                        })

                    print(f"[时间={current_time:.1f}s] 第{current_step}步: {len(vehicles)}辆车")
                elif cmd.isdigit():
                    steps = int(cmd)
                    for i in range(steps):
                        traci.simulationStep()
                        current_step += 1
                        current_time = traci.simulation.getTime()

                        vehicles = traci.vehicle.getIDList()

                        type_count = {}
                        for vehicle_id in vehicles:
                            vtype = traci.vehicle.getTypeID(vehicle_id)
                            if vtype not in type_count:
                                type_count[vtype] = 0
                            type_count[vtype] += 1

                        step_data.append({
                            'step': current_step,
                            'time': current_time,
                            'total_vehicles': len(vehicles),
                            'car_count': type_count.get('car', 0),
                            'bus_count': type_count.get('bus', 0),
                            'truck_count': type_count.get('truck', 0)
                        })

                        for vehicle_id in vehicles:
                            vtype = traci.vehicle.getTypeID(vehicle_id)
                            if vtype not in vehicle_type_data:
                                vehicle_type_data[vtype] = []

                            vehicle_type_data[vtype].append({
                                'step': current_step,
                                'speed': traci.vehicle.getSpeed(vehicle_id),
                                'position': traci.vehicle.getPosition(vehicle_id)
                            })

                    vehicles = traci.vehicle.getIDList()
                    print(f"[时间={current_time:.1f}s] 已运行{steps}步，当前{current_step}步: {len(vehicles)}辆车")
                elif cmd == 'a':
                    print("切换到自动运行模式...")
                    for step in range(current_step, max_steps):
                        traci.simulationStep()
                        current_time = traci.simulation.getTime()

                        vehicles = traci.vehicle.getIDList()

                        type_count = {}
                        for vehicle_id in vehicles:
                            vtype = traci.vehicle.getTypeID(vehicle_id)
                            if vtype not in type_count:
                                type_count[vtype] = 0
                            type_count[vtype] += 1

                        step_data.append({
                            'step': step,
                            'time': current_time,
                            'total_vehicles': len(vehicles),
                            'car_count': type_count.get('car', 0),
                            'bus_count': type_count.get('bus', 0),
                            'truck_count': type_count.get('truck', 0)
                        })

                        for vehicle_id in vehicles:
                            vtype = traci.vehicle.getTypeID(vehicle_id)
                            if vtype not in vehicle_type_data:
                                vehicle_type_data[vtype] = []

                            vehicle_type_data[vtype].append({
                                'step': step,
                                'speed': traci.vehicle.getSpeed(vehicle_id),
                                'position': traci.vehicle.getPosition(vehicle_id)
                            })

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

        traci.close()
        print("SUMO仿真已关闭")

        if step_data:
            analyze_data(step_data, vehicle_type_data)

def analyze_data(step_data, vehicle_type_data):
    """分析收集到的交通数据"""
    step_df = pd.DataFrame(step_data)

    step_df['step_group'] = step_df['step'] // 100
    group_stats = step_df.groupby('step_group').agg({
        'total_vehicles': 'mean',
        'car_count': 'mean',
        'bus_count': 'mean',
        'truck_count': 'mean'
    }).reset_index()

    print("\n=== 每100步车辆类型统计 ===")
    for _, row in group_stats.iterrows():
        print(f"第{row['step_group']*100}-{(row['step_group']+1)*100}步: ")
        print(f"  总车辆数: {row['total_vehicles']:.2f}")
        print(f"  小汽车: {row['car_count']:.2f}")
        print(f"  公交车: {row['bus_count']:.2f}")
        print(f"  卡车: {row['truck_count']:.2f}")

    print("\n=== 车辆类型速度分析 ===")
    for vtype, data in vehicle_type_data.items():
        if data:
            speeds = [d['speed'] for d in data]
            avg_speed = np.mean(speeds)
            print(f"{vtype}: 平均速度 = {avg_speed:.2f} m/s")

    step_df.to_csv('complex_simulation_analysis.csv', index=False)
    print("\n数据已保存到 complex_simulation_analysis.csv 文件")

if __name__ == "__main__":
    # 示例1：手动控制模式
    run_simulation(use_gui=True, step_length=0.1, max_steps=1000, auto_run=False, quit_on_end=False)

    # 示例2：自动运行
    # run_simulation(use_gui=True, step_length=0.1, max_steps=1000, auto_run=True, quit_on_end=True)

    # 示例3：无GUI快速运行
    # run_simulation(use_gui=False, step_length=0.1, max_steps=1000, auto_run=True, quit_on_end=True)