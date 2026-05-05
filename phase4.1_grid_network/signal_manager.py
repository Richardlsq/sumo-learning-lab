#!/usr/bin/env python3
"""Phase 4.1 - 信号灯管理引擎

从 net.xml 加载 netconvert 生成的信号灯程序（避免启发式 linkIndex 猜测），
提供配时修改、绿波偏移、相位一致性校验和冲突检测。
"""

import os
import sys
from xml.etree import ElementTree as ET
from dataclasses import dataclass, field
from typing import List, Optional, Dict


@dataclass
class PhaseSpec:
    state_str: str
    duration: int
    min_dur: int = 1
    max_dur: int = 999999
    type: str = "unknown"
    start_step: int = 0


@dataclass
class TlProgram:
    tl_id: str
    n_links: int
    phases: List[PhaseSpec] = field(default_factory=list)
    phase_types: List[str] = field(default_factory=list)
    cycle_steps: int = 0


class SignalManager:
    def __init__(self, config: dict):
        sig = config["signal"]
        self.green_time = sig["green_time"]
        self.yellow_time = sig["yellow_time"]
        self.left_green_time = sig["left_green_time"]
        self.offset_fraction = sig.get("offset_fraction", 0.0)
        self.use_protected_left = sig.get("use_protected_left", False)
        self.step_length = config["simulation"].get("step_length", 1.0)

        self.cycle_time = (self.green_time + self.yellow_time) * 2
        if self.use_protected_left:
            self.cycle_time += self.left_green_time * 2

        self._tl_ids: List[str] = []
        self._programs: Dict[str, TlProgram] = {}
        self._offsets: Dict[str, int] = {}

    # ================================================================
    # 加载
    # ================================================================

    def load_from_net(self, net_file: str, config: dict):
        tree = ET.parse(net_file)
        root = tree.getroot()

        for tl_elem in root.findall("tlLogic"):
            tl_id = tl_elem.get("id", "")
            if not tl_id:
                continue
            self._tl_ids.append(tl_id)

            phases_raw = []
            for ph in tl_elem.findall("phase"):
                dur = int(ph.get("duration", "30"))
                st = ph.get("state", "")
                phases_raw.append(PhaseSpec(state_str=st, duration=dur, min_dur=1, max_dur=999999))

            n_links = len(phases_raw[0].state_str) if phases_raw else 0
            types = self._classify_phases([p.state_str for p in phases_raw], n_links)

            for p, t in zip(phases_raw, types):
                p.type = t

            prog = TlProgram(tl_id=tl_id, n_links=n_links, phases=phases_raw, phase_types=types)
            self._programs[tl_id] = prog

        self.set_user_timing()
        self.compute_green_wave_offsets(config)

    # ================================================================
    # 相位分类（分析 state_str 中 G/g/y/r 分布）
    # ================================================================

    def _classify_phases(self, state_strs: List[str], n_links: int) -> List[str]:
        types = []
        for st in state_strs:
            types.append(self._classify_single(st, n_links))
        return types

    def _classify_single(self, st: str, n_links: int) -> str:
        if not st:
            return "unknown"

        q = max(n_links // 4, 1)
        g_count = st.count("G") + st.count("g")
        y_count = st.count("y") + st.count("Y")
        r_count = st.count("r") + st.count("R")

        if g_count == 0 and y_count == 0:
            return "all_red"

        y_ratio = y_count / max(len(st), 1)
        if y_ratio > 0.2:
            return "yellow"

        n_green_ns = sum(1 for i in range(q) if i < len(st) and st[i] in "Gg")
        n_green_ew = sum(1 for i in range(q, 2 * q) if i < len(st) and st[i] in "Gg")

        if n_green_ns > q / 2 and n_green_ew > q / 2:
            return "ns_green"
        elif n_green_ns <= q / 2 and n_green_ew > q / 2:
            return "ew_green"

        ns_total = sum(1 for i in range(2 * q) if i < len(st) and st[i] in "Gg")
        ew_total = sum(1 for i in range(2 * q, 4 * q) if i < len(st) and st[i] in "Gg")

        if ns_total > ew_total * 2:
            if g_count < n_links / 3:
                return "ns_left"
            return "ns_green"
        elif ew_total > ns_total * 2:
            if g_count < n_links / 3:
                return "ew_left"
            return "ew_green"

        ns_g = sum(1 for c in st[:2 * q] if c in "Gg")
        ew_g = sum(1 for c in st[2 * q:4 * q] if c in "Gg")
        if ns_g >= ew_g:
            return "ns_green"
        return "ew_green"

    # ================================================================
    # 配时修改
    # ================================================================

    def set_user_timing(self):
        gs = max(1, int(self.green_time / self.step_length))
        ys = max(1, int(self.yellow_time / self.step_length))
        ls = max(1, int(self.left_green_time / self.step_length))

        for prog in self._programs.values():
            for ph in prog.phases:
                tp = ph.type
                if tp in ("ns_green", "ew_green"):
                    ph.duration = gs
                elif tp in ("ns_left", "ew_left"):
                    ph.duration = ls
                elif tp == "yellow":
                    ph.duration = ys

            total = sum(p.duration for p in prog.phases)
            prog.cycle_steps = max(total, 1)

    # ================================================================
    # 绿波偏移
    # ================================================================

    def compute_green_wave_offsets(self, config: dict):
        if self.offset_fraction <= 0:
            self._offsets = {tl_id: 0 for tl_id in self._tl_ids}
            return

        for tl_id in self._tl_ids:
            if not tl_id.startswith("J_"):
                self._offsets[tl_id] = 0
                continue
            parts = tl_id.split("_")
            r, c = int(parts[1]), int(parts[2])
            dist = r + c
            prog = self._programs.get(tl_id)
            cycle_steps = prog.cycle_steps if prog else 66
            offset_steps = int(dist * self.offset_fraction * cycle_steps) % max(cycle_steps, 1)
            self._offsets[tl_id] = offset_steps

    # ================================================================
    # step → phase 转换
    # ================================================================

    def _step_to_phase(self, step: int, prog: TlProgram) -> int:
        cs = max(prog.cycle_steps, 1)
        pos = step % cs
        accumulated = 0
        for idx, ph in enumerate(prog.phases):
            accumulated += ph.duration
            if pos < accumulated:
                return idx
        return len(prog.phases) - 1

    # ================================================================
    # 验证引擎
    # ================================================================

    def run_full_check(self) -> dict:
        result = {
            "phase_consistency": self.check_phase_consistency(),
            "green_wave": self.check_green_wave_coherence(),
            "conflicts": {},
            "warnings": [],
            "errors": [],
        }

        for tl_id in self._tl_ids:
            result["conflicts"][tl_id] = self.check_conflict_streams(tl_id)

        all_issues = result["phase_consistency"] + result["green_wave"]
        for c in result["conflicts"].values():
            all_issues.extend(c)

        for iss in all_issues:
            if iss.startswith("ERROR"):
                result["errors"].append(iss)
            else:
                result["warnings"].append(iss)

        result["passed"] = len(result["errors"]) == 0
        return result

    def check_phase_consistency(self) -> List[str]:
        issues = []
        type_counts = {}

        for tl_id in self._tl_ids:
            prog = self._programs.get(tl_id)
            if not prog:
                continue

            pts = prog.phase_types
            type_counts[tl_id] = len(pts)

            has_ns = any("ns_" in t for t in pts)
            has_ew = any("ew_" in t for t in pts)
            has_yellow = any(t == "yellow" for t in pts)

            if not has_ns:
                issues.append(f"WARN {tl_id}: no NS phase detected")
            if not has_ew:
                issues.append(f"WARN {tl_id}: no EW phase detected")
            if not has_yellow:
                issues.append(f"WARN {tl_id}: no yellow clearance phase")

            for idx, ph in enumerate(prog.phases):
                if ph.state_str and ph.state_str == "r" * len(ph.state_str):
                    if ph.duration > 5:
                        issues.append(f"WARN {tl_id}: phase {idx} is all-red with duration {ph.duration}s")

        if len(set(type_counts.values())) > 1:
            issues.append("INFO phase count varies across intersections (expected for mixed road levels)")

        return issues

    def check_conflict_streams(self, tl_id: str) -> List[str]:
        issues = []
        prog = self._programs.get(tl_id)
        if not prog or prog.n_links <= 0:
            return issues

        n = prog.n_links
        for idx, ph in enumerate(prog.phases):
            st = ph.state_str
            if len(st) < n:
                continue

            if "ns_left" in ph.type or "ew_left" in ph.type:
                for i in range(n):
                    if st[i] in "Gg":
                        for j in range(i + 1, n):
                            if st[j] in "Gg":
                                if (i < n // 3 and j >= 2 * n // 3) or (i >= 2 * n // 3 and j < n // 3):
                                    issues.append(
                                        f"WARN {tl_id}: phase {idx} '{ph.type}' has conflicting green links {i} and {j}")

        return issues

    def check_green_wave_coherence(self) -> List[str]:
        issues = []
        if self.offset_fraction <= 0:
            return issues

        for tl_id in self._tl_ids:
            off = self._offsets.get(tl_id, 0)
            prog = self._programs.get(tl_id)
            if not prog:
                continue
            if off >= max(prog.cycle_steps, 1):
                issues.append(f"ERROR {tl_id}: offset {off} >= cycle {prog.cycle_steps}")

        return issues

    def print_check_report(self):
        report = self.run_full_check()
        if report["warnings"]:
            print(f"  Signal check: {len(report['warnings'])} warning(s), {len(report['errors'])} error(s)")
            for w in report["warnings"][:3]:
                print(f"    {w}")
            for e in report["errors"][:3]:
                print(f"    {e}")
        else:
            print(f"  Signal check: OK (all {len(self._tl_ids)} intersections passed)")
