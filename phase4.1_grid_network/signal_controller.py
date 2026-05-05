#!/usr/bin/env python3
"""Phase 4.1 - 交通信号控制系统 (SignalManager 外观层)

基于 signal_manager.SignalManager 提供：
  - 从 net.xml 加载 netconvert 生成的正确定时程序
  - 用户可配 green_time / yellow_time / left_green_time
  - 绿波偏移控制
  - 启动时自动运行相位一致性检查
"""

import traci
from signal_manager import SignalManager


class SignalController:
    def __init__(self, config):
        self._mgr = SignalManager(config)
        self._tl_ids = None
        self.cycle_time = self._mgr.cycle_time
        self.green_time = self._mgr.green_time
        self.yellow_time = self._mgr.yellow_time
        self.left_green_time = self._mgr.left_green_time
        self.use_protected_left = self._mgr.use_protected_left
        self.offset_fraction = self._mgr.offset_fraction

    def initialize(self, config, net_file):
        self._mgr.load_from_net(net_file, config)
        self._tl_ids = self._mgr._tl_ids
        self._mgr.print_check_report()

    def apply(self, step, config):
        for tl_id in self._tl_ids:
            prog = self._mgr._programs.get(tl_id)
            if not prog:
                continue
            offset = self._mgr._offsets.get(tl_id, 0)
            effective_step = step + offset
            phase_idx = self._mgr._step_to_phase(effective_step, prog)

            current_phase = traci.trafficlight.getPhase(tl_id)
            if current_phase != phase_idx:
                try:
                    traci.trafficlight.setPhase(tl_id, phase_idx)
                except Exception:
                    pass

    def get_signal_info(self, tl_id, step, config):
        prog = self._mgr._programs.get(tl_id)
        if not prog:
            return {}

        offset = self._mgr._offsets.get(tl_id, 0)
        effective_step = step + offset
        cs = max(prog.cycle_steps, 1)
        pos = effective_step % cs

        phase_idx = self._mgr._step_to_phase(effective_step, prog)
        ph = prog.phases[phase_idx] if phase_idx < len(prog.phases) else prog.phases[-1]

        accumulated = 0
        for p in prog.phases:
            if accumulated + p.duration > pos:
                break
            accumulated += p.duration
        time_in_phase = pos - accumulated
        next_change = ph.duration - time_in_phase

        return {
            "state": ph.type,
            "phase_index": phase_idx,
            "time_in_phase": time_in_phase,
            "next_change": next_change,
            "cycle_total": cs,
        }

    def get_current_phase_name(self, tl_id, step):
        info = self.get_signal_info(tl_id, step, {})
        return info.get("state", "?")

    def print_all_states(self, step, config):
        if not self._tl_ids:
            return
        states = []
        for tl_id in sorted(self._tl_ids):
            info = self.get_signal_info(tl_id, step, config)
            if info:
                states.append(f"{tl_id}:{info['state']}({info['next_change']})")
        print(f"  [{step}] {' | '.join(states[:6])}{'...' if len(states) > 6 else ''}")
