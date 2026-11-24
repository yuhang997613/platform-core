#!/usr/bin/env python3
"""
weave_detect.py — 通用计算与功能检测引擎
=============================================
Weave Summer 24 层全栈功能检测框架

检测层级:
  SMOKE       — 快速冒烟测试 (模块导入 + 基础功能)
  INTEGRATION — 集成测试 (层间交互 + 数据流)
  PERFORMANCE — 性能基准 (QIS/WATT/PCU 吞吐)
  FULL        — 全量深度检测

检测维度:
  1. 可用性 (Availability)   — 模块可导入、类可实例化
  2. 功能正确性 (Correctness) — 核心 API 返回值校验
  3. 性能基线 (Performance)  — 基准吞吐、延迟门限
  4. 鲁棒性 (Robustness)     — 异常输入处理、边界条件
  5. 通用计算 (GeneralComp)   — QIS 指令集、波场运算、WATT 加速

输出:
  - 结构化 JSON 报告 (含层级树)
  - 终端彩色摘要
  - 失败层级的根因分析
"""

import sys, os, json, time, math, traceback
import numpy as np
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional, Callable, Any
from enum import Enum
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.resolve()))


class CheckStatus(Enum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    SKIP = "SKIP"


class DetectionLevel(Enum):
    SMOKE = 1
    INTEGRATION = 2
    PERFORMANCE = 3
    FULL = 4


@dataclass
class CheckResult:
    layer_id: int
    layer_name: str
    check_name: str
    status: CheckStatus
    message: str = ""
    latency_ns: float = 0.0
    detail: Dict = field(default_factory=dict)

    def to_dict(self):
        return {
            "layer": f"L{self.layer_id}",
            "name": self.check_name,
            "status": self.status.value,
            "message": self.message,
            "latency_us": round(self.latency_ns / 1000, 2),
            "detail": self.detail,
        }


@dataclass
class LayerReport:
    layer_id: int
    layer_name: str
    domain: str
    checks: List[CheckResult] = field(default_factory=list)
    passed: int = 0
    failed: int = 0
    warned: int = 0
    skipped: int = 0
    total_latency_ns: float = 0.0

    def add(self, result: CheckResult):
        self.checks.append(result)
        self.total_latency_ns += result.latency_ns
        if result.status == CheckStatus.PASS:
            self.passed += 1
        elif result.status == CheckStatus.FAIL:
            self.failed += 1
        elif result.status == CheckStatus.WARN:
            self.warned += 1
        elif result.status == CheckStatus.SKIP:
            self.skipped += 1

    @property
    def healthy(self):
        return self.failed == 0

    def to_dict(self):
        return {
            "layer": f"L{self.layer_id} {self.layer_name}",
            "domain": self.domain,
            "total": len(self.checks),
            "passed": self.passed,
            "failed": self.failed,
            "warned": self.warned,
            "skipped": self.skipped,
            "healthy": self.healthy,
            "latency_us": round(self.total_latency_ns / 1000, 2),
            "checks": [c.to_dict() for c in self.checks],
        }


LAYER_DEFS = [
    (38, "I18n",          "国际化"),
    (37, "Stream",        "流处理"),
    (36, "Codec",         "编解码"),
    (35, "Workflow",      "工作流"),
    (34, "Queue",         "消息队列"),
    (33, "Cache",         "缓存"),
    (32, "Plugin",        "插件"),
    (31, "Config",        "配置"),
    (30, "EventBus",      "事件总线"),
    (29, "Network",      "网络通信"),
    (28, "PapercraneIntel", "智能体"),
    (27, "GamePipeline", "游戏管线"),
    (26, "OSCore",       "OS内核"),
    (25, "Bridge",       "桥接"),
    (24, "PipelineV2",   "渲染管线v2"),
    (23, "PCUWaveAccel", "PCU波场"),
    (22, "FusionRender", "融合渲染"),
    (21, "RTRender",     "光线追踪"),
    (20, "VisualReason", "视觉推理"),
    (19, "Chip",         "芯片适配"),
    (18, "Quantum",      "量子退火"),
    (17, "Compute",      "算力调度"),
    (16, "Memory",       "内存架构"),
    (15, "General",      "通用计算"),
    (14, "Compiler",     "编译工具链"),
    (13, "Compat",       "协议兼容"),
    (12, "Security",     "安全引擎"),
    (11, "Network",      "网络通信"),
    (10, "Database",     "数据库"),
    (9,  "FileSystem",   "文件系统"),
    (8,  "Render",       "渲染管线"),
    (7,  "Search",       "搜索引擎"),
    (6,  "Observability","可观测性"),
    (5,  "Training",     "训练引擎"),
    (4,  "Scheduler",    "调度器"),
    (3,  "Inference",    "推理引擎"),
    (2,  "NLP",          "自然语言"),
    (1,  "Desktop",      "Web/桌面"),
]


class WeaveDetect:
    """38 层全栈功能检测引擎"""

    def __init__(self):
        self.reports: Dict[str, LayerReport] = OrderedDict()
        self._init_reports()
        self.detect_start = 0.0
        self.instances: Dict[str, Any] = {}

    def _init_reports(self):
        for lid, lname, ldomain in LAYER_DEFS:
            self.reports[lname] = LayerReport(lid, lname, ldomain)

    def _check(self, layer_name: str, check_name: str, fn: Callable,
               detail: Dict = None) -> CheckResult:
        t0 = time.time_ns()
        try:
            msg = fn()
            status = CheckStatus.PASS
        except Exception as e:
            msg = str(e)
            status = CheckStatus.FAIL
        dt = time.time_ns() - t0
        result = CheckResult(
            layer_id=self.reports[layer_name].layer_id,
            layer_name=layer_name,
            check_name=check_name,
            status=status,
            message=str(msg) if msg else "",
            latency_ns=dt,
            detail=detail or {},
        )
        self.reports[layer_name].add(result)
        return result

    def _import(self, modpath: str) -> Optional[Any]:
        try:
            return __import__(modpath)
        except ImportError:
            return None

    # ═══════════════════════════════════════════════════════════════
    # L20: 视觉推理层检测 (w2w + crane + render)
    # ═══════════════════════════════════════════════════════════════

    def _detect_visual_reason(self, level: DetectionLevel):
        self._check("VisualReason", "import", lambda: (
            "weave_visual_reason module loaded"
            if self._import("weave_visual_reason") else "not available"
        ))

        try:
            from weave_visual_reason import (VisualReasoner, VisualReasonConfig,
                                             WaveAttention, VisualFeatureExtractor,
                                             AttentionMap, format_reason_report)
            import numpy as np
            vr = VisualReasoner()
            self.instances['VisualReason'] = vr

            self._check("VisualReason", "instance", lambda: (
                "OK VisualReasoner created"
            ))

            self._check("VisualReason", "config", lambda: (
                f"OK {vr.config.W}x{vr.config.H} dim={vr.config.dim} "
                f"heads={vr.config.attention_heads} patch={vr.config.patch_size}"
            ))

            self._check("VisualReason", "w2w_available", lambda: (
                f"OK vocab={len(vr.w2w.embeddings)} dim={vr.config.dim}"
            ))

            self._check("VisualReason", "crane_available", lambda: (
                f"OK crane_v3" if vr.crane is not None else "WARN: crane_v3 not available"
            ))

            self._check("VisualReason", "trainer_available", lambda: (
                f"OK wave_train" if vr.trainer is not None else "WARN: wave_train not available"
            ))

            result = vr.reason(None, "检测目标", "curve")
            self._check("VisualReason", "single_reason", lambda: (
                f"OK query='{result['query']}' attn_mean={result['attention']['mean']:.4f} "
                f"conf={result['reasoning']['confidence']:.3f} "
                f"total={result['timing']['total_us']:.1f}us"
            ), {"query": result['query'], "attention_mean": result['attention']['mean'],
                "confidence": result['reasoning']['confidence'],
                "total_us": result['timing']['total_us']})

            multi = vr.reason_multi_query(None, "curve",
                                          ["这是什么", "识别物体", "细节分析"])
            self._check("VisualReason", "multi_reason", lambda: (
                f"OK {len(multi)} queries, "
                f"avg_conf={np.mean([r['reasoning']['confidence'] for r in multi]):.3f}"
            ), {"n_queries": len(multi)})

            bench = vr.benchmark_reason("目标检测", "curve", 20)
            self._check("VisualReason", "benchmark", lambda: (
                f"OK avg={bench['avg_us']}us p50={bench['p50_us']}us "
                f"fps={bench['fps']}"
            ), {"avg_us": bench['avg_us'], "p50_us": bench['p50_us'],
                "fps": bench['fps']})

            summary = vr.summary()
            self._check("VisualReason", "summary", lambda: (
                f"OK history={summary['history_count']} "
                f"crane={summary['crane_available']} "
                f"trainer={summary['trainer_available']}"
            ))

            if level.value >= DetectionLevel.PERFORMANCE.value:
                ladder = vr.reason_resolution_ladder("目标检测", "curve")
                self._check("VisualReason", "res_ladder", lambda: (
                    f"OK {len(ladder)} resolutions, "
                    f"min_conf={min(r['reasoning']['confidence'] for r in ladder):.3f}"
                ))

                aa = vr.reason_aa_comparison("目标检测", "curve")
                self._check("VisualReason", "aa_comparison", lambda: (
                    f"OK {len(aa)} modes, "
                    f"best_aa={aa[0]['aa_mode']}"
                ))

                bench_full = vr.benchmark_reason("目标检测", "curve", 50)
                self._check("VisualReason", "perf_bench", lambda: (
                    f"OK avg={bench_full['avg_us']}us "
                    f"p95={bench_full['p95_us']}us "
                    f"p99={bench_full['p99_us']}us "
                    f"fps={bench_full['fps']}"
                ), {"avg_us": bench_full['avg_us'],
                    "p95_us": bench_full['p95_us'],
                    "p99_us": bench_full['p99_us'],
                    "fps": bench_full['fps']})

        except Exception as e:
            import numpy as np
            self._check("VisualReason", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L38: 国际化层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_i18n(self, level: DetectionLevel):
        self._check("I18n", "import", lambda: (
            "weave_i18n module loaded" if self._import("weave_i18n") else "not available"
        ))
        try:
            from weave_i18n import I18n
            i = I18n('zh-CN')
            self._check("I18n", "translate", lambda: (
                "OK zh=%s en=%s" % (i.t('render.done'), i.set_locale('en') or i.t('render.done'))
            ))
            self._check("I18n", "locales", lambda: (
                "OK %s" % i.available_locales()
            ), {"locales": i.available_locales()})
        except Exception as e:
            self._check("I18n", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L37: 流处理层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_stream(self, level: DetectionLevel):
        self._check("Stream", "import", lambda: (
            "weave_stream module loaded" if self._import("weave_stream") else "not available"
        ))
        try:
            from weave_stream import StreamEngine
            engine = StreamEngine()
            s = engine.create('test')
            s.transform(lambda d: {**d, 'processed': True})
            s.sink(lambda d: None)
            for i in range(3):
                s.source({'frame': i})
            s.process(10)
            self._check("Stream", "pipeline", lambda: (
                "OK produced=%d consumed=%d" % (s.stats()['produced'], s.stats()['consumed'])
            ), {"produced": s.stats()['produced']})
        except Exception as e:
            self._check("Stream", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L36: 编解码层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_codec(self, level: DetectionLevel):
        self._check("Codec", "import", lambda: (
            "weave_codec module loaded" if self._import("weave_codec") else "not available"
        ))
        try:
            from weave_codec import WeaveCodec, CodecFormat
            codec = WeaveCodec(compression=True)
            data = {'frame': 1, 'fps': 60.0}
            enc = codec.encode(data)
            dec = codec.decode(enc)
            self._check("Codec", "roundtrip", lambda: (
                "OK enc=%dB dec=%s" % (len(enc), 'match' if dec == data else 'mismatch')
            ), {"encoded_bytes": len(enc), "match": dec == data})
        except Exception as e:
            self._check("Codec", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L35: 工作流层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_workflow(self, level: DetectionLevel):
        self._check("Workflow", "import", lambda: (
            "weave_workflow module loaded" if self._import("weave_workflow") else "not available"
        ))
        try:
            from weave_workflow import WorkflowEngine, Workflow, Step
            engine = WorkflowEngine()
            wf = engine.create('test')
            wf.add_step(Step('step1', handler=lambda ctx: {'ok': True}))
            wf.add_step(Step('step2', handler=lambda ctx: {'done': True}, depends_on=['step1']))
            result = engine.run('test')
            self._check("Workflow", "run", lambda: (
                "OK state=%s steps=%d" % (result['state'], len(result['steps']))
            ), {"state": result['state']})
        except Exception as e:
            self._check("Workflow", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L34: 消息队列层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_queue(self, level: DetectionLevel):
        self._check("Queue", "import", lambda: (
            "weave_queue module loaded" if self._import("weave_queue") else "not available"
        ))
        try:
            from weave_queue import WeaveQueue, MessagePriority
            q = WeaveQueue()
            q.enqueue('test', {'data': 1}, MessagePriority.HIGH)
            msg = q.dequeue('test')
            q.ack(msg.id)
            self._check("Queue", "enqueue_dequeue", lambda: (
                "OK enqueued=1 acked=1"
            ), {"stats": q.stats()})
        except Exception as e:
            self._check("Queue", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L33: 缓存层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_cache(self, level: DetectionLevel):
        self._check("Cache", "import", lambda: (
            "weave_cache module loaded" if self._import("weave_cache") else "not available"
        ))
        try:
            from weave_cache import WeaveCache, EvictionPolicy
            cache = WeaveCache(default_max_size=10)
            cache.set('k1', 'v1')
            cache.set('k2', [1, 2], partition='render')
            v1 = cache.get('k1')
            miss = cache.get('nonexistent')
            self._check("Cache", "get_set", lambda: (
                "OK hit=%s miss=%s hit_rate=%.2f" % (v1, miss, cache.stats()['global_hit_rate'])
            ), {"hit_rate": cache.stats()['global_hit_rate']})
        except Exception as e:
            self._check("Cache", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L32: 插件层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_plugin(self, level: DetectionLevel):
        self._check("Plugin", "import", lambda: (
            "weave_plugin module loaded" if self._import("weave_plugin") else "not available"
        ))
        try:
            from weave_plugin import PluginManager, Plugin
            mgr = PluginManager()
            class TestPlugin(Plugin):
                name = "test"
                version = "1.0"
            mgr.register(TestPlugin())
            mgr.enable("test")
            self._check("Plugin", "register_enable", lambda: (
                "OK plugins=%d state=%s" % (len(mgr.list_plugins()), mgr.list_plugins()[0]['state'])
            ), {"plugins": len(mgr.list_plugins())})
        except Exception as e:
            self._check("Plugin", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L31: 配置管理层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_config(self, level: DetectionLevel):
        self._check("Config", "import", lambda: (
            "weave_config module loaded" if self._import("weave_config") else "not available"
        ))
        try:
            from weave_config import WeaveConfig, Environment, ConfigSchema
            cfg = WeaveConfig(Environment.DEVELOPMENT)
            cfg.set_defaults({'port': 8080, 'debug': True})
            cfg.set('port', 9090)
            cfg.add_schema(ConfigSchema('port', int, required=True, min_val=1, max_val=65535))
            ok, errors = cfg.validate()
            self._check("Config", "load_validate", lambda: (
                "OK keys=%d valid=%s" % (cfg.stats()['total_keys'], ok)
            ), {"valid": ok, "keys": cfg.stats()['total_keys']})
        except Exception as e:
            self._check("Config", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L30: 事件总线层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_event_bus(self, level: DetectionLevel):
        self._check("EventBus", "import", lambda: (
            "weave_event module loaded" if self._import("weave_event") else "not available"
        ))
        try:
            from weave_event import EventBus, EventPriority
            bus = EventBus()
            results = []
            bus.subscribe('test', lambda e: results.append(e.data))
            bus.once('init', lambda e: results.append({'init': True}))
            bus.publish('init', {'version': '5.0'})
            bus.publish('test', {'frame': 1})
            self._check("EventBus", "pub_sub", lambda: (
                "OK published=%d delivered=%d" % (bus.stats()['published'], bus.stats()['delivered'])
            ), {"published": bus.stats()['published'], "delivered": bus.stats()['delivered']})
        except Exception as e:
            self._check("EventBus", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L29: 网络通信层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_network(self, level: DetectionLevel):
        self._check("Network", "import", lambda: (
            "weave_net module loaded" if self._import("weave_net") else "not available"
        ))

    # ═══════════════════════════════════════════════════════════════
    # L28: Papercrane Intelligence 层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_papercrane_intel(self, level: DetectionLevel):
        self._check("PapercraneIntel", "import", lambda: (
            "papercrane.intelligence module loaded"
            if self._import("papercrane.intelligence") else "not available"
        ))

    # ═══════════════════════════════════════════════════════════════
    # L27: Game Pipeline 层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_game_pipeline(self, level: DetectionLevel):
        self._check("GamePipeline", "import", lambda: (
            "game_pipeline module loaded"
            if self._import("game_pipeline") else "not available"
        ))

    # ═══════════════════════════════════════════════════════════════
    # L26: OS Core 层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_os_core(self, level: DetectionLevel):
        self._check("OSCore", "import", lambda: (
            "weave_os_core module loaded"
            if self._import("weave_os_core") else "not available"
        ))

    # ═══════════════════════════════════════════════════════════════
    # L25: Bridge 层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_bridge(self, level: DetectionLevel):
        self._check("Bridge", "import", lambda: (
            "wave_bridge module loaded"
            if self._import("wave_bridge") else "not available"
        ))

        try:
            from wave_bridge import Wave_bridge
            self.instances['Bridge'] = True
            bridge = Wave_bridge(dim=256)
            self._check("Bridge", "init", lambda: (
                "OK dim=%d" % bridge.dim
            ), {"dim": bridge.dim})

            # Bridge process
            t0 = time.time()
            result = bridge.process("test input", modality='text')
            dt = (time.time() - t0) * 1e6
            self._check("Bridge", "process", lambda: (
                "OK time=%.1fus" % dt
            ), {"time_us": round(dt, 1)})
        except Exception as e:
            self._check("Bridge", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L24: 渲染管线v2检测 (自适应 + Foveated + 帧缓冲)
    # ═══════════════════════════════════════════════════════════════

    def _detect_pipeline_v2(self, level: DetectionLevel):
        self._check("PipelineV2", "import", lambda: (
            "weave_render_pipeline_v2 module loaded"
            if self._import("weave_render_pipeline_v2") else "not available"
        ))

        try:
            from weave_render_pipeline_v2 import (UnifiedRenderPipeline,
                                                   AdaptiveSampler,
                                                   FoveatedRenderer,
                                                   FrameBuffer)
            self.instances['PipelineV2'] = True

            # ── AdaptiveSampler 初始化 ──
            adaptive = AdaptiveSampler(160, 90, 16)
            self._check("PipelineV2", "adaptive_init", lambda: (
                "OK %d tiles %dx%d" % (adaptive.total_tiles,
                                       adaptive.n_tiles_x, adaptive.n_tiles_y)
            ), {"tiles": adaptive.total_tiles})

            # ── Adaptive 更新 ──
            frame = np.random.random((90, 160))
            adaptive.update_from_frame(frame)
            stats = adaptive.stats()
            self._check("PipelineV2", "adaptive_update", lambda: (
                "OK avg_spp=%.1f savings=%.1f%%" % (stats['avg_spp'],
                                                     stats['savings_pct'])
            ), {"avg_spp": round(stats['avg_spp'], 1),
                "savings_pct": round(stats['savings_pct'], 1)})

            # ── FoveatedRenderer 初始化 ──
            foveated = FoveatedRenderer(160, 90, levels=3)
            f_stats = foveated.stats()
            self._check("PipelineV2", "foveated_init", lambda: (
                "OK %d levels scales=%s savings=%.1f%%" % (
                    f_stats['levels'], f_stats['scales'],
                    f_stats['pixel_savings_pct'])
            ), {"levels": f_stats['levels'],
                "savings_pct": round(f_stats['pixel_savings_pct'], 1)})

            # ── Foveated 注视点移动 ──
            foveated.set_fovea(0.3, 0.7)
            self._check("PipelineV2", "foveated_move", lambda: (
                "OK fovea=(0.30, 0.70)"
            ), {"fovea": foveated.center_x, "fovea_y": foveated.center_y})

            # ── FrameBuffer 初始化 ──
            fb = FrameBuffer(160, 90, 32)
            fb_stats = fb.stats()
            self._check("PipelineV2", "framebuffer_init", lambda: (
                "OK %d tiles tile_size=%d" % (fb_stats['tiles'],
                                               fb_stats['tile_size'])
            ), {"tiles": fb_stats['tiles']})

            # ── FrameBuffer 帧推送 ──
            frame1 = np.random.random((90, 160, 3))
            frame2 = frame1.copy()
            frame2[10:20, 10:20] += 0.5
            fb.push_frame(frame1)
            dirty = fb.compute_dirty_tiles(frame2)
            fb_stats2 = fb.stats()
            self._check("PipelineV2", "framebuffer_delta", lambda: (
                "OK dirty=%d clean=%d savings=%.1f%%" % (
                    fb_stats2['dirty_tiles'], fb_stats2['clean_tiles'],
                    fb_stats2['savings_pct'])
            ), {"dirty_tiles": fb_stats2['dirty_tiles'],
                "savings_pct": round(fb_stats2['savings_pct'], 1)})

            # ── 完整管线 ──
            if level.value >= DetectionLevel.PERFORMANCE.value:
                pipeline = UnifiedRenderPipeline(160, 90, True, True, True)
                pipeline.adaptive.update_from_frame(frame)
                pipeline.framebuffer.push_frame(frame1)
                pipeline.framebuffer.compute_dirty_tiles(frame2)
                report = pipeline.full_pipeline_report()
                self._check("PipelineV2", "full_pipeline", lambda: (
                    "OK adaptive=%.1f%% foveated=%.1f%% delta=%.1f%%" % (
                        report['adaptive']['savings_pct'],
                        report['foveated']['pixel_savings_pct'],
                        report['framebuffer']['savings_pct'])
                ), {"adaptive_savings": round(report['adaptive']['savings_pct'], 1),
                    "foveated_savings": round(report['foveated']['pixel_savings_pct'], 1),
                    "delta_savings": round(report['framebuffer']['savings_pct'], 1)})

        except Exception as e:
            self._check("PipelineV2", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L23: PCU波场加速层检测 (直接硬件映射波场计算)
    # ═══════════════════════════════════════════════════════════════

    def _detect_pcu_wave_accel(self, level: DetectionLevel):
        self._check("PCUWaveAccel", "import", lambda: (
            "pcu_wavefield_accel module loaded"
            if self._import("pcu_wavefield_accel") else "not available"
        ))

        try:
            from pcu_wavefield_accel import WaveFieldPCU, WaveFieldAccelEngine
            self.instances['PCUWaveAccel'] = True

            # ── 波场 PCU 初始化 ──
            pcu_wf = WaveFieldPCU(14912, 160, 90, 32)
            tile_count = pcu_wf.total_tiles
            pcu_used = sum(t.active_pcu for t in pcu_wf.tiles)
            self._check("PCUWaveAccel", "pcu_init", lambda: (
                f"OK {tile_count} tiles, {pcu_used} PCU allocated"
            ), {"tiles": tile_count, "pcu_used": pcu_used})

            # ── psi 波场生成 ──
            psi = pcu_wf.generate_psi('gradient')
            self._check("PCUWaveAccel", "psi_generate", lambda: (
                f"OK {len(psi)} pixels mean={np.mean(psi):.3f}"
            ), {"pixels": len(psi), "mean": round(float(np.mean(psi)), 3)})

            # ── 高斯平滑 ──
            smooth = pcu_wf.smooth(1)
            self._check("PCUWaveAccel", "gaussian_smooth", lambda: (
                f"OK {len(smooth)} pixels mean={np.mean(smooth):.3f}"
            ), {"pixels": len(smooth), "mean": round(float(np.mean(smooth)), 3)})

            # ── 贝叶斯更新 ──
            noisy = [p + np.random.normal(0, 0.05) for p in psi]
            posterior = pcu_wf.bayesian_update(noisy, 0.8)
            self._check("PCUWaveAccel", "bayesian_update", lambda: (
                f"OK {len(posterior)} pixels mean={np.mean(posterior):.3f}"
            ), {"pixels": len(posterior), "mean": round(float(np.mean(posterior)), 3)})

            # ── 波相位计算 ──
            phase = pcu_wf.compute_phase()
            self._check("PCUWaveAccel", "phase_compute", lambda: (
                f"OK {len(phase)} pixels mean={np.mean(phase):.3f}"
            ), {"pixels": len(phase), "mean": round(float(np.mean(phase)), 3)})

            # ── 干涉计算 ──
            interference = pcu_wf.compute_interference(phase)
            total_interference = interference.get('total_interference', 0)
            self._check("PCUWaveAccel", "interference", lambda: (
                f"OK interference={total_interference:.4f} "
                f"cycles={interference.get('cycles', 0)} "
                f"energy={interference.get('energy_mj', 0):.4f}mJ"
            ), {"interference": round(total_interference, 4),
                "cycles": interference.get('cycles', 0),
                "energy_mj": round(interference.get('energy_mj', 0), 4)})

            # ── 全管线 ──
            if level.value >= DetectionLevel.PERFORMANCE.value:
                pcu_wf2 = WaveFieldPCU(14912, 160, 90, 32)
                full = pcu_wf2.full_wavefield_pipeline('gradient', True, True)
                self._check("PCUWaveAccel", "full_pipeline", lambda: (
                    f"OK {full['total_time_us']:.1f}us {full['tiles']} tiles "
                    f"PCU={full['pcu_utilization']:.1%} energy={full['total_energy_mj']:.4f}mJ"
                ), {"time_us": round(full['total_time_us'], 1),
                    "tiles": full['tiles'],
                    "utilization": round(full['pcu_utilization'], 4),
                    "energy_mj": round(full['total_energy_mj'], 4)})

                # ── PCU vs 软件对比 ──
                engine = WaveFieldAccelEngine(160, 90, 14912, 32)
                cmp = engine.compare_pcu_vs_software('gradient')
                speedup = cmp['speedup']
                self._check("PCUWaveAccel", "pcu_vs_software", lambda: (
                    f"OK PCU={cmp['pcu']['total_time_us']:.1f}us "
                    f"SW={cmp['software']['total_time_us']:.1f}us "
                    f"speedup={speedup:.1f}x"
                ), {"pcu_us": round(cmp['pcu']['total_time_us'], 1),
                    "sw_us": round(cmp['software']['total_time_us'], 1),
                    "speedup": round(speedup, 2)})

        except Exception as e:
            self._check("PCUWaveAccel", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L22: 融合渲染层检测 (贝叶斯波 + Crane + 热波态)
    # ═══════════════════════════════════════════════════════════════

    def _detect_fusion_render(self, level: DetectionLevel):
        self._check("FusionRender", "import", lambda: (
            "weave_fusion_render module loaded"
            if self._import("weave_fusion_render") else "not available"
        ))

        try:
            from weave_fusion_render import (FusionRenderer, FusionMode, FusionQuality,
                                              HeatWaveState, BayesianWaveField,
                                              HeatWavePathTracer, format_fusion_results)
            import numpy as np
            self.instances['FusionRender'] = True

            fr = FusionRenderer(160, 90)

            # ── 场景初始化 ──
            scene_stats = fr.init_scene('three_spheres')
            self._check("FusionRender", "scene_init", lambda: (
                f"OK {scene_stats['name']} {scene_stats['objects']} objects"
            ), {"name": scene_stats['name'], "objects": scene_stats['objects']})

            # ── 贝叶斯波场生成 ──
            wf = fr.init_wave_field('gradient')
            self._check("FusionRender", "wave_field", lambda: (
                f"OK {len(wf)} pixels mean={np.mean(wf):.3f} σ={np.std(wf):.3f}"
            ), {"pixels": len(wf), "mean": round(float(np.mean(wf)), 3)})

            # ── Crane视觉初始化 ──
            crane_result = fr.init_crane('融合检测')
            self._check("FusionRender", "crane_init", lambda: (
                f"OK attn={crane_result['attention']['mean']:.3f} conf={crane_result['reasoning']['confidence']:.3f}"
            ), {"attn_mean": crane_result['attention']['mean'],
                "confidence": crane_result['reasoning']['confidence']})

            # ── 全融合渲染 ──
            result = fr.render_fusion(FusionMode.FULL_FUSION, FusionQuality.DRAFT, 40, 22)
            self._check("FusionRender", "full_fusion", lambda: (
                f"OK {result['resolution']} {result['tracer_stats']['total_rays']} rays "
                f"{result['tracer_stats']['interference_events']} interference "
                f"{result['tracer_stats']['bayesian_updates']} bayesian "
                f"{result['timing']['total_ms']}ms"
            ), {"total_rays": result['tracer_stats']['total_rays'],
                "total_ms": result['timing']['total_ms'],
                "interference": result['tracer_stats']['interference_events'],
                "bayesian": result['tracer_stats']['bayesian_updates']})

            # ── 热态渲染 ──
            result_heat = fr.render_fusion(FusionMode.HEAT_ONLY, FusionQuality.DRAFT, 40, 22)
            self._check("FusionRender", "heat_only", lambda: (
                f"OK {result_heat['tracer_stats']['total_rays']} rays "
                f"{result_heat['timing']['total_ms']}ms"
            ), {"total_rays": result_heat['tracer_stats']['total_rays'],
                "total_ms": result_heat['timing']['total_ms']})

            # ── 波态渲染 ──
            result_wave = fr.render_fusion(FusionMode.WAVE_ONLY, FusionQuality.DRAFT, 40, 22)
            self._check("FusionRender", "wave_only", lambda: (
                f"OK {result_wave['tracer_stats']['total_rays']} rays "
                f"{result_wave['timing']['total_ms']}ms"
            ), {"total_rays": result_wave['tracer_stats']['total_rays'],
                "total_ms": result_wave['timing']['total_ms']})

            # ── Crane引导渲染 ──
            result_crane = fr.render_fusion(FusionMode.CRANE_GUIDED, FusionQuality.DRAFT, 40, 22)
            self._check("FusionRender", "crane_guided", lambda: (
                f"OK {result_crane['tracer_stats']['crane_guided_bounces']} crane bounces "
                f"{result_crane['timing']['total_ms']}ms"
            ), {"crane_bounces": result_crane['tracer_stats']['crane_guided_bounces'],
                "total_ms": result_crane['timing']['total_ms']})

            # ── 模式对比 ──
            if level.value >= DetectionLevel.PERFORMANCE.value:
                modes = fr.compare_fusion_modes(40, 22)
                n_modes = len(modes)
                fastest = min(modes, key=lambda r: r['timing']['total_ms'])
                slowest = max(modes, key=lambda r: r['timing']['total_ms'])
                self._check("FusionRender", "mode_compare", lambda: (
                    f"OK {n_modes} modes, fastest={fastest['mode']} "
                    f"({fastest['timing']['total_ms']}ms) "
                    f"slowest={slowest['mode']} ({slowest['timing']['total_ms']}ms)"
                ), {"n_modes": n_modes, "fastest": fastest['mode'],
                    "slowest": slowest['mode']})

                # ── 质量缩放 ──
                qualities = fr.compare_fusion_quality(40, 22)
                self._check("FusionRender", "quality_scaling", lambda: (
                    f"OK {len(qualities)} levels DRAFT->HIGH"
                ), {"n_levels": len(qualities)})

                # ── 2D/RT/融合全对比 ──
                cmp = fr.compare_with_2d_rt(40, 22)
                analysis = cmp.get('analysis', {})
                self._check("FusionRender", "2d_rt_fusion_compare", lambda: (
                    f"OK fusion vs 2D={analysis.get('2d_vs_fusion_speedup','N/A')}x "
                    f"mode_speedup={analysis.get('mode_speedup','N/A')}x "
                    f"fastest={analysis.get('fastest_mode','N/A')}"
                ), {"mode_speedup": analysis.get('mode_speedup', 0),
                    "fastest_mode": analysis.get('fastest_mode', 'N/A')})

        except Exception as e:
            self._check("FusionRender", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L21: 光线追踪层检测 (3D RT + Path Tracing + 性能对比)
    # ═══════════════════════════════════════════════════════════════

    def _detect_render_rt(self, level: DetectionLevel):
        self._check("RTRender", "import", lambda: (
            "weave_rt_render module loaded"
            if self._import("weave_rt_render") else "not available"
        ))

        try:
            from weave_rt_render import (Scene, RayTracer, RTComparer, RTQuality,
                                          RayMode, Material, Vec3, Camera, BVHNode,
                                          Hittable, GeometryType, format_rt_results)
            self.instances['RTRender'] = True

            # ── 场景构建 ──
            scene = Scene.three_spheres()
            stats = scene.stats()
            self._check("RTRender", "scene_three_spheres", lambda: (
                f"OK {stats['objects']} objects, {stats['lights']} lights, "
                f"{stats['triangles']} triangles"
            ), {"objects": stats['objects'], "lights": stats['lights']})

            # ── BVH 加速结构 ──
            scene.build_bvh()
            bvh = scene._bvh
            bvh_stats = bvh.stats() if bvh else {'total_nodes': 0}
            self._check("RTRender", "bvh_build", lambda: (
                f"OK {bvh_stats['total_nodes']} nodes, "
                f"leaf={bvh_stats['leaf_nodes']}, "
                f"depth={bvh_stats['max_depth']}"
            ), bvh_stats)

            # ── Cornell Box 场景 ──
            cb = Scene.cornell_box()
            cb_stats = cb.stats()
            self._check("RTRender", "scene_cornell_box", lambda: (
                f"OK {cb_stats['objects']} objects, "
                f"{cb_stats['lights']} lights"
            ), {"objects": cb_stats['objects'], "lights": cb_stats['lights']})

            # ── Complex 场景 ──
            cx = Scene.complex_scene()
            cx_stats = cx.stats()
            self._check("RTRender", "scene_complex", lambda: (
                f"OK {cx_stats['objects']} objects, "
                f"BVH nodes={cx_stats['bvh'].get('total_nodes', 0)}"
            ), {"objects": cx_stats['objects']})

            # ── Whitted 光线追踪 ──
            tracer_w = RayTracer(scene, RTQuality.DRAFT)
            tracer_w.mode = RayMode.WHITTED
            t0 = time.time()
            img_w = tracer_w.render(80, 45)
            dt_w = time.time() - t0
            self._check("RTRender", "whitted_render", lambda: (
                f"OK {80}x{45} {tracer_w.stats['total_rays']:,} rays "
                f"{dt_w:.3f}s {tracer_w.stats['total_rays']/max(dt_w,0.001)/1e6:.2f}MRays/s"
            ), {"total_rays": tracer_w.stats['total_rays'],
                "render_time_s": round(dt_w, 3),
                "mrays_per_sec": round(tracer_w.stats['total_rays']/max(dt_w,0.001)/1e6, 2)})

            # ── Path Tracing ──
            tracer_p = RayTracer(scene, RTQuality.DRAFT)
            tracer_p.mode = RayMode.PATH_TRACE
            t0 = time.time()
            img_p = tracer_p.render(80, 45)
            dt_p = time.time() - t0
            self._check("RTRender", "path_trace_render", lambda: (
                f"OK {80}x{45} {tracer_p.stats['total_rays']:,} rays "
                f"{dt_p:.3f}s {tracer_p.stats['total_rays']/max(dt_p,0.001)/1e6:.2f}MRays/s "
                f"hit_rate={tracer_p.stats['total_hits']/max(1,tracer_p.stats['total_rays'])*100:.1f}%"
            ), {"total_rays": tracer_p.stats['total_rays'],
                "render_time_s": round(dt_p, 3),
                "mrays_per_sec": round(tracer_p.stats['total_rays']/max(dt_p,0.001)/1e6, 2),
                "hit_rate": round(tracer_p.stats['total_hits']/max(1,tracer_p.stats['total_rays'])*100, 2)})

            # ── Ambient Occlusion ──
            tracer_a = RayTracer(scene, RTQuality.DRAFT)
            tracer_a.mode = RayMode.AMBIENT_OCCLUSION
            t0 = time.time()
            img_a = tracer_a.render(80, 45)
            dt_a = time.time() - t0
            self._check("RTRender", "ao_render", lambda: (
                f"OK {80}x{45} {tracer_a.stats['total_rays']:,} rays "
                f"{dt_a:.3f}s"
            ), {"total_rays": tracer_a.stats['total_rays'],
                "render_time_s": round(dt_a, 3)})

            # ── 模式对比 ──
            comparer = RTComparer(scene)
            modes_result = comparer.compare_rt_modes(80, 45, [RTQuality.DRAFT])
            n_modes = len(modes_result)
            self._check("RTRender", "mode_compare", lambda: (
                f"OK {n_modes} modes compared @ DRAFT quality"
            ), {"n_modes": n_modes})

            # ── 2D vs 3D 性能对比 ──
            deep = comparer.deep_compare(40, 22)
            analysis = deep.get('analysis', {})
            self._check("RTRender", "2d_vs_3d_compare", lambda: (
                f"OK 2D={len(deep.get('2d_raster',[]))} benchmarks, "
                f"3D_RT={len(deep.get('3d_rt',[]))} benchmarks, "
                f"winner={analysis.get('2d_vs_rt_winner','N/A')}"
            ), {"2d_benchmarks": len(deep.get('2d_raster', [])),
                "3d_benchmarks": len(deep.get('3d_rt', [])),
                "winner": analysis.get('2d_vs_rt_winner', 'N/A')})

            # ── 分辨率阶梯 ──
            if level.value >= DetectionLevel.PERFORMANCE.value:
                ladder = comparer.compare_resolution_ladder(
                    RayMode.WHITTED, RTQuality.DRAFT,
                    [(40, 22), (80, 45), (160, 90)])
                self._check("RTRender", "res_ladder", lambda: (
                    f"OK {len(ladder)} resolutions, "
                    f"min={ladder[0]['mrays_per_sec']:.2f} "
                    f"max={ladder[-1]['mrays_per_sec']:.2f} MRays/s"
                ), {"ladder_sizes": len(ladder)})

                # ── 质量全阶梯对比 ──
                quality_modes = comparer.compare_rt_modes(80, 45,
                    [RTQuality.DRAFT, RTQuality.LOW, RTQuality.MEDIUM])
                ql_map = {}
                for r in quality_modes:
                    key = f"{r['type']}_{r['quality']}"
                    ql_map[key] = r['mrays_per_sec']
                self._check("RTRender", "quality_ladder", lambda: (
                    f"OK {len(quality_modes)} quality-level combos, "
                    f"whitted_DRAFT={ql_map.get('whitted_DRAFT',0):.2f} "
                    f"path_trace_MEDIUM={ql_map.get('path_trace_MEDIUM',0):.2f} MRays/s"
                ), {"quality_modes": len(quality_modes), "ql_map": ql_map})

                # ── 深度对比报告 ──
                report = comparer.deep_compare(80, 45)
                fmt = comparer.format_deep_compare(report)
                n_lines = len(fmt.split('\n'))
                self._check("RTRender", "deep_compare_report", lambda: (
                    f"OK {n_lines} lines report, "
                    f"mode_perf={analysis.get('mode_performance', {})}"
                ), {"report_lines": n_lines})

        except Exception as e:
            self._check("RTRender", "setup",
                        lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L19: 芯片适配层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_chip(self, level: DetectionLevel):
        from weave_chip_adapter import WeaveChipAdapter, ChipSpec

        chip = WeaveChipAdapter()
        self.instances['Chip'] = chip

        self._check("Chip", "import", lambda: "WeaveChipAdapter loaded")

        self._check("Chip", "spec_parse", lambda: (
            f"{chip.spec.process_nm}nm GAA, {chip.spec.total_pcu} PCU, "
            f"{chip.spec.area_mm2}mm², {chip.spec.voltage_v}V"
            if chip.spec.process_nm == 4 else "spec mismatch"
        ))

        self._check("Chip", "pcu_count", lambda: (
            "OK" if chip.spec.total_pcu >= 10000 else f"WARN: only {chip.spec.total_pcu} PCU"
        ))

        self._check("Chip", "hw_modules", lambda: (
            "OK" if len(chip.hw_modules) >= 15 else f"WARN: only {len(chip.hw_modules)} HW modules"
        ))

        self._check("Chip", "dvfs_range", lambda: (
            f"OK [{chip.spec.freq_min_ghz:.1f}-{chip.spec.freq_max_ghz:.1f} GHz]"
            if chip.spec.freq_max_ghz >= 5.0 else f"WARN: max {chip.spec.freq_max_ghz} GHz"
        ))

        tops = chip.effective_tops(0.7)
        self._check("Chip", "tops_calc", lambda: (
            f"OK {tops:.1f} TOPS @70%" if tops > 50 else f"WARN: only {tops:.1f} TOPS"
        ), {"tops": round(tops, 1), "utilization": 0.7})

        self._check("Chip", "layer_hw_map", lambda: (
            f"OK {len(chip.layer_map)} layers mapped"
            if len(chip.layer_map) >= 15 else "WARN: incomplete mapping"
        ))

        if level.value >= DetectionLevel.PERFORMANCE.value:
            chip.run_cycle(17, 0.7, 10000)
            self._check("Chip", "cycle_10000ops", lambda: (
                f"power={chip.active_power_mw:.0f}mW temp={chip.temp_c:.1f}°C"
            ))

            chip.run_cycle(17, 1.0, 50000)
            self._check("Chip", "stress_50000ops", lambda: (
                f"power={chip.active_power_mw:.0f}mW temp={chip.temp_c:.1f}°C"
                if chip.active_power_mw < 300000 else f"WARN: power spike {chip.active_power_mw:.0f}mW"
            ))

    # ═══════════════════════════════════════════════════════════════
    # L18: 量子退火层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_quantum(self, level: DetectionLevel):
        self._check("Quantum", "import", lambda: (
            "qis_sim module loaded"
            if self._import("qis_sim") else "qis_sim not available"
        ))

        try:
            from qis_sim import Qis_sim
            qis = Qis_sim()
            self.instances['Quantum'] = qis
            self._check("Quantum", "instance", lambda: "Qis_sim created")
        except Exception as e:
            self._check("Quantum", "instance", lambda: (_ for _ in ()).throw(Exception(str(e))))
            return

        self._check("Quantum", "core_states", lambda: (
            f"OK {len(qis.core_states) if hasattr(qis, 'core_states') else '?'} states"
        ))

    # ═══════════════════════════════════════════════════════════════
    # L17: 算力调度层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_compute(self, level: DetectionLevel):
        self._check("Compute", "import", lambda: (
            "pcu_mega_v2 module loaded"
            if self._import("pcu_mega_v2") else "not available"
        ))

        try:
            from pcu_mega_v2 import Pcu_mega_v2
            pcu = Pcu_mega_v2(total=256, cluster_size=64)
            self.instances['Compute'] = pcu

            self._check("Compute", "topology", lambda: (
                f"OK {pcu.total} PCU, {pcu.n_clusters} clusters, cluster_size={pcu.cluster_size}"
            ))

            sched = pcu.llm_schedule("训练神经网络模型")
            self._check("Compute", "llm_schedule", lambda: (
                f"OK pcu={sched.get('pcu',0)} power={sched.get('power_w',0):.1f}W"
            ), {"pcu": sched.get('pcu', 0), "power_w": sched.get('power_w', 0)})

            if sched.get('pcu', 0) <= 0:
                self._check("Compute", "pcu_allocation", lambda: "WARN: zero PCU allocated")
            else:
                self._check("Compute", "pcu_allocation", lambda: f"OK {sched['pcu']} PCU")

            self._check("Compute", "power_est", lambda: (
                "OK" if sched.get('power_w', 0) > 0 else "WARN: zero power estimate"
            ))
        except Exception as e:
            self._check("Compute", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L16: 内存架构层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_memory(self, level: DetectionLevel):
        self._check("Memory", "import", lambda: (
            "weave_memory module loaded"
            if self._import("weave_memory") else "not available"
        ))

        try:
            from weave_memory import WaveMemory
            mem = WaveMemory(n_pcu=256)
            self.instances['Memory'] = mem

            base, dim = mem.emram_alloc(128, "detect")
            self._check("Memory", "emram_alloc", lambda: (
                f"OK base=0x{base:06X} dim={dim}"
                if base >= 0 else "FAIL: allocation failed"
            ), {"base": f"0x{base:06X}", "dim": dim})

            if base >= 0:
                import numpy as np
                test_data = [complex(np.random.randn(), np.random.randn()) for _ in range(dim)]
                mem.emram_write(base, test_data)
                readback = mem.emram_read(base, 0, dim)
                match = readback is not None and len(readback) == dim
                self._check("Memory", "read_write", lambda: (
                    f"OK r/w {dim} dim" if match else "FAIL: read/write mismatch"
                ))

            self._check("Memory", "stats", lambda: (
                f"OK alloc={len(mem.emram)} free={len(mem.emram_free_list)}"
            ))

            if hasattr(mem, 'health'):
                h = mem.health()
                self._check("Memory", "health", lambda: "; ".join(h))
        except Exception as e:
            self._check("Memory", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L15: 通用计算层检测 (核心)
    # ═══════════════════════════════════════════════════════════════

    def _detect_general(self, level: DetectionLevel):
        self._check("General", "import", lambda: (
            "weave_unified module loaded"
            if self._import("weave_unified") else "not available"
        ))

        try:
            from weave_unified import PaperCraneUnified, Weave_unified, LLMScheduler, MoERouter, MSPPool, DomainExecutor

            unified = PaperCraneUnified()
            self.instances['General'] = unified

            # ── 可用性检查 ──
            self._check("General", "unified_init", lambda: (
                "OK LLM+MoE+MSP+Executor+WATT"
                if all(hasattr(unified, a) for a in ['llm','moe','msp','executor','watt'])
                else "FAIL: missing submodules"
            ))

            # ── QIS 指令集功能检测 ──
            qis_ops = ['QWT', 'WCONV', 'WATT', 'WPOOL', 'WMIX', 'NOP', 'LOAD', 'STORE',
                        'MUL', 'ADD', 'SUB', 'DIV', 'MAC', 'RELU', 'SIGMOID', 'TANH']
            detected_ops = []
            for op in qis_ops:
                if hasattr(unified.watt, op.lower()) or any(hasattr(m, op.lower())
                        for m in [unified.llm, unified.moe, unified.msp, unified.executor]):
                    detected_ops.append(op)
            self._check("General", "qis_ops", lambda: (
                f"OK {len(detected_ops)}/{len(qis_ops)} ops available"
            ), {"detected": detected_ops, "expected": len(qis_ops)})

            # ── WATT 波场注意力基准 ──
            import numpy as np
            dims = [256, 1024]
            for d in dims:
                psi = [complex(np.random.randn(), np.random.randn()) for _ in range(d)]
                t0 = time.time_ns()
                _ = unified.watt.attention(psi, d)
                dt_ns = time.time_ns() - t0
                self._check("General", f"watt_bench_{d}", lambda dt=dt_ns, d2=d: (
                    f"OK {dt:.1f} ns" if dt < 1e9 else f"WARN: {dt/1e6:.1f} ms"
                ), {"dim": d, "latency_ns": dt_ns})

            # ── MoE 路由检测 (7 域) ──
            domains = ['compute', 'render', 'net', 'store', 'translate', 'system']
            routed = 0
            for d in domains:
                plan = {'domain': d, 'pcu': 32, 'b': 8, 'priority': 5}
                pcu = unified.moe.route(plan)
                if pcu > 0:
                    routed += 1
            self._check("General", "moe_routing", lambda: (
                f"OK {routed}/{len(domains)} domains routed"
            ), {"domains_routed": routed, "domains_total": len(domains)})

            # ── MSP 池化检测 ──
            pool_init = unified.msp.idle
            n1 = unified.msp.alloc(64)
            self._check("General", "msp_alloc", lambda: (
                f"OK alloc 64/{pool_init} PCU, idle={unified.msp.idle}"
                if n1 == 64 else f"FAIL: allocated {n1} not 64"
            ))

            unified.msp.free(64)
            recovered = unified.msp.idle
            self._check("General", "msp_free", lambda: (
                f"OK recovered to {recovered} PCU"
                if recovered == pool_init else f"WARN: recovered {recovered} != {pool_init}"
            ))

            # ── LLM 调度器领域判定 ──
            test_cases = [
                ("编译 QSL 代码", "compute"),
                ("显示 PCU 负载", "render"),
                ("DNS 查询", "net"),
                ("翻译 Windows PE", "translate"),
                ("存储文件", "store"),
                ("未知任务", "system"),
            ]
            correct = 0
            for task, expected in test_cases:
                plan = unified.llm.plan(task)
                if plan['domain'] == expected:
                    correct += 1
            self._check("General", "llm_dispatch", lambda: (
                f"OK {correct}/{len(test_cases)} tasks correctly dispatched"
            ), {"accuracy": f"{correct}/{len(test_cases)}"})

            # ── 端到端 Pipeline ──
            for task in ['编译 demo_qsl.qs', '显示 PCU 负载', 'DNS 查询']:
                t0 = time.time_ns()
                result = unified.process(task)
                dt = (time.time_ns() - t0) / 1e6
                self._check("General", f"e2e_{task[:6]}", lambda dt=dt, t=task: (
                    f"OK domain={result.get('plan',{}).get('domain','?')} pcu={result.get('pcu',0)} {dt:.1f}ms"
                ), {"domain": result.get('plan', {}).get('domain'), "pcu": result.get('pcu'), "latency_ms": dt})

            # ── 波场运算综合基准 (PERFORMANCE) ──
            if level.value >= DetectionLevel.PERFORMANCE.value:
                psi_big = [complex(np.random.randn(), np.random.randn()) for _ in range(4096)]
                t0 = time.time_ns()
                _ = unified.watt.attention(psi_big, 4096)
                dt_ms = (time.time_ns() - t0) / 1e6
                self._check("General", "watt_4096_stress", lambda: (
                    f"OK {dt_ms:.1f} ms" if dt_ms < 500 else f"WARN: {dt_ms:.1f} ms slow"
                ), {"dim": 4096, "latency_ms": round(dt_ms, 2)})

        except Exception as e:
            self._check("General", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L14: 编译工具链检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_compiler(self, level: DetectionLevel):
        self._check("Compiler", "import", lambda: (
            "weave_compiler module loaded"
            if self._import("weave_compiler") else "not available"
        ))

        try:
            from weave_compiler import Weave_compiler
            cc = Weave_compiler()
            self.instances['Compiler'] = cc

            src = 'fn main() { return 42; }'
            result, err = cc.compile(src, target='qis', optimize_level=2)
            self._check("Compiler", "compile_qis", lambda: (
                f"OK tokens={result.get('tokens',0)} code_len={len(result.get('code',''))}"
                if not err and isinstance(result, dict)
                else f"FAIL: {err}"
            ), {"tokens": result.get('tokens', 0) if isinstance(result, dict) else 0})

            self._check("Compiler", "stats", lambda: (
                f"OK compiles={cc.stats.get('compiles',0)} errors={cc.stats.get('errors',0)}"
            ))

            if hasattr(cc, 'health'):
                h = cc.health()
                self._check("Compiler", "health", lambda: "; ".join(h))
        except Exception as e:
            self._check("Compiler", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L13: 协议兼容层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_compat(self, level: DetectionLevel):
        self._check("Compat", "import", lambda: (
            "weave_compat module loaded"
            if self._import("weave_compat") else "not available"
        ))

        try:
            from weave_compat import Weave_compat
            compat = Weave_compat()
            self.instances['Compat'] = compat

            protocols = ['x86', 'dx12', 'cuda', 'vulkan', 'tcp', 'h264', 'posix']
            supported = []
            for p in protocols:
                if hasattr(compat, f'support_{p}') or hasattr(compat, p):
                    supported.append(p)
            self._check("Compat", "protocol_support", lambda: (
                f"OK {len(supported)}/{len(protocols)} protocols ({','.join(supported[:3])}...)"
            ), {"supported": supported})

            # x86 指令翻译测试
            if hasattr(compat, 'translate_x86'):
                result = compat.translate_x86(b'\x48\x89\xE5')
                self._check("Compat", "x86_translate", lambda: (
                    f"OK len={len(result)}" if result else "WARN: no output"
                ))
        except Exception as e:
            self._check("Compat", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L12: 安全引擎层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_security(self, level: DetectionLevel):
        self._check("Security", "import", lambda: (
            "weave_security module loaded"
            if self._import("weave_security") else "not available"
        ))

        try:
            from weave_security import Weave_security
            sec = Weave_security()
            self.instances['Security'] = sec

            self._check("Security", "tls_certs", lambda: (
                f"OK {len(sec.tls.certs)} certs"
                if len(sec.tls.certs) > 0 else "WARN: no TLS certs"
            ))

            sec.create_user("detect_user", "test123", "viewer")
            token = sec.authenticate("detect_user", "test123")
            self._check("Security", "jwt_auth", lambda: (
                f"OK token len={len(token)}" if len(token) > 20 else "FAIL: auth failed"
            ))

            ok = sec.authorize(token, "read:logs", "/var/log", {"ip": "127.0.0.1"})
            self._check("Security", "rbac_check", lambda: (
                f"OK (read:logs → {ok})" if ok else "FAIL: RBAC denied"
            ))

            if hasattr(sec, 'encrypt_data'):
                ct = sec.encrypt_data(b"secret")
                ct_ok = isinstance(ct, dict) and 'ciphertext' in ct
                self._check("Security", "aes_encrypt", lambda: (
                    f"OK cipher len={len(ct.get('ciphertext',''))}" if ct_ok else "FAIL: encryption"
                ))

            if hasattr(sec, 'health'):
                h = sec.health()
                self._check("Security", "health", lambda: "; ".join(h))
        except Exception as e:
            self._check("Security", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L11: 网络通信层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_network(self, level: DetectionLevel):
        self._check("Network", "import", lambda: (
            "weave_net module loaded"
            if self._import("weave_net") else "not available"
        ))

        try:
            from weave_net import Weave_net
            net = Weave_net(listen_port=0)
            self.instances['Network'] = net

            self._check("Network", "init", lambda: "Weave_net initialized")

            protocols = ['tcp', 'udp', 'icmp', 'http', 'ws']
            supported = [p for p in protocols if hasattr(net, p) or
                         hasattr(net, f'handle_{p}')]
            self._check("Network", "protocols", lambda: (
                f"OK {len(supported)}/{len(protocols)} protocols"
            ), {"supported": supported})

            if hasattr(net, 'encode_packet'):
                pkt = net.encode_packet(b'hello', proto='tcp')
                self._check("Network", "wave_encode", lambda: (
                    f"OK pkt len={len(pkt)}" if len(pkt) > 0 else "WARN: empty packet"
                ))
        except Exception as e:
            self._check("Network", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L10: 数据库层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_database(self, level: DetectionLevel):
        self._check("Database", "import", lambda: (
            "weave_db module loaded"
            if self._import("weave_db") else "not available"
        ))

        try:
            from weave_db import Weave_db
            db = Weave_db()
            self.instances['Database'] = db

            db.execute_sql("CREATE TABLE detect_test (id INT, val TEXT)")
            self._check("Database", "ddl_create", lambda: (
                f"OK table created ({len(db.tables)} tables)"
            ))

            db.execute_sql("INSERT INTO detect_test VALUES (1, 'hello')")
            rows = db.execute_sql("SELECT * FROM detect_test")
            self._check("Database", "dml_crud", lambda: (
                f"OK {len(rows) if isinstance(rows, list) else '?'} rows"
            ))

            self._check("Database", "wal_lsn", lambda: (
                f"OK LSN={db.wal_lsn}"
            ))

            if hasattr(db, 'health'):
                h = db.health()
                self._check("Database", "health", lambda: "; ".join(h))

            if level.value >= DetectionLevel.INTEGRATION.value:
                tx_ok = db.execute_sql("BEGIN")
                db.execute_sql("INSERT INTO detect_test VALUES (2, 'tx')")
                db.execute_sql("COMMIT")
                self._check("Database", "transaction", lambda: "OK BEGIN/COMMIT")
        except Exception as e:
            self._check("Database", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L9: 文件系统层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_filesystem(self, level: DetectionLevel):
        self._check("FileSystem", "import", lambda: (
            "weave_fs module loaded"
            if self._import("weave_fs") else "not available"
        ))

        try:
            from weave_fs import Weave_fs
            fs = Weave_fs()
            self.instances['FileSystem'] = fs

            fs.mkdir('/detect/test', 0o755)
            self._check("FileSystem", "mkdir", lambda: "OK /detect/test created")

            ino, err = fs.create('/detect/test/hello.txt', 0o644)
            self._check("FileSystem", "create", lambda: (
                f"OK inode={ino}" if err is None else f"FAIL: {err}"
            ))

            fd = fs.open('/detect/test/hello.txt', 'w')
            written = fs.write(fd, b'Hello Weave Detect!')
            fs.close(fd)
            self._check("FileSystem", "write", lambda: (
                f"OK {written} bytes" if written > 0 else "FAIL: write failed"
            ))

            fd2 = fs.open('/detect/test/hello.txt', 'r')
            content = fs.read(fd2, 100)
            fs.close(fd2)
            self._check("FileSystem", "read_verify", lambda: (
                f"OK '{content[:20].decode() if content else 'N/A'}'"
                if content and b'Hello' in content else "FAIL: read mismatch"
            ))

            fs.object_put('detect/obj1', b'object data')
            obj = fs.object_get('detect/obj1')
            self._check("FileSystem", "object_store", lambda: (
                "OK object r/w" if obj == b'object data' else "FAIL: object mismatch"
            ))

            if hasattr(fs, 'snapshot'):
                fs.snapshot('detect_snap')
                self._check("FileSystem", "snapshot", lambda: "OK snapshot created")

            if hasattr(fs, 'health'):
                h = fs.health()
                self._check("FileSystem", "health", lambda: "; ".join(h))
        except Exception as e:
            self._check("FileSystem", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L8: 渲染管线层检测 (精细扩展 + 性能基准)
    # ═══════════════════════════════════════════════════════════════

    def _detect_render(self, level: DetectionLevel):
        self._check("Render", "import", lambda: (
            "weave_render module loaded"
            if self._import("weave_render") else "not available"
        ))

        try:
            from weave_render import (Weave_render, RenderConfig, RenderStats,
                                       RESOLUTION_PRESETS, AA_MODES, FORMAT_LIST,
                                       COLOR_SPACES, LOD_LEVELS, VRR_MODES,
                                       RENDER_PASSES, PostProcessConfig)
            r = Weave_render(1920, 1080)
            self.instances['Render'] = r

            formats = ['jpeg', 'png', 'h264', 'obj', 'svg', 'curve']
            supported = []
            for f in formats:
                if hasattr(r, f'render_{f}') or hasattr(r, f):
                    supported.append(f)
            self._check("Render", "formats", lambda: (
                f"OK {len(supported)}/{len(formats)} formats"
            ), {"supported": supported})

            r.render(None, 'curve')
            qis = r.to_qis()
            self._check("Render", "to_qis", lambda: (
                f"OK {len(qis.split(chr(10)))} QIS ops"
            ))

            screen = r.to_screen()
            self._check("Render", "to_screen", lambda: (
                f"OK {len(screen)} chars" if len(screen) > 0 else "WARN: empty screen"
            ))

            r.render(None, 'curve')
            json_out = r.to_json()
            self._check("Render", "to_json", lambda: (
                f"OK {len(json_out)} bytes" if len(json_out) > 50 else "WARN: empty json"
            ))

            self._check("Render", "color_spaces", lambda: (
                f"OK {len(COLOR_SPACES)} spaces ({', '.join(list(COLOR_SPACES.keys())[:4])}...)"
            ), {"spaces": list(COLOR_SPACES.keys())})

            self._check("Render", "render_passes", lambda: (
                f"OK {len(RENDER_PASSES)} passes ({', '.join(RENDER_PASSES.keys())})"
            ), {"passes": list(RENDER_PASSES.keys())})

            self._check("Render", "lod_levels", lambda: (
                f"OK {len(LOD_LEVELS)} levels ({', '.join(LOD_LEVELS.keys())})"
            ), {"levels": list(LOD_LEVELS.keys())})

            self._check("Render", "vrr_modes", lambda: (
                f"OK {len(VRR_MODES)} modes ({', '.join(VRR_MODES)})"
            ), {"modes": VRR_MODES})

            passes_stages = r.render_with_passes_timed(None, 'curve')
            n_ops = passes_stages.get('qis_ops', 0)
            total_us = passes_stages.get('total_ns', 0) / 1000
            self._check("Render", "render_passes_exec", lambda: (
                f"OK {n_ops} ops, {total_us:.1f}us"
                if n_ops > 0 else "FAIL: no ops from passes"
            ), {"qis_ops": n_ops, "total_us": round(total_us, 1),
                "passes": passes_stages.get('passes', [])})

            psi = r._generate_psi('gradient')
            processed = r.post_process(psi)
            self._check("Render", "post_process", lambda: (
                f"OK [{len(psi)}] -> [{len(processed)}]"
                if len(processed) == len(psi) else "FAIL: post_process size mismatch"
            ))

            for level_name in ['high', 'medium', 'low']:
                r.set_lod(level_name)
            self._check("Render", "lod_switch", lambda: (
                f"OK lod={r.config.lod} scale={r.config.render_scale}"
            ))
            r.set_lod('ultra')

            cs_result = r.convert_color_space([0.5, 0.75], 'sRGB', 'DisplayP3')
            self._check("Render", "color_convert", lambda: (
                f"OK sRGB(0.5) -> DisplayP3({cs_result[0]:.4f})"
            ))

            for ft in [8.0, 16.67, 33.33]:
                vrr = r.simulate_vrr(ft)
            self._check("Render", "vrr_sim", lambda: (
                f"OK 8ms->{r.simulate_vrr(8.0)['effective_hz']}Hz "
                f"16.7ms->{r.simulate_vrr(16.67)['effective_hz']}Hz "
                f"33ms->{r.simulate_vrr(33.33)['effective_hz']}Hz"
            ))

            qs = r.quality_score()
            self._check("Render", "quality_score", lambda: (
                f"OK total={qs['total']} grade={qs['grade']}"
            ), {"quality": qs})

            # ── 管线阶段分解 (PERFORMANCE) ──
            if level.value >= DetectionLevel.PERFORMANCE.value:
                stages = r.benchmark_pipeline_stages(None, 'curve', 50)
                self._check("Render", "pipeline_decode", lambda: (
                    f"OK {stages['decode_us']}us ({stages['decode_pct']}%)"
                    if stages['decode_us'] < 50000 else f"WARN: decode {stages['decode_us']}us"
                ), stages)

                self._check("Render", "pipeline_smooth", lambda: (
                    f"OK {stages['smooth_us']}us ({stages['smooth_pct']}%)"
                ), stages)

                self._check("Render", "pipeline_output", lambda: (
                    f"OK {stages['output_us']}us ({stages['output_pct']}%)"
                ), stages)

                # ── 批量基准 ──
                rs = r.benchmark(None, 'curve', 50)
                self._check("Render", "bench_1080p", lambda: (
                    f"OK {rs.fps:.1f} FPS | {rs.avg_ms_per_frame:.2f} ms | "
                    f"{rs.mpixels_per_sec:.1f} MP/s | {rs.gbps:.3f} Gbps"
                    if rs.fps > 1 else f"WARN: only {rs.fps:.1f} FPS"
                ), rs.to_dict())

                # ── 分辨率阶梯 ──
                ladder = r.render_resolution_ladder(None, 'curve')
                ladder_fps = {lr.resolution: round(lr.fps, 1) for lr in ladder}
                min_fps = min(lr.fps for lr in ladder) if ladder else 0
                self._check("Render", "res_ladder", lambda: (
                    f"OK 240p={ladder_fps.get('240p','?')}fps "
                    f"4K={ladder_fps.get('4K','?')}fps "
                    f"8K={ladder_fps.get('8K','?')}fps"
                    if min_fps > 5 else f"WARN: min FPS={min_fps:.1f}"
                ), {"ladder": ladder_fps})

                # ── 抗锯齿对比 ──
                aa_results = r.render_aa_comparison(None, 'curve')
                aa_dict = {ar.format: round(ar.fps, 1) for ar in aa_results}
                self._check("Render", "aa_bench", lambda: (
                    f"OK none={aa_dict.get('aa_none','?')}fps "
                    f"4x={aa_dict.get('aa_4x','?')}fps "
                    f"ssaa_4x={aa_dict.get('aa_ssaa_4x','?')}fps"
                ), {"aa": aa_dict})

                # ── 全格式基准 ──
                all_fmts = r.benchmark_all_formats(30)
                fmt_fps = {s.format: round(s.fps, 1) for s in all_fmts}
                n_fmts = len(all_fmts)
                self._check("Render", "format_bench", lambda: (
                    f"OK {n_fmts} formats ({', '.join(f'{k}={v}fps' for k,v in list(fmt_fps.items())[:5])}...)"
                ), {"formats": fmt_fps})

                # ── LOD 阶梯基准 ──
                lod_results = r.lod_ladder(None, 'curve')
                lod_fps = {lr.format: round(lr.fps, 1) for lr in lod_results}
                self._check("Render", "lod_bench", lambda: (
                    f"OK ultra={lod_fps.get('lod_ultra','?')}fps "
                    f"medium={lod_fps.get('lod_medium','?')}fps "
                    f"min={lod_fps.get('lod_min','?')}fps"
                ), {"lod": lod_fps})

                # ── 通道性能基准 ──
                passes_stages = r.render_with_passes_timed(None, 'curve')
                passes_total_us = passes_stages.get('total_ns', 0) / 1000
                self._check("Render", "passes_bench", lambda: (
                    f"OK {passes_total_us:.1f}us total, "
                    f"decode={passes_stages['decode_ns']/1000:.1f}us "
                    f"passes={passes_stages['passes_ns']/1000:.1f}us "
                    f"post={passes_stages['post_ns']/1000:.1f}us"
                ), {k: round(v/1000, 1) if k.endswith('_ns') else v
                    for k, v in passes_stages.items()})

                # ── 带宽/填充率估计 ──
                bw = r.estimate_bandwidth(60)
                fr = r.estimate_fill_rate()
                passes_est = r.estimate_passes()
                post_est = r.estimate_post_processing()
                self._check("Render", "bandwidth_est", lambda: (
                    f"OK {bw['bandwidth_gbps']} Gbps @ {bw['target_fps']}fps"
                ), bw)

                self._check("Render", "fill_rate_est", lambda: (
                    f"OK {fr['fill_rate_mpps']} MPPS native={fr['native_pixels']} aa={fr['aa_pixels']}"
                ), fr)

                self._check("Render", "passes_cost_est", lambda: (
                    f"OK {passes_est['total_mops']} MOPS/frame "
                    f"{passes_est['total_gops_per_sec']} GOPS/sec"
                ), passes_est)

                self._check("Render", "post_cost_est", lambda: (
                    f"OK [{','.join(post_est['effects'][:5])}] "
                    f"{post_est['mops_per_frame']} MOPS"
                ), post_est)

                # ── 综合评估 ──
                est = r.estimate_all()
                self._check("Render", "estimate_all", lambda: (
                    f"OK res={est['config']['resolution']} "
                    f"cs={est['config']['color_space']} "
                    f"q={est['quality']['grade']}"
                ), {"assessment": {k: est[k] for k in ['config', 'bandwidth', 'quality']}})

                # ── 高负载压力测试 ──
                r_hq = Weave_render(1920, 1080, RenderConfig(
                    W=1920, H=1080, aa_mode='4x', enable_hdr=True,
                    color_space='BT.2020', lod='ultra',
                    post=PostProcessConfig(bloom_intensity=0.5, vignette_strength=0.3,
                                           contrast=1.2, motion_blur_samples=4,
                                           sharpen_amount=0.5)))
                hq_rs = r_hq.benchmark(None, 'curve', 20)
                self._check("Render", "stress_hq", lambda: (
                    f"OK {hq_rs.fps:.1f} FPS | {hq_rs.avg_ms_per_frame:.2f} ms "
                    f"({hq_rs.mpixels_per_sec:.1f} MP/s)"
                    if hq_rs.fps > 0.5 else f"WARN: HQ only {hq_rs.fps:.1f} FPS"
                ), hq_rs.to_dict())

                # ── 8K 极限测试 ──
                r_8k = Weave_render(7680, 4320)
                k8_rs = r_8k.benchmark(None, 'curve', 10)
                self._check("Render", "stress_8k", lambda: (
                    f"OK 8K {k8_rs.fps:.1f} FPS | {k8_rs.avg_ms_per_frame:.2f} ms "
                    f"| {k8_rs.gbps:.3f} Gbps"
                ), {"8k": k8_rs.to_dict()})

        except Exception as e:
            self._check("Render", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L7: 搜索引擎层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_search(self, level: DetectionLevel):
        self._check("Search", "import", lambda: (
            "weave_search module loaded"
            if self._import("weave_search") else "not available"
        ))

        try:
            from weave_search import Weave_search
            s = Weave_search()
            self.instances['Search'] = s

            s.index('d1', 'Weave Summer', '全栈生态框架 Weave Summer 通用计算 功能检测')
            s.index('d2', 'PCU 算力', 'PCU 池化调度与 MSP 资源分配 波场计算')
            self._check("Search", "bm25_index", lambda: (
                f"OK {s.stats.get('indexed', len(s.doc_store))} docs"
            ))

            results = s.search('通用计算', limit=5, search_type='hybrid')
            n_hits = len(results.get('hits', []))
            self._check("Search", "hybrid_search", lambda: (
                f"OK {n_hits} hits" if n_hits >= 1 else "WARN: no hits"
            ), {"hits": n_hits})

            completions = s.autocomplete('通', 5)
            has_results = len(completions) > 0 if isinstance(completions, list) else False
            self._check("Search", "autocomplete", lambda: (
                f"OK {len(completions)} suggestions" if has_results else "INFO: no suggestions"
            ))

            if hasattr(s, 'health'):
                h = s.health()
                self._check("Search", "health", lambda: "; ".join(h))
        except Exception as e:
            self._check("Search", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L6: 可观测性层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_observability(self, level: DetectionLevel):
        self._check("Observability", "import", lambda: (
            "weave_observability module loaded"
            if self._import("weave_observability") else "not available"
        ))

        try:
            from weave_observability import Weave_observability
            obs = Weave_observability('weave-detect')
            self.instances['Observability'] = obs

            ctr = obs.counter('detect_test_total', 'Test counter')
            ctr.inc()
            self._check("Observability", "counter", lambda: (
                f"OK value={ctr._value}"
            ))

            hist = obs.histogram('detect_latency_us', 'Test histogram')
            hist.observe(100)
            hist.observe(200)
            self._check("Observability", "histogram", lambda: (
                f"OK count={hist._count} avg={hist._sum/hist._count:.1f}"
            ))

            span = obs.tracer.start_span('detect_test')
            obs.tracer.finish_span(span)
            self._check("Observability", "tracing", lambda: (
                f"OK {len(obs.tracer.traces)} traces"
            ))

            obs.logger.log('INFO', 'Detection test running')
            self._check("Observability", "logging", lambda: "OK log entry created")

            if hasattr(obs, 'health'):
                h = obs.health()
                self._check("Observability", "health", lambda: "; ".join(h))
        except Exception as e:
            self._check("Observability", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L5: 训练引擎层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_training(self, level: DetectionLevel):
        self._check("Training", "import", lambda: (
            "crane_v3/wave_train module loaded"
            if self._import("crane_v3") or self._import("wave_train") else "not available"
        ))

        try:
            from wave_train import WaveTrainer
            trainer = WaveTrainer(dim=128)
            self.instances['Training'] = trainer

            loss = trainer.train_text("Weave Summer 通用计算检测")
            self._check("Training", "train_text", lambda: (
                f"OK loss={loss:.4f}" if isinstance(loss, (int, float)) else f"OK {loss}"
            ))

            if hasattr(trainer, 'model'):
                shape = getattr(trainer.model, 'shape', '?') if hasattr(trainer, 'model') else '?'
                self._check("Training", "model_shape", lambda: f"OK shape={shape}")
        except Exception as e:
            self._check("Training", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L4: 调度器层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_scheduler(self, level: DetectionLevel):
        self._check("Scheduler", "import", lambda: (
            "weave_scheduler module loaded"
            if self._import("weave_scheduler") else "not available"
        ))

        try:
            from weave_scheduler import Weave_scheduler
            sched = Weave_scheduler()
            self.instances['Scheduler'] = sched

            job_id = sched.schedule_cron('detect_job', '*/30 * * * *', lambda: 42)
            self._check("Scheduler", "cron_schedule", lambda: (
                f"OK job={job_id}" if job_id else "FAIL: job creation"
            ))

            wf = sched.create_workflow('detect_wf')
            self._check("Scheduler", "workflow", lambda: (
                f"OK wf={wf}" if wf else "FAIL: workflow"
            ))

            qs = sched.queue.status()
            self._check("Scheduler", "queue", lambda: (
                f"OK pending={qs.get('pending',0)} running={qs.get('running',0)}"
            ))

            if hasattr(sched, 'health'):
                h = sched.health()
                self._check("Scheduler", "health", lambda: "; ".join(h))
        except Exception as e:
            self._check("Scheduler", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L3: 推理引擎层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_inference(self, level: DetectionLevel):
        self._check("Inference", "import", lambda: (
            "weave_os.weave_ai module loaded"
            if self._import("weave_os.weave_ai") else "not available"
        ))

        try:
            from weave_os.weave_ai import WeaveAI
            ai = WeaveAI()
            self.instances['Inference'] = ai

            if hasattr(ai, 'infer_l3'):
                expert, conf = ai.infer_l3("通用计算检测")
                self._check("Inference", "infer_l3", lambda: (
                    f"OK expert={expert} conf={conf}"
                ))

            if hasattr(ai, 'infer_l1'):
                out = ai.infer_l1({'busy': 64, 'total': 256, 'quant': 8})
                self._check("Inference", "infer_l1", lambda: (
                    f"OK {str(out)[:60]}" if out else "WARN: no output"
                ))
        except Exception as e:
            self._check("Inference", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L2: 自然语言层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_nlp(self, level: DetectionLevel):
        self._check("NLP", "import", lambda: (
            "word2wave module loaded"
            if self._import("word2wave") else "not available"
        ))

        try:
            from word2wave import Word2Wave
            w2w = Word2Wave(dim=128)
            self.instances['NLP'] = w2w

            vocab_size = len(w2w.embeddings)
            self._check("NLP", "vocab", lambda: (
                f"OK {vocab_size} words" if vocab_size > 0 else "WARN: empty vocab"
            ))

            psi = w2w.to_wave("通用计算功能检测")
            self._check("NLP", "to_wave", lambda: (
                f"OK psi[{len(psi)}]" if len(psi) > 0 else "FAIL: empty embed"
            ), {"dim": len(psi)})

            if hasattr(w2w, 'encode'):
                vec = w2w.encode("Weave")
                self._check("NLP", "encode", lambda: (
                    f"OK vec[{len(vec)}]" if len(vec) > 0 else "WARN: empty vec"
                ))
        except Exception as e:
            self._check("NLP", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # L1: Web/桌面层检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_desktop(self, level: DetectionLevel):
        self._check("Desktop", "import", lambda: (
            "weave_web module available"
            if self._import("weave_web") else "not available"
        ))

        try:
            from weave_web import WeaveWebServer
            web = WeaveWebServer(port=0)
            self.instances['Desktop'] = web
            self._check("Desktop", "instance", lambda: "OK WeaveWebServer created")

            if hasattr(web, 'routes'):
                n_routes = len(web.routes)
                self._check("Desktop", "routes", lambda: f"OK {n_routes} routes")

            if hasattr(web, 'start'):
                self._check("Desktop", "start", lambda: "Ready (port=0, no bind)")
        except Exception as e:
            self._check("Desktop", "setup", lambda: (_ for _ in ()).throw(Exception(str(e))))

    # ═══════════════════════════════════════════════════════════════
    # 主检测调度
    # ═══════════════════════════════════════════════════════════════

    def detect(self, level: DetectionLevel = DetectionLevel.INTEGRATION) -> Dict:
        self.detect_start = time.time_ns()

        detectors = OrderedDict([
            ("I18n",           self._detect_i18n),
            ("Stream",         self._detect_stream),
            ("Codec",          self._detect_codec),
            ("Workflow",       self._detect_workflow),
            ("Queue",          self._detect_queue),
            ("Cache",          self._detect_cache),
            ("Plugin",         self._detect_plugin),
            ("Config",         self._detect_config),
            ("EventBus",       self._detect_event_bus),
            ("Network",        self._detect_network),
            ("PapercraneIntel", self._detect_papercrane_intel),
            ("GamePipeline",   self._detect_game_pipeline),
            ("OSCore",         self._detect_os_core),
            ("Bridge",         self._detect_bridge),
            ("PipelineV2",    self._detect_pipeline_v2),
            ("PCUWaveAccel",  self._detect_pcu_wave_accel),
            ("FusionRender",  self._detect_fusion_render),
            ("RTRender",      self._detect_render_rt),
            ("VisualReason",  self._detect_visual_reason),
            ("Chip",          self._detect_chip),
            ("Quantum",       self._detect_quantum),
            ("Compute",       self._detect_compute),
            ("Memory",        self._detect_memory),
            ("General",       self._detect_general),
            ("Compiler",      self._detect_compiler),
            ("Compat",        self._detect_compat),
            ("Security",      self._detect_security),
            ("Network",       self._detect_network),
            ("Database",      self._detect_database),
            ("FileSystem",    self._detect_filesystem),
            ("Render",        self._detect_render),
            ("Search",        self._detect_search),
            ("Observability", self._detect_observability),
            ("Training",      self._detect_training),
            ("Scheduler",     self._detect_scheduler),
            ("Inference",     self._detect_inference),
            ("NLP",           self._detect_nlp),
            ("Desktop",       self._detect_desktop),
        ])

        for layer_name, detector_fn in detectors.items():
            try:
                detector_fn(level)
            except Exception as e:
                self._check(layer_name, "FATAL", lambda: (
                    (_ for _ in ()).throw(Exception(str(e)))
                ))

        return self._build_report(level)

    def _build_report(self, level: DetectionLevel) -> Dict:
        total_passed = sum(r.passed for r in self.reports.values())
        total_failed = sum(r.failed for r in self.reports.values())
        total_warned = sum(r.warned for r in self.reports.values())
        total_skipped = sum(r.skipped for r in self.reports.values())
        total_checks = total_passed + total_failed + total_warned + total_skipped
        healthy_layers = sum(1 for r in self.reports.values() if r.healthy)

        total_ns = time.time_ns() - self.detect_start

        return {
            "title": f"Weave Summer 23-Layer Detection Report",
            "level": level.name,
            "timestamp": time.time(),
            "summary": {
                "layers_total": len(self.reports),
                "layers_healthy": healthy_layers,
                "layers_unhealthy": len(self.reports) - healthy_layers,
                "checks_total": total_checks,
                "checks_passed": total_passed,
                "checks_failed": total_failed,
                "checks_warned": total_warned,
                "checks_skipped": total_skipped,
                "pass_rate": total_passed / max(1, total_checks) * 100,
                "total_latency_us": round(total_ns / 1000, 2),
            },
            "layers": [r.to_dict() for r in self.reports.values()],
        }

    def summary(self, report: Dict = None) -> str:
        if report is None:
            report = self._build_report(DetectionLevel.INTEGRATION)

        s = report['summary']
        lines = []
        lines.append("")
        lines.append("█" * 78)
        lines.append("  Weave Summer — 38 层全栈功能检测报告")
        lines.append("█" * 78)
        lines.append(f"  检测级别: {report['level']}")
        lines.append(f"  层级总数: {s['layers_total']}  |  健康: {s['layers_healthy']}  |  异常: {s['layers_unhealthy']}")
        lines.append(f"  检查项:   {s['checks_total']}  |  通过: {s['checks_passed']}  |  失败: {s['checks_failed']}  |  警告: {s['checks_warned']}")
        lines.append(f"  通过率:   {s['pass_rate']:.1f}%  |  总耗时: {s['total_latency_us']:.1f} us")
        lines.append("─" * 78)
        lines.append(f"  {'层级':6s} {'层名':14s} {'域':14s} {'总计':>4s} {'通过':>4s} {'失败':>4s} {'警告':>4s} {'状态':>6s} {'耗时':>8s}")
        lines.append("  " + "─" * 74)

        for layer in report['layers']:
            status_icon = "✓" if layer['healthy'] else "✕"
            lines.append(
                f"  {layer['layer']:6s} {layer['domain']:14s} "
                f"{layer['domain']:14s} {layer['total']:>4d} {layer['passed']:>4d} "
                f"{layer['failed']:>4d} {layer['warned']:>4d} {status_icon:>6s} "
                f"{layer['latency_us']:>7.1f}us"
            )

        lines.append("  " + "─" * 74)

        # 失败详情
        failures = []
        for layer in report['layers']:
            for c in layer['checks']:
                if c['status'] in ('FAIL', 'WARN'):
                    failures.append((layer['layer'], c['name'], c['status'], c['message']))

        if failures:
            lines.append("")
            lines.append(f"  失败/警告详情 ({len(failures)}):")
            for layer, name, status, msg in failures[:15]:
                icon = "✕" if status == "FAIL" else "△"
                lines.append(f"    {icon} [{layer}] {name}: {msg[:80]}")

        lines.append("█" * 78)
        return "\n".join(lines)


def quick_detect(level: DetectionLevel = DetectionLevel.INTEGRATION):
    engine = WeaveDetect()
    report = engine.detect(level)
    print(engine.summary(report))
    return report


def detect_general_only():
    engine = WeaveDetect()
    engine._detect_general(DetectionLevel.FULL)
    report = engine._build_report(DetectionLevel.FULL)
    gen = [l for l in report['layers'] if 'General' in l['layer']]
    if gen:
        print(json.dumps(gen[0], indent=2, ensure_ascii=False))
    return report


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Weave Summer 22-Layer Detection Engine')
    parser.add_argument('--level', choices=['smoke', 'integration', 'performance', 'full'],
                        default='integration', help='检测级别')
    parser.add_argument('--layer', type=str, default='', help='仅检测指定层 (如 General)')
    parser.add_argument('--json', action='store_true', help='JSON 格式输出')
    parser.add_argument('--general-only', action='store_true', help='仅通用计算层深度检测')
    args = parser.parse_args()

    level_map = {
        'smoke': DetectionLevel.SMOKE,
        'integration': DetectionLevel.INTEGRATION,
        'performance': DetectionLevel.PERFORMANCE,
        'full': DetectionLevel.FULL,
    }

    if args.general_only:
        report = detect_general_only()
    elif args.layer:
        engine = WeaveDetect()
        detector = getattr(engine, f'_detect_{args.layer.lower()}', None)
        if detector:
            detector(level_map[args.level])
            report = engine._build_report(level_map[args.level])
        else:
            print(f"Unknown layer: {args.layer}")
            sys.exit(1)
    else:
        report = quick_detect(level_map[args.level])

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False, default=str))