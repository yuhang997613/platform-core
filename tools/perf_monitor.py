#!/usr/bin/env python3

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
"""
WeaveSummer 性能监控与分析工具

功能:
  1. 实时性能计数器 (PMC)
  2. 热点分析 (指令/函数级)
  3. 内存访问模式分析
  4. 能耗分析
  5. 性能回归检测
  6. 火焰图数据生成
"""

import time
import math
from typing import Dict, List, Tuple, Optional, Any, Callable
from dataclasses import dataclass, field
from collections import defaultdict, deque
from contextlib import contextmanager


# ═══════════════════════════════════════════════════════════════
# 1. 性能计数器
# ═══════════════════════════════════════════════════════════════

@dataclass
class PerfCounter:
    name: str
    value: int = 0
    description: str = ""


class PerformanceMonitor:
    """
    硬件性能计数器模拟器:
    - 指令计数
    - 周期计数
    - 缓存命中/失效
    - 分支预测统计
    - 内存访问统计
    - 能耗统计
    """

    def __init__(self):
        self.counters: Dict[str, PerfCounter] = {
            'cycles': PerfCounter('cycles', 0, 'CPU cycles'),
            'instructions': PerfCounter('instructions', 0, 'Retired instructions'),
            'branch_predictions': PerfCounter('branch_predictions', 0, 'Branch predictions'),
            'branch_mispredicts': PerfCounter('branch_mispredicts', 0, 'Branch mispredictions'),
            'l1_hits': PerfCounter('l1_hits', 0, 'L1 cache hits'),
            'l1_misses': PerfCounter('l1_misses', 0, 'L1 cache misses'),
            'l2_hits': PerfCounter('l2_hits', 0, 'L2 cache hits'),
            'l2_misses': PerfCounter('l2_misses', 0, 'L2 cache misses'),
            'mem_reads': PerfCounter('mem_reads', 0, 'Memory reads'),
            'mem_writes': PerfCounter('mem_writes', 0, 'Memory writes'),
            'stalls': PerfCounter('stalls', 0, 'Pipeline stalls'),
            'forwards': PerfCounter('forwards', 0, 'Data forwards'),
            'energy_nj': PerfCounter('energy_nj', 0, 'Energy consumed (nJ)'),
        }
        self.timers: Dict[str, float] = {}
        self.hotspots: Dict[str, int] = defaultdict(int)
        self.call_stack: List[str] = []
        self.sample_interval = 1000
        self.samples: deque = deque(maxlen=10000)
        self._sample_counter = 0

    def inc(self, name: str, count: int = 1):
        """递增计数器"""
        if name in self.counters:
            self.counters[name].value += count

    def get(self, name: str) -> int:
        return self.counters[name].value if name in self.counters else 0

    @contextmanager
    def timer(self, name: str):
        """上下文管理器: 测量代码块时间"""
        start = time.perf_counter_ns()
        try:
            yield
        finally:
            elapsed = time.perf_counter_ns() - start
            self.timers[name] = self.timers.get(name, 0) + elapsed

    @contextmanager
    def track_function(self, name: str):
        """跟踪函数调用"""
        self.call_stack.append(name)
        start = time.perf_counter_ns()
        try:
            yield
        finally:
            elapsed = time.perf_counter_ns() - start
            self.hotspots[name] += elapsed
            self.call_stack.pop()

    def sample(self):
        """性能采样"""
        self._sample_counter += 1
        if self._sample_counter % self.sample_interval == 0:
            self.samples.append({
                'cycles': self.counters['cycles'].value,
                'instructions': self.counters['instructions'].value,
                'timestamp': time.perf_counter_ns(),
            })

    def generate_flamegraph_data(self) -> List[Dict]:
        """生成火焰图数据"""
        return [
            {'name': name, 'value': value / 1e6}  # ns → ms
            for name, value in sorted(self.hotspots.items(), key=lambda x: -x[1])
        ]

    def report(self) -> Dict:
        """生成性能报告"""
        c = self.counters
        total_cycles = c['cycles'].value
        total_inst = c['instructions'].value

        ipc = total_inst / max(1, total_cycles)
        cpi = total_cycles / max(1, total_inst)

        l1_total = c['l1_hits'].value + c['l1_misses'].value
        l1_miss_rate = c['l1_misses'].value / max(1, l1_total)

        l2_total = c['l2_hits'].value + c['l2_misses'].value
        l2_miss_rate = c['l2_misses'].value / max(1, l2_total)

        branch_total = c['branch_predictions'].value
        branch_misp_rate = c['branch_mispredicts'].value / max(1, branch_total)

        return {
            'summary': {
                'cycles': total_cycles,
                'instructions': total_inst,
                'IPC': round(ipc, 3),
                'CPI': round(cpi, 3),
            },
            'branch_prediction': {
                'total': branch_total,
                'mispredicts': c['branch_mispredicts'].value,
                'mispredict_rate': round(branch_misp_rate * 100, 2),
                'accuracy': round((1 - branch_misp_rate) * 100, 2),
            },
            'memory': {
                'l1': {
                    'hits': c['l1_hits'].value,
                    'misses': c['l1_misses'].value,
                    'miss_rate': round(l1_miss_rate * 100, 2),
                },
                'l2': {
                    'hits': c['l2_hits'].value,
                    'misses': c['l2_misses'].value,
                    'miss_rate': round(l2_miss_rate * 100, 2),
                },
                'reads': c['mem_reads'].value,
                'writes': c['mem_writes'].value,
            },
            'pipeline': {
                'stalls': c['stalls'].value,
                'forwards': c['forwards'].value,
                'stall_rate': round(c['stalls'].value / max(1, total_inst) * 100, 2),
            },
            'energy': {
                'total_nj': c['energy_nj'].value,
                'energy_per_inst_nj': round(c['energy_nj'].value / max(1, total_inst), 3),
            },
            'timers': {k: v / 1e6 for k, v in self.timers.items()},  # ns → ms
        }


