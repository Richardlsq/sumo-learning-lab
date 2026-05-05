#!/usr/bin/env python3
"""
阶段5：数据可视化 - 实时数据采集和可视化

本脚本演示如何实时采集SUMO仿真数据并进行可视化展示。
"""

import os
import sys
import traci
import matplotlib.pyplot as plt
import numpy as np
from collections import deque

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial Unicode MS', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

def run_simulation(use_gui=True, step_length=0.1, max_steps=2000, auto_run=True, quit_on_end=True):
    """运行SUMO仿真并实时可视化数据

    Args:
        use_gui: 是否使用GUI模式
        step_length: 仿真步长（秒），默认0.1秒
        max_steps: 最大仿真步数，默认2000步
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
    print(f"SUMO仿真已启动... (步长={step_length}s)")
    print(f"预计仿真时间: {expected_end_time}s (共{max_steps}步)")
    print(f"设置: auto_run={auto_run}, quit_on_end={quit_on_end}")
    print("提示：在GUI窗口中请将speed slider调到最低(0)以获得最慢速度")
    print("按Ctrl+C可以提前停止仿真\n")

    max_data_points = 100
    step_deque = deque(maxlen=max_data_points)
    vehicle_count_deque = deque(maxlen=max_data_points)
    avg_speed_deque = deque(maxlen=max_data_points)

    plt.ion()
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8))
    line1, = ax1.plot([], [], 'b-', label='Vehicle Count')
    line2, = ax2.plot([], [], 'r-', label='Avg Speed')

    ax1.set_title('Real-time Vehicle Count')
    ax1.set_xlabel('Simulation Step')
    ax1.set_ylabel('Count')
    ax1.legend()
    ax1.grid(True)

    ax2.set_title('Real-time Average Speed')
    ax2.set_xlabel('Simulation Step')
    ax2.set_ylabel('Speed (m/s)')
    ax2.legend()
    ax2.grid(True)

    if auto_run:
        for step in range(max_steps):
            traci.simulationStep()
            current_time = traci.simulation.getTime()

            vehicles = traci.vehicle.getIDList()
            vehicle_count = len(vehicles)
            avg_speed = np.mean([traci.vehicle.getSpeed(v) for v in vehicles]) if vehicles else 0

            step_deque.append(step)
            vehicle_count_deque.append(vehicle_count)
            avg_speed_deque.append(avg_speed)

            line1.set_data(list(step_deque), list(vehicle_count_deque))
            line2.set_data(list(step_deque), list(avg_speed_deque))

            ax1.relim()
            ax1.autoscale_view()
            ax2.relim()
            ax2.autoscale_view()

            if step % 10 == 0:
                plt.tight_layout()
                plt.draw()
                plt.pause(0.01)

            if step % 100 == 0:
                print(f"[时间={current_time:.1f}s] 第{step}步: 道路上有{vehicle_count}辆车，平均速度{avg_speed:.2f} m/s")

        current_time = traci.simulation.getTime()
        print(f"\n仿真结束 [时间={current_time:.1f}s] (共{max_steps}步)")

        traci.close()
        print("SUMO仿真已关闭")

        plt.ioff()
        plt.show()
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
                    vehicle_count = len(vehicles)
                    avg_speed = np.mean([traci.vehicle.getSpeed(v) for v in vehicles]) if vehicles else 0

                    step_deque.append(current_step)
                    vehicle_count_deque.append(vehicle_count)
                    avg_speed_deque.append(avg_speed)

                    line1.set_data(list(step_deque), list(vehicle_count_deque))
                    line2.set_data(list(step_deque), list(avg_speed_deque))

                    ax1.relim()
                    ax1.autoscale_view()
                    ax2.relim()
                    ax2.autoscale_view()

                    plt.tight_layout()
                    plt.draw()
                    plt.pause(0.01)

                    print(f"[时间={current_time:.1f}s] 第{current_step}步: {vehicle_count}辆车，平均速度{avg_speed:.2f} m/s")
                elif cmd.isdigit():
                    steps = int(cmd)
                    for i in range(steps):
                        traci.simulationStep()
                        current_step += 1
                        current_time = traci.simulation.getTime()

                        vehicles = traci.vehicle.getIDList()
                        vehicle_count = len(vehicles)
                        avg_speed = np.mean([traci.vehicle.getSpeed(v) for v in vehicles]) if vehicles else 0

                        step_deque.append(current_step)
                        vehicle_count_deque.append(vehicle_count)
                        avg_speed_deque.append(avg_speed)

                        line1.set_data(list(step_deque), list(vehicle_count_deque))
                        line2.set_data(list(step_deque), list(avg_speed_deque))

                        ax1.relim()
                        ax1.autoscale_view()
                        ax2.relim()
                        ax2.autoscale_view()

                        if current_step % 10 == 0:
                            plt.tight_layout()
                            plt.draw()
                            plt.pause(0.01)

                    print(f"[时间={current_time:.1f}s] 已运行{steps}步，当前{current_step}步: {vehicle_count}辆车")
                elif cmd == 'a':
                    print("切换到自动运行模式...")
                    for step in range(current_step, max_steps):
                        traci.simulationStep()
                        current_time = traci.simulation.getTime()

                        vehicles = traci.vehicle.getIDList()
                        vehicle_count = len(vehicles)
                        avg_speed = np.mean([traci.vehicle.getSpeed(v) for v in vehicles]) if vehicles else 0

                        step_deque.append(step)
                        vehicle_count_deque.append(vehicle_count)
                        avg_speed_deque.append(avg_speed)

                        line1.set_data(list(step_deque), list(vehicle_count_deque))
                        line2.set_data(list(step_deque), list(avg_speed_deque))

                        ax1.relim()
                        ax1.autoscale_view()
                        ax2.relim()
                        ax2.autoscale_view()

                        if step % 10 == 0:
                            plt.tight_layout()
                            plt.draw()
                            plt.pause(0.01)

                        if step % 100 == 0:
                            print(f"[时间={current_time:.1f}s] 第{step}步: {vehicle_count}辆车，平均速度{avg_speed:.2f} m/s")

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

        plt.ioff()
        plt.show()

def visualize_vehicle_types(use_gui=True, step_length=0.1, max_steps=2000, auto_run=True, quit_on_end=True):
    """可视化不同类型车辆的分布"""
    sumo_config = "../phase4_advanced_simulation/complex.sumocfg"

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
    print(f"\n运行复杂网络仿真... (步长={step_length}s)")
    print(f"预计仿真时间: {expected_end_time}s (共{max_steps}步)")

    max_data_points = 100
    step_deque = deque(maxlen=max_data_points)
    car_deque = deque(maxlen=max_data_points)
    bus_deque = deque(maxlen=max_data_points)
    truck_deque = deque(maxlen=max_data_points)

    plt.ion()
    fig, ax = plt.subplots(figsize=(10, 6))
    line_car, = ax.plot([], [], 'r-', label='Car')
    line_bus, = ax.plot([], [], 'b-', label='Bus')
    line_truck, = ax.plot([], [], 'g-', label='Truck')

    ax.set_title('Vehicle Type Distribution')
    ax.set_xlabel('Simulation Step')
    ax.set_ylabel('Count')
    ax.legend()
    ax.grid(True)

    if auto_run:
        for step in range(max_steps):
            traci.simulationStep()
            current_time = traci.simulation.getTime()

            vehicles = traci.vehicle.getIDList()
            car_count = sum(1 for v in vehicles if traci.vehicle.getTypeID(v) == 'car')
            bus_count = sum(1 for v in vehicles if traci.vehicle.getTypeID(v) == 'bus')
            truck_count = sum(1 for v in vehicles if traci.vehicle.getTypeID(v) == 'truck')

            step_deque.append(step)
            car_deque.append(car_count)
            bus_deque.append(bus_count)
            truck_deque.append(truck_count)

            line_car.set_data(list(step_deque), list(car_deque))
            line_bus.set_data(list(step_deque), list(bus_deque))
            line_truck.set_data(list(step_deque), list(truck_deque))

            ax.relim()
            ax.autoscale_view()

            if step % 10 == 0:
                plt.tight_layout()
                plt.draw()
                plt.pause(0.01)

            if step % 100 == 0:
                print(f"[时间={current_time:.1f}s] 第{step}步: 小汽车{car_count}辆，公交车{bus_count}辆，卡车{truck_count}辆")

        current_time = traci.simulation.getTime()
        print(f"\n仿真结束 [时间={current_time:.1f}s] (共{max_steps}步)")

        traci.close()
        print("SUMO仿真已关闭")

        plt.ioff()
        plt.show()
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
                    car_count = sum(1 for v in vehicles if traci.vehicle.getTypeID(v) == 'car')
                    bus_count = sum(1 for v in vehicles if traci.vehicle.getTypeID(v) == 'bus')
                    truck_count = sum(1 for v in vehicles if traci.vehicle.getTypeID(v) == 'truck')

                    step_deque.append(current_step)
                    car_deque.append(car_count)
                    bus_deque.append(bus_count)
                    truck_deque.append(truck_count)

                    line_car.set_data(list(step_deque), list(car_deque))
                    line_bus.set_data(list(step_deque), list(bus_deque))
                    line_truck.set_data(list(step_deque), list(truck_deque))

                    ax.relim()
                    ax.autoscale_view()

                    plt.tight_layout()
                    plt.draw()
                    plt.pause(0.01)

                    print(f"[时间={current_time:.1f}s] 第{current_step}步: 小汽车{car_count}辆，公交车{bus_count}辆，卡车{truck_count}辆")
                elif cmd.isdigit():
                    steps = int(cmd)
                    for i in range(steps):
                        traci.simulationStep()
                        current_step += 1
                        current_time = traci.simulation.getTime()

                        vehicles = traci.vehicle.getIDList()
                        car_count = sum(1 for v in vehicles if traci.vehicle.getTypeID(v) == 'car')
                        bus_count = sum(1 for v in vehicles if traci.vehicle.getTypeID(v) == 'bus')
                        truck_count = sum(1 for v in vehicles if traci.vehicle.getTypeID(v) == 'truck')

                        step_deque.append(current_step)
                        car_deque.append(car_count)
                        bus_deque.append(bus_count)
                        truck_deque.append(truck_count)

                        line_car.set_data(list(step_deque), list(car_deque))
                        line_bus.set_data(list(step_deque), list(bus_deque))
                        line_truck.set_data(list(step_deque), list(truck_deque))

                        ax.relim()
                        ax.autoscale_view()

                        if current_step % 10 == 0:
                            plt.tight_layout()
                            plt.draw()
                            plt.pause(0.01)

                    print(f"[时间={current_time:.1f}s] 已运行{steps}步，当前{current_step}步")
                elif cmd == 'a':
                    print("切换到自动运行模式...")
                    for step in range(current_step, max_steps):
                        traci.simulationStep()
                        current_time = traci.simulation.getTime()

                        vehicles = traci.vehicle.getIDList()
                        car_count = sum(1 for v in vehicles if traci.vehicle.getTypeID(v) == 'car')
                        bus_count = sum(1 for v in vehicles if traci.vehicle.getTypeID(v) == 'bus')
                        truck_count = sum(1 for v in vehicles if traci.vehicle.getTypeID(v) == 'truck')

                        step_deque.append(step)
                        car_deque.append(car_count)
                        bus_deque.append(bus_count)
                        truck_deque.append(truck_count)

                        line_car.set_data(list(step_deque), list(car_deque))
                        line_bus.set_data(list(step_deque), list(bus_deque))
                        line_truck.set_data(list(step_deque), list(truck_deque))

                        ax.relim()
                        ax.autoscale_view()

                        if step % 10 == 0:
                            plt.tight_layout()
                            plt.draw()
                            plt.pause(0.01)

                        if step % 100 == 0:
                            print(f"[时间={current_time:.1f}s] 第{step}步: 小汽车{car_count}辆，公交车{bus_count}辆，卡车{truck_count}辆")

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

        plt.ioff()
        plt.show()

if __name__ == "__main__":
    # 示例1：手动控制模式
    run_simulation(use_gui=True, step_length=0.1, max_steps=2000, auto_run=False, quit_on_end=False)

    # 示例2：自动运行
    # run_simulation(use_gui=True, step_length=0.1, max_steps=2000, auto_run=True, quit_on_end=True)

    # 示例3：车辆类型可视化
    # visualize_vehicle_types(use_gui=True, step_length=0.1, max_steps=2000, auto_run=True, quit_on_end=True)

    # 示例4：无GUI快速运行
    # run_simulation(use_gui=False, step_length=0.1, max_steps=1000, auto_run=True, quit_on_end=True)