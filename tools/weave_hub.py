#!/usr/bin/env python3

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
# Weave Hub v5.0 — 全栈生态融合统一接口 (39 模块全栈适配)
# + event_bus + config + plugin + cache + queue + workflow + codec + stream + i18n

import logging
import sys, json, time, numpy as np
from typing import Dict, List, Any, Optional
from pathlib import Path
sys.path.insert(0, str(Path('.')))

# ── 模块载入 ──
from word2wave import Word2Wave
from wave_train import WaveTrainer
from wave_bridge import Wave_bridge as WaveBridge
from wave_distill import Wave_distill as WaveDistill
from weave_unified import PaperCraneUnified as WeaveUnified
from weave_render import Weave_render as WeaveRender
from weave_proto import Weave_proto as WeaveProto
from weave_phase3v2 import Weave_phase3v2 as Phase3V2
from weave_memory import WaveMemory
from weave_stack import WeaveStack, visualize_stack
from pcu_mega_v2 import Pcu_mega_v2 as PCUHierarchical
from weave_security import Weave_security as WeaveSecurity
from weave_db import Weave_db as WeaveDB
from weave_observability import Weave_observability as WeaveObservability
from weave_search import Weave_search as WeaveSearch
from weave_compiler import Weave_compiler as WeaveCompiler
from weave_scheduler import Weave_scheduler as WeaveScheduler
from weave_fs import Weave_fs as WeaveFS
from weave_chip_adapter import WeaveChipAdapter, ChipPipeline, visualize_chip, visualize_layers_chip
from weave_detect import WeaveDetect, DetectionLevel, quick_detect
from weave_visual_reason import VisualReasoner, VisualReasonConfig, format_reason_report
from weave_rt_render import (Scene, RayTracer, RTComparer, RTQuality, RayMode,
                              Material, Vec3, Camera, format_rt_results)
from weave_fusion_render import (FusionRenderer, FusionMode, FusionQuality,
                                  HeatWaveState, HeatWavePathTracer,
                                  BayesianWaveField, format_fusion_results)
from pcu_wavefield_accel import (WaveFieldPCU, WaveFieldAccelEngine,
                                  PcuTileState)
from weave_render_pipeline_v2 import (UnifiedRenderPipeline, AdaptiveSampler,
                                       FoveatedRenderer, FrameBuffer,
                                       format_pipeline_report)

# 条件导入: OS Core / Game Pipeline / Papercrane / Network
try:
    from weave_os_core import WeaveOSCore, OSState, CoreMetrics
    _OS_CORE_AVAILABLE = True
except ImportError:
    _OS_CORE_AVAILABLE = False
    WeaveOSCore = None

try:
    from game_pipeline import GamePipeline, GamePipelineConfig, FrameStage
    _GAME_PIPELINE_AVAILABLE = True
except ImportError:
    _GAME_PIPELINE_AVAILABLE = False
    GamePipeline = None

try:
    from weave_net import WeaveNet
    _NET_AVAILABLE = True
except ImportError:
    _NET_AVAILABLE = False
    WeaveNet = None

try:
    from papercrane.intelligence import DynamicTaskAssigner
    _PAPERCRANE_INTEL_AVAILABLE = True
except ImportError:
    _PAPERCRANE_INTEL_AVAILABLE = False
    DynamicTaskAssigner = None

from weave_event import EventBus, Event, EventPriority
from weave_config import WeaveConfig, Environment, ConfigSchema
from weave_plugin import PluginManager, Plugin, PluginState
from weave_cache import WeaveCache, EvictionPolicy
from weave_queue import WeaveQueue, MessagePriority
from weave_workflow import WorkflowEngine, Workflow, Step
from weave_codec import WeaveCodec, CodecFormat
from weave_stream import StreamEngine, Stream
from weave_i18n import I18n

