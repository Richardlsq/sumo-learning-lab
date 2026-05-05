#!/usr/bin/env python3
"""Phase 4.1 - 网格路网生成器 (支持进口道展宽)

生成 R 行 x C 列 的网格路网:
  - 交叉口节点 (traffic_light) + 边界节点 (priority) + 进口渐变节点
  - 进口道展宽: 路段接近路口 80-100m 车道增加(直右专用+左转专用)
  - 路段中段保持窄车道, 节省道路用地
"""

import os
import sys
import subprocess
from config import (
    ROAD_HIERARCHY, total_lanes,
    approach_total_lanes, approach_length, min_segment_for_split,
    normalize_hierarchy,
)


def generate_network(config, output_dir):
    """生成完整的网格路网（每次强制重新生成）"""
    g = config["grid"]
    R, C = g["rows"], g["cols"]
    CW, CH = g["cell_width"], g["cell_height"]

    net_file = os.path.join(output_dir, "grid.net.xml")
    rou_file = os.path.join(output_dir, "grid.rou.xml")
    cfg_file = os.path.join(output_dir, "grid.sumocfg")

    os.makedirs(output_dir, exist_ok=True)

    normalize_hierarchy(config, R, C)

    nodes_path = os.path.join(output_dir, "grid.nodes.xml")
    edges_path = os.path.join(output_dir, "grid.edges.xml")

    _write_nodes(R, C, CW, CH, config, nodes_path)
    _write_edges(R, C, CW, CH, config, edges_path)

    _run_netconvert(nodes_path, edges_path, net_file, config)

    _write_routes(rou_file)
    _write_sumocfg(net_file, rou_file, cfg_file, config)

    return net_file, rou_file, cfg_file


def _use_approach(config, segment_len):
    """判断是否启用进口道展宽"""
    ap = config.get("approach", {})
    if not ap.get("enabled", True):
        return False
    return segment_len >= min_segment_for_split(config)