# ═══════════════════════════════════════════════════════════════
# 2. 热点分析器
# ═══════════════════════════════════════════════════════════════

class HotspotAnalyzer:
    """
    热点分析:
    - 函数级耗时分析
    - 指令级热点
    - 内存访问热点
    - 调用图分析
    """

    def __init__(self):
        self.function_times: Dict[str, float] = defaultdict(float)
        self.function_calls: Dict[str, int] = defaultdict(int)
        self.instruction_heat: Dict[str, int] = defaultdict(int)
        self.memory_heat: Dict[int, int] = defaultdict(int)
        self.call_graph: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))

    def record_function(self, name: str, duration_ns: float, caller: str = ""):
        self.function_times[name] += duration_ns
        self.function_calls[name] += 1
        if caller:
            self.call_graph[caller][name] += 1

    def record_instruction(self, opcode: str):
        self.instruction_heat[opcode] += 1

    def record_memory_access(self, addr: int):
        page = addr >> 12  # 页级粒度
        self.memory_heat[page] += 1

    def top_functions(self, n: int = 10) -> List[Dict]:
        total = sum(self.function_times.values())
        sorted_funcs = sorted(self.function_times.items(), key=lambda x: -x[1])[:n]
        return [
            {
                'name': name,
                'time_ms': time_ns / 1e6,
                'pct': round(time_ns / max(1, total) * 100, 1),
                'calls': self.function_calls[name],
                'avg_ns': round(time_ns / max(1, self.function_calls[name]), 0),
            }
            for name, time_ns in sorted_funcs
        ]

    def hot_instructions(self, n: int = 10) -> List[Dict]:
        total = sum(self.instruction_heat.values())
        sorted_ops = sorted(self.instruction_heat.items(), key=lambda x: -x[1])[:n]
        return [
            {'opcode': op, 'count': count, 'pct': round(count / max(1, total) * 100, 1)}
            for op, count in sorted_ops
        ]

    def hot_pages(self, n: int = 10) -> List[Dict]:
        total = sum(self.memory_heat.values())
        sorted_pages = sorted(self.memory_heat.items(), key=lambda x: -x[1])[:n]
        return [
            {'page': f"0x{page << 12:08x}", 'accesses': count, 'pct': round(count / max(1, total) * 100, 1)}
            for page, count in sorted_pages
        ]

    def report(self) -> Dict:
        return {
            'top_functions': self.top_functions(),
            'hot_instructions': self.hot_instructions(),
            'hot_pages': self.hot_pages(),
            'total_functions': len(self.function_times),
            'total_unique_instructions': len(self.instruction_heat),
            'total_unique_pages': len(self.memory_heat),
        }