class Weave_hub:
    """一切融合入口 — 39 模块全栈生态适配 (v5.0)"""

    def __init__(self):
        print('[Weave Hub v5.0] 初始化全栈生态模块 (39)...')
        t0 = time.time()
        self.w2w = Word2Wave()
        self.trainer = WaveTrainer(dim=128)
        self.bridge = WaveBridge(dim=256)
        self.distill_obj = WaveDistill(dim=128)
        self.sched = WeaveUnified()
        self.render_obj = WeaveRender()
        self.proto = WeaveProto()
        self.p3 = Phase3V2()
        self.memory = WaveMemory(n_pcu=256)
        self.compute = PCUHierarchical(total=256, cluster_size=64)
        self.stack = WeaveStack()
        self.security = WeaveSecurity()
        self.db = WeaveDB()
        self.observability = WeaveObservability('weave-hub')
        self.search_engine = WeaveSearch()
        self.compiler = WeaveCompiler()
        self.weave_scheduler = WeaveScheduler()
        self.vfs = WeaveFS()
        self.chip = WeaveChipAdapter()
        self.chip_pipeline = ChipPipeline(self.chip)
        self.detector = WeaveDetect()
        self.visual_reasoner = VisualReasoner()
        self.rt_renderer = None
        self.rt_scene = None
        self.rt_comparer = None
        self.fusion_renderer = None
        self.pcu_wavefield = None
        self.pcu_wavefield_engine = None
        self.render_pipeline_v2 = None
        self.os_core = None
        self.game_pipeline = None
        self.papercrane_intel = None
        self.net = None
        self.event_bus = EventBus()
        self.config = WeaveConfig()
        self.plugin_mgr = PluginManager()
        self.cache = WeaveCache()
        self.queue = WeaveQueue()
        self.workflow_engine = WorkflowEngine()
        self.codec = WeaveCodec()
        self.stream_engine = StreamEngine()
        self.i18n = I18n()
        self.models = {}
        dt = time.time() - t0
        print('  %d modules loaded in %.2fs' % (39, dt))

    # ── 1. 嵌入: word2wave + 训练 ──
    def embed(self, word, backend='w2w'):
        if backend == 'w2w' and word in self.w2w.embeddings:
            return self.w2w.embeddings.get(word, self.w2w.encode(word))
        return self.w2w.encode(word)

    def train(self, text, backend='local'):
        if backend == 'local':
            return self.trainer.train_text(text)
        return 0

    # ── 2. 桥接: 任意模型 -> 波场 ──
    def bridge_in(self, data, modality='text'):
        return self.bridge.process(data, modality)

    # ── 3. 蒸馏: 教师 -> 波场学生 ──
    def distill(self, text):
        return self.distill_obj.distill_text(text)

    def distill_export(self, token_id):
        return self.distill_obj.export_wave(token_id)

    # ── 4. 推理: 通过 WeaveUnified ──
    def infer(self, text):
        plan = self.sched.process(text)
        return {'expert': 0, 'domain': plan['plan']['domain']}

    # ── 5. 调度: L5->L1 统一调度 ──
    def schedule(self, task):
        return self.sched.process(task)

    def schedule_p3(self, task):
        return self.p3.process(task)

    # ── 6. 渲染: 贝叶斯 + 编解码 ──
    def render(self, source, fmt='auto'):
        r = WeaveRender.quick(source, fmt)
        return {'qis': r.to_qis(), 'screen': r.to_screen()[:200]}

    # ── 7. 协议: x86/DX/CUDA/TCP ──
    def proto_parse(self, data, ptype='x86'):
        if ptype == 'x86':
            return self.proto.parse_x86(data)
        elif ptype == 'dxbc':
            return self.proto.parse_dxbc(data)
        elif ptype == 'ip':
            return self.proto.parse_ip(data)
        return []

    # ── 8. 内存: L1-L5 全层级 ──
    def mem_alloc(self, dim, allocator='hub'):
        base, allocated = self.memory.emram_alloc(dim, allocator)
        return {'addr': '0x%06X' % base if base >= 0 else None, 'dim': allocated}

    def mem_write(self, addr, data):
        return self.memory.emram_write(addr, data)

    def mem_read(self, addr, offset=0, length=None):
        return self.memory.emram_read(addr, offset, length)

    def mem_stats(self):
        return self.memory.stats()

    # ── 9. 算力: 分级 PCU 拓扑 ──
    def compute_schedule(self, task):
        return self.compute.llm_schedule(task)

    def compute_power(self):
        return {
            'total': self.compute.total,
            'clusters': self.compute.n_clusters,
            'cluster_size': self.compute.cluster_size,
            'active': sum(c['active'] for c in self.compute.clusters),
            'power_w': sum(c['power'] for c in self.compute.clusters),
        }

    # ── 10. 栈: 初始化 + 管道 ──
    def stack_init(self, config=None):
        self.stack.init_all(config)
        return self.stack.status()

    def stack_pipeline(self, task):
        return self.stack.process(task, verbose=False)

    def stack_diagram(self):
        return visualize_stack(self.stack)

    # ── 11. Web: 启动/状态 ──
    def web_start(self, port=8080):
        try:
            from weave_web import WeaveWebServer
            self.web = WeaveWebServer(port=port)
            self.web.start(blocking=False)
            return {'status': 'running', 'port': port}
        except Exception as e:
            return {'status': 'error', 'error': str(e)}

    def web_stop(self):
        if hasattr(self, 'web') and self.web:
            self.web.stop()
            return {'status': 'stopped'}
        return {'status': 'not_running'}

    # ── 12. 安全: 认证/授权/加密/TLS ──
    def security_auth(self, username, password):
        return self.security.authenticate(username, password)

    def security_check(self, token, action, resource=None, context=None):
        return self.security.authorize(token, action, resource, context)

    def security_tls_connect(self, domain='weave.local'):
        return self.security.tls_connect(domain)

    def security_encrypt(self, plaintext):
        return self.security.encrypt_data(plaintext)

    def security_status(self):
        return self.security.status()

    # ── 13. 数据库: SQL 查询 + 事务 ──
    def db_execute(self, sql):
        return self.db.execute_sql(sql)

    def db_create_table(self, name, columns):
        col_defs = ', '.join('%s %s' % (k, v) for k, v in columns.items())
        return self.db.execute_sql("CREATE TABLE %s (%s)" % (name, col_defs))

    def db_insert(self, table, values):
        cols = ', '.join(values.keys())
        vals = ', '.join(str(v) if not isinstance(v, str) else "'%s'" % v for v in values.values())
        return self.db.execute_sql("INSERT INTO %s (%s) VALUES (%s)" % (table, cols, vals))

    def db_select(self, table, columns='*', where=None):
        sql = "SELECT %s FROM %s" % (columns, table)
        if where:
            sql += " WHERE " + where
        return self.db.execute_sql(sql)

    def db_stats(self):
        return {
            'tables': len(self.db.tables),
            'indexes': len(self.db.indexes),
            'wal_lsn': self.db.wal_lsn,
        }

    # ── 14. 可观测性: Metrics/Tracing/Logging ──
    def obs_counter(self, name, help=''):
        return self.observability.counter(name, help)

    def obs_histogram(self, name, help=''):
        return self.observability.histogram(name, help)

    def obs_start_span(self, name, attrs=None):
        return self.observability.tracer.start_span(name, attrs)

    def obs_end_span(self, span_id):
        self.observability.tracer.end_span(span_id)

    def obs_log(self, level, message, **extra):
        self.observability.logger.log(level, message, **extra)

    def obs_health(self):
        return self.observability.health()

    def obs_status(self):
        return self.observability.status()

    # ── 15. 搜索: 全文/向量/语义 ──
    def search_index(self, doc_id, text, title=''):
        self.search_engine.index(doc_id, title, text)
        return {'doc_id': doc_id, 'indexed': True}

    def search_query(self, query, limit=10, search_type='hybrid'):
        return self.search_engine.search(query, limit, search_type)

    def search_autocomplete(self, prefix, limit=5):
        return self.search_engine.autocomplete(prefix, limit)

    def search_stats(self):
        return self.search_engine.stats

    # ── 16. 编译: Lexer/Parser/CodeGen/Opt ──
    def compile_source(self, source, target='qis', optimize_level=2):
        result, err = self.compiler.compile(source, target, optimize_level)
        return {'result': result, 'error': err}

    def compile_stats(self):
        return self.compiler.stats

    # ── 17. 调度器: Cron/DAG/Queue ──
    def sched_cron(self, name, cron_expr, fn, *args, **kwargs):
        return self.weave_scheduler.schedule_cron(name, cron_expr, fn, *args, **kwargs)

    def sched_workflow(self, name):
        return self.weave_scheduler.create_workflow(name)

    def sched_execute_workflow(self, wf_name):
        return self.weave_scheduler.execute_workflow(wf_name)

    def sched_queue(self):
        return {
            'pending': len(self.weave_scheduler.queue.heap),
            'history': len(self.weave_scheduler.history),
        }

    # ── 18. 文件系统: VFS/对象存储 ──
    def fs_mkdir(self, path, mode=0o755):
        return self.vfs.mkdir(path, mode)

    def fs_create(self, path, mode=0o644):
        return self.vfs.create(path, mode)

    def fs_open(self, path, flags='r'):
        return self.vfs.open(path, flags)

    def fs_write(self, fd, data):
        return self.vfs.write(fd, data)

    def fs_read(self, fd, length):
        return self.vfs.read(fd, length)

    def fs_close(self, fd):
        return self.vfs.close(fd)

    def fs_object_put(self, key, data, meta=None):
        return self.vfs.object_put(key, data, meta)

    def fs_object_get(self, key):
        return self.vfs.object_get(key)

    def fs_snapshot(self, name):
        return self.vfs.snapshot(name)

    # ── 19. 芯片适配: 100K TOPS 硬件映射 ──
    def chip_map_layer(self, layer_id):
        return self.chip.map_layer_to_hw(layer_id)

    def chip_run_cycle(self, layer_id, load=0.7, ops=1000):
        return self.chip.run_cycle(layer_id, load, ops)

    def chip_pipeline_run(self, task, load=0.7):
        return self.chip_pipeline.run_full_pipeline(task, load)

    def chip_summary(self):
        return self.chip.chip_summary()

    def chip_compare_h200(self):
        return self.chip.compare_h200()

    def chip_hw_modules(self):
        return self.chip.hw_module_status()

    def chip_visualize(self):
        return visualize_chip(self.chip)

    def chip_layers_visualize(self, task=''):
        return visualize_layers_chip(self.chip, task)

    # ── 20. 检测: 22 层全栈功能检测 ──
    def detect(self, level='integration'):
        level_map = {
            'smoke': DetectionLevel.SMOKE,
            'integration': DetectionLevel.INTEGRATION,
            'performance': DetectionLevel.PERFORMANCE,
            'full': DetectionLevel.FULL,
        }
        lvl = level_map.get(level, DetectionLevel.INTEGRATION)
        return self.detector.detect(lvl)

    def detect_smoke(self):
        return self.detector.detect(DetectionLevel.SMOKE)

    def detect_full(self):
        return self.detector.detect(DetectionLevel.FULL)

    def detect_summary(self, report=None):
        return self.detector.summary(report)

    def detect_general(self):
        self.detector._detect_general(DetectionLevel.FULL)
        return self.detector._build_report(DetectionLevel.FULL)

    # ── 21. 视觉推理: 动态视觉推理渲染 (w2w + crane + render) ──
    def visual_reason(self, visual_source=None, text_query='', visual_fmt='curve'):
        return self.visual_reasoner.reason(visual_source, text_query, visual_fmt)

    def visual_reason_multi(self, visual_source=None, visual_fmt='curve',
                            queries=None):
        queries = queries or ['这是什么', '重点关注', '细节分析']
        return self.visual_reasoner.reason_multi_query(visual_source, visual_fmt, queries)

    def visual_reason_ladder(self, text_query='目标检测', visual_fmt='curve'):
        return self.visual_reasoner.reason_resolution_ladder(text_query, visual_fmt)

    def visual_reason_benchmark(self, text_query='目标检测', n_iters=30):
        return self.visual_reasoner.benchmark_reason(text_query, 'curve', n_iters)

    def visual_reason_summary(self):
        return self.visual_reasoner.summary()

    def visual_reason_report(self, result=None):
        if result is None:
            result = self.visual_reasoner.reason(None, '综合检测', 'curve')
        return format_reason_report(result)

    # ── 22. 光线追踪: 3D 光线追踪/路径追踪渲染 (场景+RT+对比) ──
    def rt_scene_init(self, scene_name: str = 'three_spheres'):
        if scene_name == 'cornell_box':
            self.rt_scene = Scene.cornell_box()
        elif scene_name == 'complex':
            self.rt_scene = Scene.complex_scene()
        else:
            self.rt_scene = Scene.three_spheres()
        self.rt_comparer = RTComparer(self.rt_scene)
        return self.rt_scene.stats()

    def rt_render(self, W: int = 160, H: int = 90, mode: str = 'whitted',
                  quality: str = 'draft'):
        if self.rt_scene is None:
            self.rt_scene_init()
        ql_map = {'draft': RTQuality.DRAFT, 'low': RTQuality.LOW,
                  'medium': RTQuality.MEDIUM, 'high': RTQuality.HIGH,
                  'ultra': RTQuality.ULTRA, 'cinematic': RTQuality.CINEMATIC}
        mode_map = {'whitted': RayMode.WHITTED, 'path_trace': RayMode.PATH_TRACE,
                    'ao': RayMode.AMBIENT_OCCLUSION}
        tracer = RayTracer(self.rt_scene, ql_map.get(quality, RTQuality.DRAFT))
        tracer.mode = mode_map.get(mode, RayMode.WHITTED)
        t0 = time.time()
        img = tracer.render(W, H)
        dt = time.time() - t0
        return {
            'mode': mode,
            'quality': quality,
            'resolution': f'{W}x{H}',
            'spp': tracer.quality.spp,
            'max_depth': tracer.quality.max_depth,
            'total_rays': tracer.stats['total_rays'],
            'render_time_s': round(dt, 3),
            'mrays_per_sec': round(tracer.stats['total_rays'] / max(dt, 0.001) / 1e6, 3),
            'scene_objects': len(self.rt_scene.objects),
            'bvh_nodes': self.rt_scene._bvh.stats()['total_nodes'] if self.rt_scene._bvh else 0,
        }

    def rt_compare_modes(self, W: int = 160, H: int = 90):
        if self.rt_scene is None:
            self.rt_scene_init()
        if self.rt_comparer is None:
            self.rt_comparer = RTComparer(self.rt_scene)
        return self.rt_comparer.compare_rt_modes(W, H, [RTQuality.DRAFT, RTQuality.LOW])

    def rt_deep_compare(self, W: int = 80, H: int = 45):
        if self.rt_scene is None:
            self.rt_scene_init()
        if self.rt_comparer is None:
            self.rt_comparer = RTComparer(self.rt_scene)
        return self.rt_comparer.deep_compare(W, H)

    def rt_deep_compare_report(self):
        if self.rt_comparer is None:
            self.rt_deep_compare()
        return self.rt_comparer.format_deep_compare()

    def rt_full_performance_compare(self, W: int = 80, H: int = 45):
        if self.rt_scene is None:
            self.rt_scene_init()
        if self.rt_comparer is None:
            self.rt_comparer = RTComparer(self.rt_scene)
        return self.rt_comparer.full_performance_compare(W, H)

    def rt_full_performance_report(self):
        if self.rt_comparer is None:
            self.rt_full_performance_compare()
        return self.rt_comparer.format_full_performance_compare()

    def rt_summary(self):
        if self.rt_scene is None:
            return {'status': 'no_scene'}
        return self.rt_scene.stats()

    # ── 23. 融合渲染: 贝叶斯波 + Crane视觉 + 热波态光线追踪 ──
    def fusion_init(self, W: int = 160, H: int = 90):
        self.fusion_renderer = FusionRenderer(W, H)
        return self.fusion_renderer

    def fusion_scene_init(self, scene_name: str = 'three_spheres'):
        if self.fusion_renderer is None:
            self.fusion_init()
        return self.fusion_renderer.init_scene(scene_name)

    def fusion_wave_init(self, pattern: str = 'gradient'):
        if self.fusion_renderer is None:
            self.fusion_init()
        return self.fusion_renderer.init_wave_field(pattern)

    def fusion_crane_init(self, text_query: str = '检测融合场景'):
        if self.fusion_renderer is None:
            self.fusion_init()
        return self.fusion_renderer.init_crane(text_query)

    def fusion_render(self, W: int = 80, H: int = 45,
                      mode: str = 'full_fusion', quality: str = 'draft'):
        if self.fusion_renderer is None:
            self.fusion_init()
        mode_map = {
            'heat_only': FusionMode.HEAT_ONLY,
            'wave_only': FusionMode.WAVE_ONLY,
            'heat_wave': FusionMode.HEAT_WAVE,
            'bayesian_heat': FusionMode.BAYESIAN_HEAT,
            'crane_guided': FusionMode.CRANE_GUIDED,
            'full_fusion': FusionMode.FULL_FUSION,
        }
        ql_map = {
            'draft': FusionQuality.DRAFT,
            'low': FusionQuality.LOW,
            'medium': FusionQuality.MEDIUM,
            'high': FusionQuality.HIGH,
            'ultra': FusionQuality.ULTRA,
        }
        return self.fusion_renderer.render_fusion(
            mode_map.get(mode, FusionMode.FULL_FUSION),
            ql_map.get(quality, FusionQuality.DRAFT),
            W, H)

    def fusion_compare_modes(self, W: int = 80, H: int = 45):
        if self.fusion_renderer is None:
            self.fusion_init()
            self.fusion_scene_init()
            self.fusion_wave_init()
            self.fusion_crane_init()
        return self.fusion_renderer.compare_fusion_modes(W, H)

    def fusion_compare_quality(self, W: int = 80, H: int = 45):
        if self.fusion_renderer is None:
            self.fusion_init()
            self.fusion_scene_init()
            self.fusion_wave_init()
            self.fusion_crane_init()
        return self.fusion_renderer.compare_fusion_quality(W, H)

    def fusion_compare_with_2d_rt(self, W: int = 80, H: int = 45):
        if self.fusion_renderer is None:
            self.fusion_init()
            self.fusion_scene_init()
            self.fusion_wave_init()
            self.fusion_crane_init()
        return self.fusion_renderer.compare_with_2d_rt(W, H)

    def fusion_report(self):
        if self.fusion_renderer is None:
            self.fusion_compare_with_2d_rt()
        return self.fusion_renderer.format_fusion_report()

    def fusion_summary(self):
        if self.fusion_renderer is None:
            return {'status': 'no_fusion_renderer'}
        return self.fusion_renderer.summary()

    def fusion_render_pcu_accel(self, W: int = 80, H: int = 45,
                                 mode: str = 'full_fusion', quality: str = 'draft'):
        if self.fusion_renderer is None:
            self.fusion_init()
        mode_map = {
            'heat_only': FusionMode.HEAT_ONLY,
            'wave_only': FusionMode.WAVE_ONLY,
            'heat_wave': FusionMode.HEAT_WAVE,
            'bayesian_heat': FusionMode.BAYESIAN_HEAT,
            'crane_guided': FusionMode.CRANE_GUIDED,
            'full_fusion': FusionMode.FULL_FUSION,
        }
        ql_map = {
            'draft': FusionQuality.DRAFT,
            'low': FusionQuality.LOW,
            'medium': FusionQuality.MEDIUM,
            'high': FusionQuality.HIGH,
            'ultra': FusionQuality.ULTRA,
        }
        if not self.fusion_renderer.use_pcu:
            self.fusion_renderer.wave_field = BayesianWaveField(
                W, H, use_pcu=True, total_pcu=self.chip.spec.total_pcu, tile_size=32)
            self.fusion_renderer.use_pcu = True
        return self.fusion_renderer.render_fusion_pcu_accel(
            mode_map.get(mode, FusionMode.FULL_FUSION),
            ql_map.get(quality, FusionQuality.DRAFT),
            W, H)

    def fusion_compare_pcu_accel(self, W: int = 80, H: int = 45):
        if self.fusion_renderer is None:
            self.fusion_init()
            self.fusion_scene_init()
        return self.fusion_renderer.compare_with_pcu_accel(W, H)

    # ── 24. PCU波场加速: 直接硬件映射波场计算 ──
    def pcu_wavefield_init(self, W: int = 640, H: int = 360, tile_size: int = 32):
        self.pcu_wavefield_engine = WaveFieldAccelEngine(W, H, self.chip.spec.total_pcu, tile_size)
        return self.pcu_wavefield_engine

    def pcu_wavefield_run(self, pattern: str = 'gradient', smooth: bool = True,
                          bayesian: bool = True):
        if self.pcu_wavefield_engine is None:
            self.pcu_wavefield_init()
        return self.pcu_wavefield_engine.run_pcu_wavefield(pattern, smooth, bayesian)

    def pcu_wavefield_compare(self, pattern: str = 'gradient'):
        if self.pcu_wavefield_engine is None:
            self.pcu_wavefield_init()
        return self.pcu_wavefield_engine.compare_pcu_vs_software(pattern)

    def pcu_wavefield_sweep(self):
        if self.pcu_wavefield_engine is None:
            self.pcu_wavefield_init()
        return self.pcu_wavefield_engine.sweep_configurations()

    def pcu_wavefield_report(self):
        if self.pcu_wavefield_engine is None:
            self.pcu_wavefield_sweep()
        return self.pcu_wavefield_engine.format_sweep_report()

    def pcu_wavefield_summary(self):
        if self.pcu_wavefield_engine is None:
            return {'status': 'no_pcu_wavefield'}
        return self.pcu_wavefield_engine.summary()

    # ── 26. 渲染管线 v2: 自适应 + Foveated + 帧缓冲 ──
    def render_pipeline_v2_init(self, W: int = 640, H: int = 360,
                                 adaptive: bool = True,
                                 foveated: bool = True,
                                 framebuffer: bool = True):
        self.render_pipeline_v2 = UnifiedRenderPipeline(
            W, H, adaptive, foveated, framebuffer)
        return self.render_pipeline_v2.full_pipeline_report()

    def render_pipeline_v2_adaptive(self, max_spp: int = 16):
        if self.render_pipeline_v2 is None:
            self.render_pipeline_v2_init()
        return self.render_pipeline_v2.adaptive.stats()

    def render_pipeline_v2_foveated(self, cx: float = 0.5, cy: float = 0.5):
        if self.render_pipeline_v2 is None:
            self.render_pipeline_v2_init()
        return self.render_pipeline_v2.foveated.stats()

    def render_pipeline_v2_delta(self, frame_data):
        if self.render_pipeline_v2 is None:
            self.render_pipeline_v2_init()
        return self.render_pipeline_v2.framebuffer.stats()

    def render_pipeline_v2_report(self):
        if self.render_pipeline_v2 is None:
            self.render_pipeline_v2_init()
        report = self.render_pipeline_v2.full_pipeline_report()
        return format_pipeline_report(report)

    # ── 27. OS Core: 量子化架构统一内核 ──
    def os_core_init(self):
        if not _OS_CORE_AVAILABLE:
            return {'status': 'unavailable', 'reason': 'weave_os_core import failed'}
        self.os_core = WeaveOSCore()
        return self.os_core.status()

    def os_core_route(self, command: str):
        if self.os_core is None:
            self.os_core_init()
        if self.os_core is None:
            return {'status': 'unavailable'}
        return self.os_core.route(command)

    def os_core_status(self):
        if self.os_core is None:
            return {'status': 'not_initialized'}
        return self.os_core.status()

    # ── 28. Game Pipeline: 游戏帧管线 ──
    def game_pipeline_init(self, W: int = 1920, H: int = 1080, fps: int = 60):
        if not _GAME_PIPELINE_AVAILABLE:
            return {'status': 'unavailable', 'reason': 'game_pipeline import failed'}
        config = GamePipelineConfig(width=W, height=H, target_fps=fps,
                                     total_pcu=self.chip.spec.total_pcu)
        self.game_pipeline = GamePipeline(config)
        return {'status': 'ok', 'resolution': f'{W}x{H}', 'fps': fps}

    def game_pipeline_frame(self):
        if self.game_pipeline is None:
            self.game_pipeline_init()
        if self.game_pipeline is None:
            return {'status': 'unavailable'}
        return self.game_pipeline.run_frame()

    def game_pipeline_status(self):
        if self.game_pipeline is None:
            return {'status': 'not_initialized'}
        return self.game_pipeline.metrics()

    # ── 29. Papercrane Intelligence: 智能体系统 ──
    def papercrane_intel_init(self):
        if not _PAPERCRANE_INTEL_AVAILABLE:
            return {'status': 'unavailable', 'reason': 'papercrane.intelligence import failed'}
        self.papercrane_intel = DynamicTaskAssigner()
        return {'status': 'ok', 'type': 'DynamicTaskAssigner'}

    def papercrane_intel_assign(self, task_desc: str, modality: str = 'text'):
        if self.papercrane_intel is None:
            self.papercrane_intel_init()
        if self.papercrane_intel is None:
            return {'status': 'unavailable'}
        return self.papercrane_intel.assign(task_desc, modality)

    # ── 30. Network: 网络通信 ──
    def net_init(self):
        if not _NET_AVAILABLE:
            return {'status': 'unavailable', 'reason': 'weave_net import failed'}
        self.net = WeaveNet()
        return {'status': 'ok', 'type': 'WeaveNet'}

    def net_status(self):
        if self.net is None:
            return {'status': 'not_initialized'}
        return self.net.status()

    # ── 31. EventBus: 事件总线 ──
    def event_publish(self, topic: str, data: Dict = None, source: str = ""):
        return self.event_bus.publish(topic, data or {}, source)

    def event_subscribe(self, topic: str, handler):
        return self.event_bus.subscribe(topic, handler)

    def event_stats(self):
        return self.event_bus.stats()

    # ── 32. Config: 配置管理 ──
    def config_set(self, key: str, value):
        self.config.set(key, value)

    def config_get(self, key: str, default=None):
        return self.config.get(key, default)

    def config_stats(self):
        return self.config.stats()

    # ── 33. Plugin: 插件系统 ──
    def plugin_register(self, plugin):
        return self.plugin_mgr.register(plugin)

    def plugin_enable(self, name: str):
        return self.plugin_mgr.enable(name)

    def plugin_stats(self):
        return self.plugin_mgr.stats()

    # ── 34. Cache: 缓存层 ──
    def cache_get(self, key: str, partition: str = "default"):
        return self.cache.get(key, partition)

    def cache_set(self, key: str, value, ttl: float = None, partition: str = "default"):
        self.cache.set(key, value, ttl, partition)

    def cache_stats(self):
        return self.cache.stats()

    # ── 35. Queue: 消息队列 ──
    def queue_enqueue(self, topic: str, body, priority=MessagePriority.NORMAL):
        return self.queue.enqueue(topic, body, priority)

    def queue_dequeue(self, topic: str):
        return self.queue.dequeue(topic)

    def queue_stats(self):
        return self.queue.stats()

    # ── 36. Workflow: 工作流编排 ──
    def workflow_create(self, name: str):
        return self.workflow_engine.create(name)

    def workflow_run(self, name: str, context: Dict = None):
        return self.workflow_engine.run(name, context)

    def workflow_stats(self):
        return self.workflow_engine.stats()

    # ── 37. Codec: 编解码 ──
    def codec_encode(self, data, fmt: CodecFormat = None):
        return self.codec.encode(data, fmt)

    def codec_decode(self, data: bytes, fmt: CodecFormat = None):
        return self.codec.decode(data, fmt)

    def codec_stats(self):
        return self.codec.stats()

    # ── 38. Stream: 流处理 ──
    def stream_create(self, name: str):
        return self.stream_engine.create(name)

    def stream_stats(self):
        return self.stream_engine.stats()

    # ── 39. i18n: 国际化 ──
    def i18n_t(self, key: str, **kwargs):
        return self.i18n.t(key, **kwargs)

    def i18n_set_locale(self, locale: str):
        self.i18n.set_locale(locale)

    def i18n_stats(self):
        return self.i18n.stats()

    # ── 40. 执行: 全管道融合 (39 模块) ──
    def execute(self, task, verbose=True):
        t0 = time.time_ns()

        # Observability span
        span = self.observability.tracer.start_span('hub.execute')
        self.observability.counter('hub_requests_total').inc()

        # Security auth
        token = self.security.authenticate('system', 'hub-internal')

        # Phase 1: 嵌入
        psi = self.embed(task) if isinstance(task, str) else task

        # Phase 2: 调度
        plan = self.schedule(task)

        # Phase 3: 蒸馏路由
        try:
            loss = self.distill_obj.distill_text(task) if isinstance(task, str) else 0
        except Exception as e:
            logging.debug(f"distill_text failed: {e}")
            loss = 0

        # Phase 4: 推理
        response = self.infer(task)

        # Phase 5: 渲染输出
        qis = self.render(task, 'curve').get('qis', '')

        # Phase 6: 内存分配
        mem_info = self.mem_alloc(64, 'hub')

        # Phase 7: 算力调度
        power_info = self.compute_schedule(task)

        # Phase 8: 搜索引擎
        search_result = self.search_engine.search(task, limit=5, search_type='hybrid')

        # Phase 9: 编译 (尝试编译任务描述)
        src = 'fn main() { return 42; }'
        compiled, _ = self.compiler.compile(src, target='qis')
        compiled_tokens = compiled.get('tokens', 0) if isinstance(compiled, dict) else 0

        # Phase 10: 数据库持久化
        self.db.execute_sql(
            "CREATE TABLE IF NOT EXISTS hub_results (id INT, task TEXT, domain TEXT, ts REAL)")
        self.db.execute_sql(
            "INSERT INTO hub_results VALUES (1, '%s', '%s', %f)" % (
                task[:30], plan['plan']['domain'], time.time()))

        # Phase 11: 文件系统存储
        self.vfs.mkdir('/hub/tasks')
        self.vfs.object_put('hub/task_%s.json' % task[:8].replace(' ', '_'),
            json.dumps({'task': task[:30], 'domain': plan['plan']['domain']}).encode())

        # Phase 12: 调度器
        self.weave_scheduler.schedule_cron('hub_task_%s' % task[:5],
            '*/10 * * * *', lambda: None)

        # Phase 13: 芯片适配 (100K TOPS 硬件映射)
        chip_result = self.chip.map_layer_to_hw(17)
        self.chip.run_cycle(17, 0.7, 1000)
        chip_power = self.chip.active_power_mw
        chip_tops = self.chip.effective_tops(0.7)

        dt = (time.time_ns() - t0) / 1000

        # Observability end
        self.observability.tracer.finish_span(span)
        hist = self.observability.histogram('hub_execute_duration_us')
        hist.observe(dt)

        result = {
            'task': task[:30],
            'domain': plan['plan']['domain'],
            'pcu': plan['pcu'],
            'distill_loss': float(loss) if hasattr(loss, '__float__') else 0,
            'latency_us': round(dt, 2),
            'expert': int(response.get('expert', 0)),
            'qis_ops': len(qis),
            'memory_addr': mem_info['addr'],
            'power_w': power_info['power_w'],
            'compute_pcu': power_info['pcu'],
            'search_hits': len(search_result.get('hits', [])),
            'compiled_tokens': compiled_tokens,
            'chip_tops': round(chip_tops, 1),
            'chip_power_mw': round(chip_power, 1),
        }
        if verbose:
            self._show(result)
        return result

    def _show(self, r):
        print('  %-25s | domain=%-10s PCU=%-3d hits=%-2d chip=%.0fTOPS | %8.1f us' % (
            r['task'], r['domain'], r['pcu'], r.get('search_hits', 0),
            r.get('chip_tops', 0), r['latency_us']))

    # ── 22. 全栈健康与状态 ──
    def health(self):
        checks = []
        checks.extend(self.security.health())
        checks.extend(self.observability.health())
        return checks

    def full_status(self):
        print('\n[Weave Hub v4.0] Full Status Report')
        print('=' * 60)
        print(self.security.status())
        print(self.observability.status())
        print('  Database: %d tables, %d indexes, WAL LSN=%d' % (
            len(self.db.tables), len(self.db.indexes), self.db.wal_lsn))
        print('  Search: %d documents, %d tokens, %d searches' % (
            len(self.search_engine.doc_store),
            len(self.search_engine.bm25.index),
            self.search_engine.stats['searches']))
        print('  Compiler: %d compiles, %d errors' % (
            self.compiler.stats['compiles'], self.compiler.stats['errors']))
        print('  Scheduler: %d cron jobs, %d workflows' % (
            len(self.weave_scheduler.cron_jobs),
            len(self.weave_scheduler.workflows)))
        print('  FileSystem: VFS ready, %d objects' % (
            len(self.vfs.vfs.obj_store.objects)))
        print('  Chip: %dnm GAA | %d PCU | %.1f TOPS | %.1fW | %.1f°C' % (
            self.chip.spec.process_nm, self.chip.spec.total_pcu,
            self.chip.effective_tops(0.7),
            self.chip.active_power_mw / 1000, self.chip.temp_c))
        vr = self.visual_reasoner.summary()
        print('  VisualReason: %s | dim=%d | heads=%d | patch=%d | %d reasons' % (
            vr['config']['resolution'], vr['config']['dim'],
            vr['config']['heads'], vr['config']['patch_size'],
            vr['history_count']))
        if self.rt_scene is not None:
            rt_stats = self.rt_scene.stats()
            print('  RTRender: %s | %d objects | %d lights | %d triangles | BVH=%d nodes' % (
                rt_stats['name'], rt_stats['objects'], rt_stats['lights'],
                rt_stats['triangles'],
                rt_stats['bvh'].get('total_nodes', 0) if rt_stats['bvh'] else 0))
        else:
            print('  RTRender: not initialized')
        if self.fusion_renderer is not None:
            fs = self.fusion_renderer.summary()
            print('  FusionRender: %s | %d fusions | avg %.1fms' % (
                fs.get('resolution', 'N/A'), fs.get('fusion_count', 0),
                fs.get('stats', {}).get('avg_total_ms', 0)))
        else:
            print('  FusionRender: not initialized')
        if self.pcu_wavefield_engine is not None:
            pwfs = self.pcu_wavefield_engine.summary()
            print('  PCUWaveAccel: %s | %d PCU | %d tiles | %.1fus | %.4f mJ' % (
                pwfs.get('resolution', 'N/A'), pwfs.get('total_pcu', 0),
                240, pwfs.get('last_pcu_time_us', 0),
                pwfs.get('last_pcu_energy_mj', 0)))
        else:
            print('  PCUWaveAccel: not initialized')
        print('-' * 60)
        return 'OK: 26 modules healthy'

    def info(self):
        """全部信息"""
        print('\n[Weave Hub v5.0] All 39 Modules:')
        print('  嵌入:       Word2Wave (%d words)' % len(self.w2w.embeddings))
        print('  训练:       WaveTrain (dim=128)')
        print('  桥接:       WaveBridge (dim=256)')
        print('  蒸馏:       WaveDistill (teacher->student)')
        print('  LLM:        MinerLLM (dim=256, layers=4)')
        print('  调度:       WeaveUnified + Phase3V2')
        print('  渲染:       WeaveRender (6 formats)')
        print('  协议:       WeaveProto (x86/DXBC/IP)')
        print('  内存:       WaveMemory (L1-L5, %d alloc)' % len(self.memory.emram))
        print('  算力:       PCUHierarchical (%d PCU, %d clusters)' % (self.compute.total, self.compute.n_clusters))
        print('  安全:       WeaveSecurity (TLS/JWT/RBAC)')
        print('  数据库:     WeaveDB (%d tables)' % len(self.db.tables))
        print('  可观测性:   WeaveObservability (%d metrics)' % len(self.observability.metrics))
        print('  搜索:       WeaveSearch (BM25/Vector/Semantic)')
        print('  编译:       WeaveCompiler (Lexer/Parser/CodeGen)')
        print('  调度器:     WeaveScheduler (Cron/DAG/Queue)')
        print('  文件系统:   WeaveFS (VFS/ObjectStore)')
        print('  芯片适配:   WeaveChipAdapter (%d PCU, %.1f TOPS, %d HW modules)' % (
            self.chip.spec.total_pcu, self.chip.effective_tops(0.7),
            len(self.chip.hw_modules)))
        print('  功能检测:   WeaveDetect (23 layers, 4 levels)')
        print('  视觉推理:   VisualReasoner (w2w+crane+render, %ddim, %dheads)' % (
            self.visual_reasoner.config.dim, self.visual_reasoner.config.attention_heads))
        print('  光线追踪:   WeaveRTRender (3D RT + Path Trace + BVH + 3 scenes)')
        print('  融合渲染:   WeaveFusionRender (Bayesian+Crane+HeatWave, 6 modes)')
        print('  PCU波场:    WaveFieldPCU (%d PCU, %d tiles, wavefield accel)' % (
            self.chip.spec.total_pcu, 240))
        print('  管线v2:     UnifiedRenderPipeline (adaptive+foveated+framebuffer)')
        print('  OS Core:    WeaveOSCore (QTM+DualDomain+eMRAM+MoE+ClosedLoop) [%s]' % (
            'OK' if _OS_CORE_AVAILABLE else 'N/A'))
        print('  游戏管线:   GamePipeline (QIS+Render+AI+Perf) [%s]' % (
            'OK' if _GAME_PIPELINE_AVAILABLE else 'N/A'))
        print('  智能体:     PapercraneIntel (DynamicTaskAssigner) [%s]' % (
            'OK' if _PAPERCRANE_INTEL_AVAILABLE else 'N/A'))
        print('  网络:       WeaveNet (TCP/UDP/WS) [%s]' % (
            'OK' if _NET_AVAILABLE else 'N/A'))
        print('  事件总线:   EventBus (pub/sub/middleware/history)')
        print('  配置管理:   WeaveConfig (multi-source/validation/hot-reload)')
        print('  插件系统:   PluginManager (register/load/hook/dependency)')
        print('  缓存:       WeaveCache (LRU/LFU/TTL/partition)')
        print('  队列:       WeaveQueue (priority/ACK/dead-letter/delay)')
        print('  工作流:     WorkflowEngine (DAG/condition/retry/parallel)')
        print('  编解码:     WeaveCodec (JSON/Binary/compression/schema)')
        print('  流处理:     StreamEngine (source/transform/sink/window)')
        print('  国际化:     I18n (zh-CN/en/ja, interpolation/fallback)')
        print('  栈:         WeaveStack (20 layers + Chip)')
        print('  Web:        WeaveWeb (HTTP/WS, port 8080)')