def _write_nodes(R, C, CW, CH, config, path):
    """写入节点XML, 包含交叉口、边界节点和进口段辅助节点"""
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<nodes>']
    h_use = _use_approach(config, CW)
    v_use = _use_approach(config, CH)

    for r in range(R):
        for c in range(C):
            x = c * CW
            y = -r * CH
            lines.append(f'  <node id="J_{r}_{c}" x="{x}" y="{y}" type="traffic_light"/>')

    for c in range(C):
        x = c * CW
        al = approach_length(config["road_hierarchy"]["col_types"][c]) if v_use else 50
        lines.append(f'  <node id="N_{c}" x="{x}" y="{CH + al}" type="priority"/>')
        lines.append(f'  <node id="N_{c}_src" x="{x}" y="{CH + al + 200}" type="priority"/>')
        if v_use:
            lines.append(f'  <node id="NA_{c}" x="{x}" y="{CH}" type="priority"/>')
    for c in range(C):
        x = c * CW
        al = approach_length(config["road_hierarchy"]["col_types"][c]) if v_use else 50
        y_base = -R * CH
        lines.append(f'  <node id="S_{c}" x="{x}" y="{y_base - al}" type="priority"/>')
        lines.append(f'  <node id="S_{c}_src" x="{x}" y="{y_base - al - 200}" type="priority"/>')
        if v_use:
            lines.append(f'  <node id="SA_{c}" x="{x}" y="{y_base}" type="priority"/>')
    for r in range(R):
        al = approach_length(config["road_hierarchy"]["row_types"][r]) if h_use else 50
        y = -r * CH
        lines.append(f'  <node id="E_{r}" x="{C * CW + al}" y="{y}" type="priority"/>')
        lines.append(f'  <node id="E_{r}_src" x="{C * CW + al + 200}" y="{y}" type="priority"/>')
        if h_use:
            lines.append(f'  <node id="EA_{r}" x="{C * CW}" y="{y}" type="priority"/>')
    for r in range(R):
        al = approach_length(config["road_hierarchy"]["row_types"][r]) if h_use else 50
        y = -r * CH
        lines.append(f'  <node id="W_{r}" x="{-CW - al}" y="{y}" type="priority"/>')
        lines.append(f'  <node id="W_{r}_src" x="{-CW - al - 200}" y="{y}" type="priority"/>')
        if h_use:
            lines.append(f'  <node id="WA_{r}" x="{-CW}" y="{y}" type="priority"/>')

    if h_use:
        for r in range(R):
            for c in range(C - 1):
                y = -r * CH
                al = approach_length(config["road_hierarchy"]["row_types"][r])
                lines.append(f'  <node id="HA_{r}_{c}_E" x="{c * CW + al}" y="{y}" type="priority"/>')
                lines.append(f'  <node id="HA_{r}_{c}_W" x="{(c + 1) * CW - al}" y="{y}" type="priority"/>')

    if v_use:
        for r in range(R - 1):
            for c in range(C):
                x = c * CW
                al = approach_length(config["road_hierarchy"]["col_types"][c])
                lines.append(f'  <node id="VA_{r}_{c}_S" x="{x}" y="{-r * CH - al}" type="priority"/>')
                lines.append(f'  <node id="VA_{r}_{c}_N" x="{x}" y="{-(r + 1) * CH + al}" type="priority"/>')

    lines.append('</nodes>')
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def _write_edges(R, C, CW, CH, config, path):
    """写入边XML, 支持进口段(宽) + 中段(窄) 拆分"""
    rh = config["road_hierarchy"]
    h_use = _use_approach(config, CW)
    v_use = _use_approach(config, CH)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<edges>']

    for r in range(R):
        for c in range(C):
            level_ns = rh["col_types"][c]
            level_ew = rh["row_types"][r]
            sw = ROAD_HIERARCHY[level_ns]["sidewalk"]
            sp = ROAD_HIERARCHY[level_ns]["speed"]
            sw_ew = ROAD_HIERARCHY[level_ew]["sidewalk"]
            sp_ew = ROAD_HIERARCHY[level_ew]["speed"]

            if r == 0:
                ns_nl = approach_total_lanes(level_ns) if v_use else total_lanes(level_ns)
                al = approach_length(level_ns) if v_use else 50
                _edge(lines, f"N_{c}_in", f"N_{c}", f"J_0_{c}", ns_nl, sp)
                _edge(lines, f"N_{c}_out", f"J_0_{c}", f"N_{c}", ns_nl, sp)
                _edge(lines, f"N_{c}_ext", f"N_{c}_src", f"N_{c}", ns_nl, sp)

            if r == R - 1:
                last_r = R - 1
                ns_nl = approach_total_lanes(level_ns) if v_use else total_lanes(level_ns)
                _edge(lines, f"S_{c}_in", f"S_{c}", f"J_{last_r}_{c}", ns_nl, sp)
                _edge(lines, f"S_{c}_out", f"J_{last_r}_{c}", f"S_{c}", ns_nl, sp)
                _edge(lines, f"S_{c}_ext", f"S_{c}_src", f"S_{c}", ns_nl, sp)

            if c == 0:
                ew_nl = approach_total_lanes(level_ew) if h_use else total_lanes(level_ew)
                _edge(lines, f"W_{r}_in", f"W_{r}", f"J_{r}_0", ew_nl, sp_ew)
                _edge(lines, f"W_{r}_out", f"J_{r}_0", f"W_{r}", ew_nl, sp_ew)
                _edge(lines, f"W_{r}_ext", f"W_{r}_src", f"W_{r}", ew_nl, sp_ew)

            if c == C - 1:
                last_c = C - 1
                ew_nl = approach_total_lanes(level_ew) if h_use else total_lanes(level_ew)
                _edge(lines, f"E_{r}_in", f"E_{r}", f"J_{r}_{last_c}", ew_nl, sp_ew)
                _edge(lines, f"E_{r}_out", f"J_{r}_{last_c}", f"E_{r}", ew_nl, sp_ew)
                _edge(lines, f"E_{r}_ext", f"E_{r}_src", f"E_{r}", ew_nl, sp_ew)

            if c < C - 1:
                nl = total_lanes(level_ew)
                al = approach_length(level_ew)
                nl_ap = approach_total_lanes(level_ew)
                nc = c + 1
                if h_use:
                    _edge(lines, f"H_{r}_{c}_A_E", f"J_{r}_{c}", f"HA_{r}_{c}_E", nl_ap, sp_ew)
                    _edge(lines, f"H_{r}_{c}_M_E", f"HA_{r}_{c}_E", f"HA_{r}_{c}_W", nl, sp_ew)
                    _edge(lines, f"H_{r}_{c}_A2_E", f"HA_{r}_{c}_W", f"J_{r}_{nc}", nl_ap, sp_ew)
                    _edge(lines, f"H_{r}_{c}_A_W", f"J_{r}_{nc}", f"HA_{r}_{c}_W", nl_ap, sp_ew)
                    _edge(lines, f"H_{r}_{c}_M_W", f"HA_{r}_{c}_W", f"HA_{r}_{c}_E", nl, sp_ew)
                    _edge(lines, f"H_{r}_{c}_A2_W", f"HA_{r}_{c}_E", f"J_{r}_{c}", nl_ap, sp_ew)
                else:
                    _edge(lines, f"H_{r}_{c}_E", f"J_{r}_{c}", f"J_{r}_{nc}", nl, sp_ew)
                    _edge(lines, f"H_{r}_{c}_W", f"J_{r}_{nc}", f"J_{r}_{c}", nl, sp_ew)

            if r < R - 1:
                nl = total_lanes(level_ns)
                al = approach_length(level_ns)
                nl_ap = approach_total_lanes(level_ns)
                nr = r + 1
                if v_use:
                    _edge(lines, f"V_{r}_{c}_A_S", f"J_{r}_{c}", f"VA_{r}_{c}_S", nl_ap, sp)
                    _edge(lines, f"V_{r}_{c}_M_S", f"VA_{r}_{c}_S", f"VA_{r}_{c}_N", nl, sp)
                    _edge(lines, f"V_{r}_{c}_A2_S", f"VA_{r}_{c}_N", f"J_{nr}_{c}", nl_ap, sp)
                    _edge(lines, f"V_{r}_{c}_A_N", f"J_{nr}_{c}", f"VA_{r}_{c}_N", nl_ap, sp)
                    _edge(lines, f"V_{r}_{c}_M_N", f"VA_{r}_{c}_N", f"VA_{r}_{c}_S", nl, sp)
                    _edge(lines, f"V_{r}_{c}_A2_N", f"VA_{r}_{c}_S", f"J_{r}_{c}", nl_ap, sp)
                else:
                    _edge(lines, f"V_{r}_{c}_S", f"J_{r}_{c}", f"J_{nr}_{c}", nl, sp)
                    _edge(lines, f"V_{r}_{c}_N", f"J_{nr}_{c}", f"J_{r}_{c}", nl, sp)

    lines.append('</edges>')
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def _edge(lines, eid, frm, to, num_lanes, speed, sw=2.0):
    lines.append(f'  <edge id="{eid}" from="{frm}" to="{to}" numLanes="{num_lanes}" '
                 f'speed="{speed}" spreadType="right" sidewalkWidth="{sw}"/>')


