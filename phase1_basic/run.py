#!/usr/bin/env python3
"""
阶段1：基础入门 - 简单的SUMO仿真和Python调用示例

本脚本演示如何通过Python启动SUMO仿真，运行一段时间后停止，并输出基本信息。
"""

import os
import sys
import traci

def run_simulation(use_gui=True, step_length=0.1, max_steps=500, auto_run=True, quit_on_end=True):
    """运行SUMO仿真

    Args:
        use_gui: 是否使用GUI模式
        step_length: 仿真步长（秒），默认0.1秒，即每步代表0.1秒仿真时间
        max_steps: 最大仿真步数，默认500步
        auto_run: 是否自动运行仿真，False则等待手动开始
        quit_on_end: 仿真结束后是否自动关闭GUI
    """
    # SUMO配置文件路径
    sumo_config = "simple.sumocfg"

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

    # 如果不想仿真结束后自动关闭，添加相应参数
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

    if auto_run:
        # 自动运行仿真
        for step in range(max_steps):
            traci.simulationStep()
            current_time = traci.simulation.getTime()

            # 每100步输出一次信息
            if step % 100 == 0:
                vehicles = traci.vehicle.getIDList()
                print(f"[时间={current_time:.1f}s] 第{step}步: 道路上有{len(vehicles)}辆车")

        # 输出最终统计信息
        vehicles = traci.vehicle.getIDList()
        current_time = traci.simulation.getTime()
        print(f"\n仿真结束 [时间={current_time:.1f}s] (共{max_steps}步): 道路上有{len(vehicles)}辆车")

        # 关闭仿真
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
                    # 运行一步
                    traci.simulationStep()
                    current_step += 1
                    current_time = traci.simulation.getTime()
                    vehicles = traci.vehicle.getIDList()
                    print(f"[时间={current_time:.1f}s] 第{current_step}步: {len(vehicles)}辆车")
                elif cmd.isdigit():
                    # 运行指定步数
                    steps = int(cmd)
                    for i in range(steps):
                        traci.simulationStep()
                        current_step += 1
                    current_time = traci.simulation.getTime()
                    vehicles = traci.vehicle.getIDList()
                    print(f"[时间={current_time:.1f}s] 已运行{steps}步，当前{current_step}步: {len(vehicles)}辆车")
                elif cmd == 'a':
                    print("切换到自动运行模式...")
                    # 自动运行剩余步数
                    for step in range(current_step, max_steps):
                        traci.simulationStep()
                        current_time = traci.simulation.getTime()
                        if step % 100 == 0:
                            vehicles = traci.vehicle.getIDList()
                            print(f"[时间={current_time:.1f}s] 第{step}步: {len(vehicles)}辆车")
                    vehicles = traci.vehicle.getIDList()
                    current_time = traci.simulation.getTime()
                    print(f"\n仿真结束 [时间={current_time:.1f}s] (共{max_steps}步): {len(vehicles)}辆车")
                    break
                else:
                    print("未知命令，有效命令: s/回车(单步), 数字(运行N步), a(自动), q(退出)")
            except EOFError:
                # Ctrl+D 或管道关闭
                print("\n输入结束，退出...")
                break
            except KeyboardInterrupt:
                print("\n中断退出...")
                break

        # 关闭仿真
        traci.close()
        print("SUMO仿真已关闭")

if __name__ == "__main__":
    # 示例1：正常运行1000步，手动控制模式
    run_simulation(use_gui=True, step_length=0.1, max_steps=1000, auto_run=False, quit_on_end=False)

    # 示例2：自动运行500步（默认）
    # run_simulation(use_gui=True, step_length=0.1, max_steps=500, auto_run=True, quit_on_end=True)

    # 示例3：更大步长，更少步数
    # run_simulation(use_gui=True, step_length=1.0, max_steps=100, auto_run=True, quit_on_end=True)

    # 示例4：无GUI快速运行
    # run_simulation(use_gui=False, step_length=0.1, max_steps=1000, auto_run=True, quit_on_end=True)