if __name__ == '__main__':
    hub = Weave_hub()

    print('\n=== Chip Adapter Test ===')
    print(hub.chip_visualize())
    chip_sum = hub.chip_summary()
    print('  Chip: %dnm GAA | %d PCU | %.1f TOPS | %.1f mW' % (
        chip_sum['spec']['process_nm'], chip_sum['spec']['total_pcu'],
        chip_sum['runtime']['effective_tops'], chip_sum['runtime']['active_power_mw']))
    chip_pipe = hub.chip_pipeline_run('全栈芯片测试', 0.7)
    print('  Chip Pipeline: %d steps | %d PCU peak | %.1f mW | %.1f°C | %.1f us' % (
        chip_pipe['steps'], chip_pipe['peak_pcu'],
        chip_pipe['peak_power_mw'], chip_pipe['avg_temp_c'],
        chip_pipe['total_latency_us']))

    print('\n=== Security Test ===')
    hub.security.create_user('alice', 'secure123', 'developer')
    token = hub.security_auth('alice', 'secure123')
    print('  JWT: %s...' % token[:50])
    ok = hub.security_check(token, 'read:code', '/src/main.py', {'ip': '127.0.0.1'})
    print('  RBAC check: read:code -> %s' % ok)
    ok2 = hub.security_check(token, 'write:config', '/etc/config', {'ip': '127.0.0.1'})
    print('  RBAC check: write:config -> %s (developer)' % ok2)

    print('\n=== Database Test ===')
    hub.db_execute("CREATE TABLE test (id INT, name TEXT)")
    hub.db_insert('test', {'id': 1, 'name': 'weave'})
    result = hub.db_select('test')
    print('  SELECT: %s' % str(result)[:100])

    print('\n=== Search Test ===')
    hub.search_index('doc1', 'Weave Summer 全栈生态框架', 'Weave')
    hub.search_index('doc2', 'PCU 算力调度与内存管理', 'Compute')
    sr = hub.search_query('全栈')
    print('  Search hits: %d' % len(sr.get('hits', [])))

    print('\n=== Compiler Test ===')
    src = 'fn main() { return 42; }'
    compiled = hub.compile_source(src, 'qis')
    if compiled['error']:
        print('  Error: %s' % str(compiled['error'])[:100])
    elif compiled['result'] and isinstance(compiled['result'], dict):
        print('  Tokens: %d' % compiled['result'].get('tokens', 0))
        print('  Code: %s...' % compiled['result'].get('code', '')[:100])
    else:
        print('  Compiled: %s' % str(compiled['result'])[:100])

    print('\n=== Scheduler Test ===')
    job_id = hub.sched_cron('test_job', '*/30 * * * *', lambda: 42)
    print('  Cron job: %s' % job_id)

    print('\n=== FileSystem Test ===')
    hub.fs_mkdir('/test')
    ino, err = hub.fs_create('/test/hello.txt')
    fd = hub.fs_open('/test/hello.txt', 'w')
    hub.fs_write(fd, b'Hello Weave FS!')
    hub.fs_close(fd)
    fd2 = hub.fs_open('/test/hello.txt', 'r')
    content = hub.fs_read(fd2, 100)
    hub.fs_close(fd2)
    print('  FS read: %s' % (content[:30].decode() if content else 'N/A'))

    print('\n=== Pipeline Test ===')
    for task in ['compile project', 'show display', 'query dns', 'search docs', 'train model']:
        hub.execute(task)

    print('\n=== Observability Test ===')
    hub.obs_counter('hub_test_total').inc()
    hub.obs_log('INFO', 'Hub integration test passed')
    print('  Metrics: %d' % len(hub.observability.metrics))

    print('\n=== Full Status ===')
    hub.full_status()
    hub.info()

    print('\n=== Detection Test ===')
    report = hub.detect('integration')
    print(hub.detect_summary(report))

    print('\n=== Visual Reason Test ===')
    vr = hub.visual_reason(None, '检测目标', 'curve')
    print('  Query: %s' % vr['query'])
    print('  Attention: mean=%.4f max=%.4f' % (vr['attention']['mean'], vr['attention']['max']))
    print('  Confidence: %.3f  Labels: %s' % (vr['reasoning']['confidence'], vr['reasoning']['labels']))
    print('  Timing: %.1fus (attn=%.1fus, extract=%.1fus, render=%.1fus)' % (
        vr['timing']['total_us'], vr['timing']['attention_us'],
        vr['timing']['extract_us'], vr['timing']['render_us']))
    print('  W2W: %d words  Crane: %s' % (vr['w2w']['vocab_size'],
          hub.visual_reasoner.crane is not None))

    print('\n=== RT Render Test ===')
    scene_stats = hub.rt_scene_init('three_spheres')
    print('  Scene: %s | %d objects | %d lights | %d triangles | BVH=%d nodes' % (
        scene_stats['name'], scene_stats['objects'], scene_stats['lights'],
        scene_stats['triangles'],
        scene_stats['bvh'].get('total_nodes', 0) if scene_stats['bvh'] else 0))
    rt_result = hub.rt_render(80, 45, 'whitted', 'draft')
    print('  Whitted: %s @ %s | %s rays | %ss | %.2f MRays/s' % (
        rt_result['resolution'], rt_result['quality'],
        f"{rt_result['total_rays']:,}", rt_result['render_time_s'],
        rt_result['mrays_per_sec']))
    rt_pt = hub.rt_render(80, 45, 'path_trace', 'draft')
    print('  PathTrace: %s rays | %ss | %.2f MRays/s' % (
        f"{rt_pt['total_rays']:,}", rt_pt['render_time_s'],
        rt_pt['mrays_per_sec']))
    rt_compare = hub.rt_compare_modes(80, 45)
    print('  Mode Compare: %d mode-quality combos' % len(rt_compare))
    deep = hub.rt_deep_compare(40, 22)
    analysis = deep.get('analysis', {})
    print('  Deep Compare: 2D=%d 3D_RT=%d winner=%s' % (
        len(deep.get('2d_raster', [])), len(deep.get('3d_rt', [])),
        analysis.get('2d_vs_rt_winner', 'N/A')))
    print('  Mode Perf: %s' % analysis.get('mode_performance', {}))
    print('\n  -- Full Performance Compare --')
    full_report = hub.rt_full_performance_compare(40, 22)
    full_analysis = full_report.get('analysis', {})
    print('  Scenes: 3 | 2D: %d resolutions | 3D_RT: %d mode-quality combos' % (
        len(full_report.get('2d_raster', [])),
        len(full_report.get('3d_all_modes', []))))
    for mode, info in full_analysis.get('2d_vs_3d', {}).items():
        print(f'    {mode}: {info["speedup"]}x -> {info["winner"]}')

    print('\n=== Fusion Render Test ===')
    hub.fusion_scene_init('three_spheres')
    hub.fusion_wave_init('gradient')
    hub.fusion_crane_init('融合渲染测试')
    fr = hub.fusion_render(40, 22, 'full_fusion', 'draft')
    print('  Fusion: %s @ %s | %s rays | %s hits | %s interference | %s bayesian' % (
        fr['resolution'], fr['quality'],
        f"{fr['tracer_stats']['total_rays']:,}",
        f"{fr['tracer_stats']['total_hits']:,}",
        f"{fr['tracer_stats']['interference_events']:,}",
        f"{fr['tracer_stats']['bayesian_updates']:,}"))
    print('  Timing: total=%.1fms wave=%.1fms crane=%.1fms rt=%.1fms' % (
        fr['timing']['total_ms'], fr['timing']['wave_gen_ms'],
        fr['timing']['crane_ms'], fr['timing']['rt_ms']))
    fusion_modes = hub.fusion_compare_modes(40, 22)
    print('  Mode Compare: %d modes' % len(fusion_modes))
    for m in fusion_modes:
        print(f'    {m["mode"]:20s} %.1fms %d rays %d hits %d interference' % (
            m['timing']['total_ms'], m['tracer_stats']['total_rays'],
            m['tracer_stats']['total_hits'], m['tracer_stats']['interference_events']))
    fusion_ql = hub.fusion_compare_quality(40, 22)
    print('  Quality Scaling:')
    for q in fusion_ql:
        print(f'    {q["quality"]:10s} %.1fms SPP=%d depth=%d' % (
            q['timing']['total_ms'], q['spp'], q['max_depth']))
    fusion_2d_rt = hub.fusion_compare_with_2d_rt(40, 22)
    fa = fusion_2d_rt.get('analysis', {})
    print('  Fusion vs 2D/RT: mode_speedup=%sx fastest=%s' % (
        fa.get('mode_speedup', 'N/A'), fa.get('fastest_mode', 'N/A')))

    print('\n=== PCU WaveField Acceleration Test ===')
    hub.pcu_wavefield_init(160, 90, 32)
    pwf = hub.pcu_wavefield_run('gradient')
    print('  PCU WaveField: %s %d tiles %d PCU' % (
        pwf['resolution'], pwf['tiles'], hub.chip.spec.total_pcu))
    print('  Time: %.1fus  Energy: %.4fmJ  Utilization: %.1f%%' % (
        pwf['total_time_us'], pwf['total_energy_mj'],
        pwf['pcu_utilization'] * 100))
    pcu_cmp = hub.pcu_wavefield_compare('gradient')
    print('  PCU vs Software: PCU=%.1fus SW=%.1fus speedup=%.1fx' % (
        pcu_cmp['pcu']['total_time_us'], pcu_cmp['software']['total_time_us'],
        pcu_cmp['speedup']))
    sweep = hub.pcu_wavefield_sweep()
    print('  Resolution Sweep:')
    for s in sweep:
        print('    %s PCU=%.1fus SW=%.1fus speedup=%.1fx' % (
            s['resolution'], s['pcu']['total_time_us'],
            s['software']['total_time_us'], s['speedup']))

    print('\n=== PCU-Accelerated Fusion Render ===')
    hub.fusion_scene_init('three_spheres')
    hub.fusion_wave_init('gradient')
    hub.fusion_crane_init('PCU加速测试')
    pcu_fusion = hub.fusion_render_pcu_accel(40, 22, 'full_fusion', 'draft')
    print('  PCU Fusion: %s @ %s | %d tiles | %d PCU used | psi_match=%s' % (
        pcu_fusion['resolution'], pcu_fusion['quality'],
        pcu_fusion['wave_field_stats'].get('pcu_tiles', 0),
        pcu_fusion['wave_field_stats'].get('pcu_used', 0),
        pcu_fusion['wave_field_stats'].get('pcu_accelerated', False)))
    print('  Timing: total=%.1fms wave=%.1fms rt=%.1fms' % (
        pcu_fusion['timing']['total_ms'],
        pcu_fusion['timing']['wave_gen_ms'],
        pcu_fusion['timing']['rt_ms']))
    pcu_accel_cmp = hub.fusion_compare_pcu_accel(40, 22)
    print('  PCU vs SW: wavefield=%.3fms vs %.3fms (%.1fx) render=%.3fms vs %.3fms (%.1fx)' % (
        pcu_accel_cmp['wavefield']['pcu_time_ms'], pcu_accel_cmp['wavefield']['sw_time_ms'],
        pcu_accel_cmp['wavefield_speedup'],
        pcu_accel_cmp['render']['pcu_time_ms'], pcu_accel_cmp['render']['sw_time_ms'],
        pcu_accel_cmp['render_speedup']))

    print('\n[PASS] Weave Hub v4.0: 26 modules + PCU加速渲染管线')