def _edge_in(r, c, dir_letter, R, C, config=None, CW=None, CH=None):
    """获取交叉口来向 edge ID (approach variant)"""
    h_use = _use_approach(config, CW) if config and CW else False
    v_use = _use_approach(config, CH) if config and CH else False

    if dir_letter == "N":
        return f"N_{c}_in" if r == 0 else f"V_{r-1}_{c}_A2_S" if v_use else f"V_{r-1}_{c}_S"
    if dir_letter == "S":
        return f"S_{c}_in" if r == R - 1 else f"V_{r}_{c}_A2_N" if v_use else f"V_{r}_{c}_N"
    if dir_letter == "E":
        return f"E_{r}_in" if c == C - 1 else f"H_{r}_{c}_A2_W" if h_use else f"H_{r}_{c}_W"
    if dir_letter == "W":
        return f"W_{r}_in" if c == 0 else f"H_{r}_{c-1}_A2_E" if h_use else f"H_{r}_{c-1}_E"


def _edge_out(r, c, dir_letter, R, C, config=None, CW=None, CH=None):
    """获取交叉口去向 edge ID (approach variant)"""
    h_use = _use_approach(config, CW) if config and CW else False
    v_use = _use_approach(config, CH) if config and CH else False

    if dir_letter == "N":
        return f"N_{c}_out" if r == 0 else f"V_{r-1}_{c}_A2_N" if v_use else f"V_{r-1}_{c}_N"
    if dir_letter == "S":
        return f"S_{c}_out" if r == R - 1 else f"V_{r}_{c}_A2_S" if v_use else f"V_{r}_{c}_S"
    if dir_letter == "E":
        return f"E_{r}_out" if c == C - 1 else f"H_{r}_{c}_A2_E" if h_use else f"H_{r}_{c}_E"
    if dir_letter == "W":
        return f"W_{r}_out" if c == 0 else f"H_{r}_{c-1}_A2_W" if h_use else f"H_{r}_{c-1}_W"