# ═══════════════════════════════════════════════════════════════
# 3. 性能回归检测
# ═══════════════════════════════════════════════════════════════

class RegressionDetector:
    """
    性能回归检测:
    - 基准存储
    - 自动对比
    - 阈值报警
    - 趋势分析
    """

    def __init__(self):
        self.baselines: Dict[str, Dict] = {}
        self.results: Dict[str, List[float]] = defaultdict(list)

    def set_baseline(self, name: str, metrics: Dict):
        self.baselines[name] = metrics

    def record(self, name: str, value: float):
        self.results[name].append(value)

    def check_regression(self, name: str, threshold: float = 0.10) -> Dict:
        """检查是否性能回归 (变差超过 threshold)"""
        if name not in self.baselines or name not in self.results:
            return {'status': 'no_data'}

        baseline = self.baselines[name]
        recent = self.results[name][-1]
        expected = baseline.get('value', 0)

        if expected == 0:
            return {'status': 'no_baseline'}

        delta = (recent - expected) / expected
        is_regression = delta > threshold

        return {
            'metric': name,
            'baseline': expected,
            'current': recent,
            'delta_pct': round(delta * 100, 2),
            'threshold_pct': round(threshold * 100, 2),
            'regression': is_regression,
            'status': 'REGRESSION' if is_regression else 'OK',
        }

    def trend(self, name: str) -> Dict:
        """分析性能趋势"""
        values = self.results.get(name, [])
        if len(values) < 2:
            return {'trend': 'insufficient_data'}

        # 简单线性回归
        n = len(values)
        x_mean = (n - 1) / 2
        y_mean = sum(values) / n

        numerator = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
        denominator = sum((i - x_mean) ** 2 for i in range(n))

        if denominator == 0:
            return {'trend': 'flat'}

        slope = numerator / denominator
        relative_slope = slope / max(1e-9, abs(y_mean))

        if relative_slope > 0.01:
            trend = 'degrading'
        elif relative_slope < -0.01:
            trend = 'improving'
        else:
            trend = 'stable'

        return {
            'slope': round(slope, 4),
            'relative_slope_pct': round(relative_slope * 100, 2),
            'trend': trend,
            'samples': n,
            'min': round(min(values), 3),
            'max': round(max(values), 3),
            'avg': round(y_mean, 3),
        }


# ═══════════════════════════════════════════════════════════════
# 4. 主运行函数
# ═══════════════════════════════════════════════════════════════

def print_sep(char='=', width=72):
    print(f'\n  {char * width}')


