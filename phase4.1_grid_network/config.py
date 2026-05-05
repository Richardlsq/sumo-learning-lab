#!/usr/bin/env python3
"""Phase 4.1 - 网格路网与信号控制配置

道路等级体系:
  arterial  (主干道): 5-6车道 + 非机动车道, 60km/h, 高通行优先级
  collector (次干道): 3-4车道 + 非机动车道, 40km/h, 中等通行优先级
  local     (支路):   2-3车道, 30km/h, 低通行优先级

车道布局(SUMO lane索引):
  lane0=人行道, lane1=非机动车道, lane2=右转专用, lane3-N=直行, laneN=左转
  支路无独立右转/左转专用道, 车道共享使用
"""

import json
import os

# ============================================================
# 道路等级定义
# ============================================================

ROAD_HIERARCHY = {
    "arterial": {
        "motor_lanes": 4,
        "bike_lanes": 1,
        "sidewalk": 2.5,
        "speed": 60.0,
        "priority": 3,
        "color": "0.8,0.2,0.2",
        "has_dedicated_turns": True,
        "approach_motor_lanes": 2,
        "approach_length": 100.0,
    },
    "collector": {
        "motor_lanes": 3,
        "bike_lanes": 1,
        "sidewalk": 2.0,
        "speed": 40.0,
        "priority": 2,
        "color": "0.8,0.6,0.2",
        "has_dedicated_turns": False,
        "approach_motor_lanes": 1,
        "approach_length": 80.0,
    },
    "local": {
        "motor_lanes": 2,
        "bike_lanes": 0,
        "sidewalk": 1.5,
        "speed": 30.0,
        "priority": 1,
        "color": "0.5,0.5,0.5",
        "has_dedicated_turns": False,
        "approach_motor_lanes": 1,
        "approach_length": 60.0,
    },
}


def total_lanes(level):
    """返回指定等级道路的总车道数(不含人行道)"""
    h = ROAD_HIERARCHY[level]
    return h["motor_lanes"] + h["bike_lanes"]


def bike_lane_index(level):
    """返回非机动车道的 lane index"""
    h = ROAD_HIERARCHY[level]
    if h["bike_lanes"] > 0:
        return 1
    return None


def motor_lane_range(level):
    """返回机动车道的 lane index 范围 [start, end]"""
    h = ROAD_HIERARCHY[level]
    start = 1 + h["bike_lanes"]
    end = start + h["motor_lanes"] - 1
    return start, end


def right_turn_lane(level):
    """返回右转专用道 lane index，无则返回None"""
    h = ROAD_HIERARCHY[level]
    if h["has_dedicated_turns"]:
        start, _ = motor_lane_range(level)
        return start
    return None


def left_turn_lane(level):
    """返回左转专用道 lane index，无则返回None"""
    h = ROAD_HIERARCHY[level]
    if h["has_dedicated_turns"]:
        _, end = motor_lane_range(level)
        return end
    return None


def straight_lanes(level):
    """返回直行车道 lane index 列表"""
    h = ROAD_HIERARCHY[level]
    start, end = motor_lane_range(level)
    if h["has_dedicated_turns"]:
        if end - start >= 2:
            return list(range(start + 1, end))
        return [start, end]
    return list(range(start, end + 1))


def approach_motor_lanes(level):
    """返回进口段机动车道数(local用mid值, collector/arterial用mid+approach)"""
    h = ROAD_HIERARCHY[level]
    if h["has_dedicated_turns"]:
        return h["motor_lanes"] + h.get("approach_motor_lanes", 0)
    return h["motor_lanes"] + h.get("approach_motor_lanes", 0)


def approach_total_lanes(level):
    """返回进口段总车道数(含非机动车道)"""
    h = ROAD_HIERARCHY[level]
    return approach_motor_lanes(level) + h["bike_lanes"]


def approach_motor_range(level):
    """返回进口段机动车道 lane index 范围"""
    h = ROAD_HIERARCHY[level]
    start = 1 + h["bike_lanes"]
    end = start + approach_motor_lanes(level) - 1
    return start, end


def approach_has_dedicated_turns(level):
    """进口段是否有独立转弯专用道(比mid段多2条以上机动车道时自动启用)"""
    return approach_motor_lanes(level) - ROAD_HIERARCHY[level]["motor_lanes"] >= 2


def approach_straight_lanes(level):
    """返回进口段直行车道列表"""
    h = ROAD_HIERARCHY[level]
    start, end = approach_motor_range(level)
    if approach_has_dedicated_turns(level):
        if end - start >= 2:
            return list(range(start + 1, end))
    return list(range(start, end + 1))


def approach_right_turn_lane(level):
    """返回进口段右转专用道"""
    if approach_has_dedicated_turns(level):
        start, _ = approach_motor_range(level)
        return start
    return None


def approach_left_turn_lane(level):
    """返回进口段左转专用道"""
    if approach_has_dedicated_turns(level):
        _, end = approach_motor_range(level)
        return end
    return None


def approach_length(level):
    """返回进口段/渐变段长度(m)"""
    return ROAD_HIERARCHY[level].get("approach_length", 80.0)


def min_segment_for_split(config):
    """路段长度低于此值不拆分进口段"""
    return config.get("approach", {}).get("min_segment_for_split", 200)


def normalize_hierarchy(config, R, C):
    """根据网格尺寸自动补全 row_types / col_types 列表"""
    rh = config["road_hierarchy"]
    for key, count, name in [("row_types", R, "row"), ("col_types", C, "col")]:
        types = rh[key]
        if len(types) < count:
            need = count - len(types)
            extra = []
            for i in range(need):
                if len(types) >= 2:
                    extra.append(types[1])
                else:
                    extra.append("collector")
            types.extend(extra)
            rh[key] = types


# ============================================================
# 默认网格配置
# ============================================================

DEFAULT_GRID_CONFIG = {
    "grid": {
        "rows": 3,
        "cols": 3,
        "cell_width": 400,
        "cell_height": 400,
    },
    "road_hierarchy": {
        "row_types": ["arterial", "collector", "arterial"],
        "col_types": ["arterial", "collector", "arterial"],
    },
    "simulation": {
        "duration": 3600,
        "step_length": 1.0,
        "vph": 600,
        "ped_vph": 200,
    },
    "signal": {
        "green_time": 30,
        "yellow_time": 3,
        "left_green_time": 10,
        "offset_fraction": 0.0,
    },
    "approach": {
        "enabled": True,
        "min_segment_for_split": 200,
    },
    "vehicle_ratios": {
        "car": 0.45,
        "truck_small": 0.15,
        "truck_medium": 0.08,
        "bus": 0.07,
        "bicycle": 0.12,
        "ebike": 0.13,
    },
}


def load_config(config_path):
    """加载JSON配置文件，与默认配置合并"""
    config = DEFAULT_GRID_CONFIG.copy()
    if config_path and os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            user_config = json.load(f)
        _deep_merge(config, user_config)
    return config


def _deep_merge(base, override):
    for key, value in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value


def get_road_level(config, row, col, direction):
    """获取指定位置道路的等级

    direction: 'N', 'S', 'E', 'W' (哪一侧来向)
    """
    rh = config["road_hierarchy"]
    if direction in ("N", "S"):
        return rh["col_types"][col]
    return rh["row_types"][row]


def save_config(config, path):
    """保存配置为JSON文件"""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