def _mid_edge_name(r, c, direction, horizontal, config=None, CW=None, CH=None):
    """获取路段中段 edge ID"""
    h_use = _use_approach(config, CW) if config and CW else False
    v_use = _use_approach(config, CH) if config and CH else False

    if horizontal:
        prefix = "H"
        suffix = direction
        if h_use:
            return f"{prefix}_{r}_{c}_M_{suffix}"
        return f"{prefix}_{r}_{c}_{suffix}"
    else:
        prefix = "V"
        suffix = direction
        if v_use:
            return f"{prefix}_{r}_{c}_M_{suffix}"
        return f"{prefix}_{r}_{c}_{suffix}"


def _seq_edges(r, c, direction, horizontal, config=None, CW=None, CH=None):
    """返回一个方向上的完整edge序列 [approach_from, mid, approach_to]"""
    h_use = _use_approach(config, CW) if config and CW else False
    v_use = _use_approach(config, CH) if config and CH else False
    use = h_use if horizontal else v_use

    if horizontal:
        prefix, suffix = "H", direction
    else:
        prefix, suffix = "V", direction

    if use:
        return [f"{prefix}_{r}_{c}_A_{suffix}",
                f"{prefix}_{r}_{c}_M_{suffix}",
                f"{prefix}_{r}_{c}_A2_{suffix}"]
    return [f"{prefix}_{r}_{c}_{suffix}"]


def _all_segment_edges(r, c, direction, horizontal, config=None, CW=None, CH=None):
    """返回某个方向的所有子段 edge 名称列表(用于路由展开)"""
    return _seq_edges(r, c, direction, horizontal, config, CW, CH)


def _run_netconvert(nodes_file, edges_file, net_file, config):
    """调用 netconvert (auto-generate connections)"""
    result = subprocess.run([
        "netconvert",
        "--node-files", nodes_file,
        "--edge-files", edges_file,
        "--output-file", net_file,
        "--tls.guess", "true",
        "--tls.green.time", str(config["signal"]["green_time"]),
        "--no-turnarounds", "true",
        "--sidewalks.guess", "true",
        "--crossings.guess", "true",
    ], capture_output=True, text=True)
    if result.returncode != 0:
        print(f"netconvert error:\n{result.stderr}")
        sys.exit(1)


def _write_routes(rou_file):
    with open(rou_file, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<routes>\n')
        f.write('</routes>\n')


def _write_sumocfg(net_file, rou_file, cfg_file, config):
    dur = config["simulation"]["duration"]
    with open(cfg_file, "w", encoding="utf-8") as f:
        f.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<configuration>\n'
                f'  <input><net-file value="grid.net.xml"/>'
                f'<route-files value="grid.rou.xml"/></input>\n'
                f'  <time><begin value="0"/><end value="{dur}"/></time>\n'
                f'</configuration>\n')