def main():
    print(f'\n{"█" * 78}')
    print(f'  WeaveSummer Performance Monitor & Analyzer')
    print(f'{"█" * 78}')

    monitor = PerformanceMonitor()
    hotspot = HotspotAnalyzer()
    regression = RegressionDetector()

    # 模拟性能数据收集
    print_sep()
    print('  1. 模拟性能数据采集')
    print_sep()

    with monitor.timer('render_frame'):
        monitor.inc('cycles', 1500)
        monitor.inc('instructions', 1200)
        monitor.inc('branch_predictions', 50)
        monitor.inc('branch_mispredicts', 3)
        monitor.inc('l1_hits', 800)
        monitor.inc('l1_misses', 20)
        monitor.inc('l2_hits', 15)
        monitor.inc('l2_misses', 5)
        monitor.inc('mem_reads', 100)
        monitor.inc('mem_writes', 50)
        monitor.inc('forwards', 30)
        monitor.inc('energy_nj', 45)

    hotspot.record_function('render_frame', 1_500_000)
    hotspot.record_function('wave_transform', 500_000)
    hotspot.record_function('attention', 400_000)
    hotspot.record_function('convolution', 300_000)
    hotspot.record_function('post_process', 200_000)

    hotspot.record_instruction('WATT')
    hotspot.record_instruction('WATT')
    hotspot.record_instruction('WATT')
    hotspot.record_instruction('WCONV')
    hotspot.record_instruction('WCONV')
    hotspot.record_instruction('WMIX')
    hotspot.record_instruction('QWT')
    hotspot.record_instruction('QWT')
    hotspot.record_instruction('QRN')
    hotspot.record_instruction('NOP')

    hotspot.record_memory_access(0x1000)
    hotspot.record_memory_access(0x1000)
    hotspot.record_memory_access(0x2000)
    hotspot.record_memory_access(0x3000)

    # 设置基准
    regression.set_baseline('frame_time', {'value': 1.5, 'unit': 'ms'})
    regression.set_baseline('IPC', {'value': 0.80, 'unit': 'ratio'})

    # 记录数据
    regression.record('frame_time', 1.5)
    regression.record('frame_time', 1.6)
    regression.record('frame_time', 1.45)
    regression.record('frame_time', 1.7)
    regression.record('frame_time', 1.55)

    regression.record('IPC', 0.80)
    regression.record('IPC', 0.82)
    regression.record('IPC', 0.78)
    regression.record('IPC', 0.85)
    regression.record('IPC', 0.81)

    # 生成报告
    perf_report = monitor.report()
    hotspot_report = hotspot.report()

    print_sep()
    print('  2. 性能计数器报告')
    print_sep()
    s = perf_report['summary']
    print(f'  周期: {s["cycles"]:,}')
    print(f'  指令: {s["instructions"]:,}')
    print(f'  IPC: {s["IPC"]}')
    print(f'  CPI: {s["CPI"]}')

    print_sep()
    print('  3. 分支预测')
    print_sep()
    bp = perf_report['branch_prediction']
    print(f'  总预测: {bp["total"]:,}')
    print(f'  误测: {bp["mispredicts"]:,}')
    print(f'  准确率: {bp["accuracy"]}%')

    print_sep()
    print('  4. 内存访问')
    print_sep()
    mem = perf_report['memory']
    print(f'  L1 命中率: {100 - mem["l1"]["miss_rate"]}%')
    print(f'  L2 命中率: {100 - mem["l2"]["miss_rate"]}%')
    print(f'  读: {mem["reads"]:,}  写: {mem["writes"]:,}')

    print_sep()
    print('  5. 管道统计')
    print_sep()
    pipe = perf_report['pipeline']
    print(f'  Stall 次数: {pipe["stalls"]:,}')
    print(f'  前递次数: {pipe["forwards"]:,}')
    print(f'  Stall 率: {pipe["stall_rate"]}%')

    print_sep()
    print('  6. 热点函数 TOP 5')
    print_sep()
    print(f'  {"函数":20s} {"时间(ms)":>10s} {"占比":>6s} {"调用":>6s} {"平均(ns)":>10s}')
    print(f'  {"-" * 55}')
    for f in hotspot_report['top_functions'][:5]:
        print(f'  {f["name"]:20s} {f["time_ms"]:>10.2f} {f["pct"]:>5.1f}% {f["calls"]:>6d} {f["avg_ns"]:>10.0f}')

    print_sep()
    print('  7. 热点指令 TOP 5')
    print_sep()
    print(f'  {"指令":10s} {"次数":>8s} {"占比":>6s}')
    print(f'  {"-" * 25}')
    for i in hotspot_report['hot_instructions'][:5]:
        print(f'  {i["opcode"]:10s} {i["count"]:>8d} {i["pct"]:>5.1f}%')

    print_sep()
    print('  8. 性能回归检测')
    print_sep()
    for metric in ['frame_time', 'IPC']:
        reg = regression.check_regression(metric)
        trend = regression.trend(metric)
        print(f'  {metric}:')
        print(f'    当前: {reg.get("current", "N/A")}')
        print(f'    基准: {reg.get("baseline", "N/A")}')
        print(f'    变化: {reg.get("delta_pct", "N/A")}%')
        print(f'    状态: {reg.get("status", "N/A")}')
        print(f'    趋势: {trend.get("trend", "N/A")}')

    print_sep()
    print('  9. 火焰图数据 (前 5)')
    print_sep()
    flame = monitor.generate_flamegraph_data()
    for f in flame[:5]:
        print(f'  {f["name"]:25s} {f["value"]:.3f} ms')

    print(f'\n{"█" * 78}')
    print(f'  Performance Monitor — Complete')
    print(f'{"█" * 78}\n')

    return {
        'performance': perf_report,
        'hotspots': hotspot_report,
        'flamegraph': flame,
    }


if __name__ == '__main__':
    main()
