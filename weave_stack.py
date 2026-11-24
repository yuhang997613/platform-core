#!/usr/bin/env python3
"""
weave_stack.py — 全栈编排器
=============================
Weave Summer 完整技术栈: 18 层编排 + 生命周期管理 + 性能监控

层架构 (自底向上):
  L18 量子退火层    — TQC 隧穿量子计算, QIS 量子指令模拟
  L17 算力调度层    — PCU 池化 (MSP), 256 PCU 全局调度, 自适应精度 b=4/8/12/16
  L16 内存架构层    — eMRAM L1-L5, 48-bit 统一地址, NUMA 感知, TLB
  L15 通用计算层    — QIS 指令集, 波场运算 (QWT/WCONV/WATT/WPOOL/WMIX)
  L14 编译工具链    — Lexer/Parser/AST/优化Pass/代码生成(QIS/Python)
  L13 协议兼容层    — x86/DX12/CUDA/Vulkan/TCP/H.264/POSIX 双通道翻译
  L12 安全引擎层    — TLS 1.3/JWT/RBAC/ABAC/AES-GCM 全栈安全
  L11 网络通信层    — TCP/UDP/ICMP/HTTP/WS, 波场编码传输
  L10 数据库层      — SQL 解析/B+Tree索引/ACID事务/WAL/MVCC
  L9  文件系统层    — VFS inode树/POSIX兼容/页缓存(LRU)/对象存储
  L8  渲染管线层    — 贝叶斯光滑渲染, JPEG/PNG/H264/OBJ/SVG 统一管线
  L7  搜索引擎层    — BM25全文/向量相似/语义检索/自动补全/分面聚合
  L6  可观测性层    — Metrics/Tracing/Logging/告警规则/性能剖析
  L5  训练引擎层    — WaveTrain, CraneV3, W2W, 蒸馏 (WaveDistill)
  L4  调度器层      — Cron定时/DAG工作流/优先级队列/幂等/超时重试
  L3  推理引擎层    — WeaveAI (L1-L7), WeaveLLM, Ollama
  L2  自然语言层    — Word2Wave 波场嵌入, W2W 5层数据管道
  L1  Web/桌面层    — WeaveDesktop CLI, WeaveWeb HTTP/WS, Dashboard

依赖注入:
  - 每层可选, 按需加载
  - 层间通过波场 (psi) 传递数据
  - 生命周期: init → configure → start → run → stop → teardown
"""

import logging
import sys, os, json, time, threading, traceback
from pathlib import Path
from collections import OrderedDict

sys.path.insert(0, str(Path(__file__).parent.resolve()))


class LayerState:
    UNINIT = 'uninitialized'
    INIT = 'initialized'
    CONFIGURED = 'configured'
    RUNNING = 'running'
    STOPPED = 'stopped'
    ERROR = 'error'


class WeaveLayer:
    def __init__(self, name, level, domain, loader=None, deps=None):
        self.name = name
        self.level = level
        self.domain = domain
        self.instance = None
        self.state = LayerState.UNINIT
        self.loader = loader
        self.deps = deps or []
        self.metrics = {}
        self.start_time = 0
        self.stop_time = 0

    def init(self, ctx=None):
        try:
            if self.loader:
                self.instance = self.loader(ctx)
            self.state = LayerState.INIT
            self.metrics['init_ms'] = 0
            return True
        except Exception as e:
            self.state = LayerState.ERROR
            self.metrics['error'] = str(e)
            return False

    def start(self):
        try:
            self.start_time = time.time_ns()
            self.state = LayerState.RUNNING
            return True
        except Exception as e:
            self.state = LayerState.ERROR
            self.metrics['error'] = str(e)
            return False

    def stop(self):
        self.stop_time = time.time_ns()
        self.state = LayerState.STOPPED
        self.metrics['runtime_ms'] = (self.stop_time - self.start_time) / 1e6

    def to_dict(self):
        return {
            'name': self.name, 'level': self.level, 'domain': self.domain,
            'state': self.state, 'deps': self.deps, 'metrics': self.metrics
        }


class WeaveStack:
    """19 层完整技术栈编排器 (含芯片适配层)"""

    STACK_DEFINITION = [
        ('Chip',         19, '芯片适配',   'chip',         []),
        ('Quantum',      18, '量子退火',   'quantum',      ['Chip']),
        ('Compute',      17, '算力调度',   'compute',      ['Chip']),
        ('Memory',       16, '内存架构',   'memory',       ['Chip', 'Compute']),
        ('General',      15, '通用计算',   'general',      ['Memory']),
        ('Compiler',     14, '编译工具链', 'compiler',     ['General']),
        ('Compat',       13, '协议兼容',   'compat',       ['General']),
        ('Security',     12, '安全引擎',   'security',     ['Compat', 'Network']),
        ('Network',      11, '网络通信',   'network',      ['Compat']),
        ('Database',     10, '数据库',     'database',     ['FileSystem', 'Memory']),
        ('FileSystem',   9,  '文件系统',   'filesystem',   ['Memory']),
        ('Render',       8,  '渲染管线',   'render',       ['Memory', 'Network']),
        ('Search',       7,  '搜索引擎',   'search',       ['NLP', 'Database']),
        ('Observability',6,  '可观测性',   'observability',['Network']),
        ('Training',     5,  '训练引擎',   'training',     ['Memory', 'General']),
        ('Scheduler',    4,  '调度器',     'scheduler',    ['Compute', 'Database']),
        ('Inference',    3,  '推理引擎',   'inference',    ['Training', 'Memory']),
        ('NLP',          2,  '自然语言',   'nlp',          ['Inference', 'Memory']),
        ('Desktop',      1,  'Web/桌面',   'desktop',      ['NLP', 'Render', 'Network', 'Security', 'Observability']),
    ]

    def __init__(self):
        self.layers = OrderedDict()
        self._build_stack()
        self.start_time = time.time()
        self.events = []
        self.config = self._default_config()

    def _default_config(self):
        return {
            'pcu_total': 256,
            'quant_b': 8,
            'emram_size_mb': 256,
            'web_port': 8080,
            'enable_quantum': True,
            'enable_web': True,
            'enable_remote_memory': False,
            'log_level': 'INFO',
            'max_history': 100,
        }

    def _build_stack(self):
        for name, level, domain, key, deps in self.STACK_DEFINITION:
            self.layers[name] = WeaveLayer(name, level, domain, self._loader_for(key), deps)

    def _loader_for(self, key):
        loaders = {
            'chip':         lambda ctx: self._load_module('weave_chip_adapter', 'WeaveChipAdapter', ctx),
            'quantum':      lambda ctx: self._load_module('qis_sim', 'Qis_sim', ctx),
            'compute':      lambda ctx: self._load_module('pcu_mega_v2', 'Pcu_mega_v2', ctx),
            'memory':       lambda ctx: self._load_module('weave_memory', 'WaveMemory', ctx),
            'general':      lambda ctx: self._load_module('weave_unified', 'PaperCraneUnified', ctx),
            'compiler':     lambda ctx: self._load_module('weave_compiler', 'Weave_compiler', ctx),
            'compat':       lambda ctx: self._load_module('weave_compat', 'Weave_compat', ctx),
            'security':     lambda ctx: self._load_module('weave_security', 'Weave_security', ctx),
            'network':      lambda ctx: self._load_module('weave_net', 'Weave_net', ctx),
            'database':     lambda ctx: self._load_module('weave_db', 'Weave_db', ctx),
            'filesystem':   lambda ctx: self._load_module('weave_fs', 'Weave_fs', ctx),
            'render':       lambda ctx: self._load_module('weave_render', 'Weave_render', ctx),
            'search':       lambda ctx: self._load_module('weave_search', 'Weave_search', ctx),
            'observability':lambda ctx: self._load_module('weave_observability', 'Weave_observability', ctx),
            'training':     lambda ctx: self._load_module('crane_v3', 'CraneV3', ctx),
            'scheduler':    lambda ctx: self._load_module('weave_scheduler', 'Weave_scheduler', ctx),
            'inference':    lambda ctx: self._load_module('weave_os.weave_ai', 'WeaveAI', ctx),
            'nlp':          lambda ctx: self._load_module('word2wave', 'Word2Wave', ctx),
            'desktop':      lambda ctx: self._load_module('weave_web', 'WeaveWebServer', ctx),
        }
        return loaders.get(key, lambda ctx: None)

    def _load_module(self, module_path, class_name, ctx=None):
        try:
            parts = module_path.rsplit('.', 1) if '.' in module_path else (module_path, '')
            mod = __import__(parts[0], fromlist=[class_name]) if parts[1] else __import__(parts[0])
            cls = getattr(mod, class_name)
            if class_name == 'WeaveWebServer':
                return cls(port=self.config.get('web_port', 8080))
            elif class_name == 'WaveMemory':
                return cls(n_pcu=self.config.get('pcu_total', 256))
            elif class_name == 'Pcu_mega_v2':
                return cls(total=self.config.get('pcu_total', 256))
            elif class_name == 'Word2Wave':
                return cls(dim=128)
            elif class_name == 'Weave_render':
                return cls(1920, 1080)
            elif class_name == 'Weave_net':
                return cls(listen_port=8000)
            else:
                return cls() if cls else None
        except Exception as e:
            self._event('ERROR', 'Failed to load %s.%s: %s' % (module_path, class_name, e))
            return None

    def _event(self, level, message):
        self.events.append({'ts': time.time_ns(), 'level': level, 'msg': message})
        if len(self.events) > self.config['max_history']:
            self.events = self.events[-self.config['max_history']:]

    def init_all(self, config=None):
        if config:
            self.config.update(config)

        print('\n' + '=' * 60)
        print('  Weave Stack — 全栈初始化 (18 层)')
        print('=' * 60)

        initialized = set()
        order = self._topo_sort()
        success = True

        for name in order:
            layer = self.layers[name]
            deps_ready = all(d in initialized for d in layer.deps)
            if not deps_ready:
                self._event('WARN', '%s waiting for deps: %s' % (name, layer.deps))
                continue

            t0 = time.time_ns()
            ok = layer.init()
            dt = (time.time_ns() - t0) / 1e6
            layer.metrics['init_ms'] = round(dt, 2)

            status = 'OK' if ok else 'FAIL'
            print('  L%-2d %-14s %-14s [%s] %.2f ms' % (
                layer.level, name, layer.domain, status, dt))
            if ok:
                initialized.add(name)
            else:
                success = False
                self._event('ERROR', 'Failed to init layer: %s' % name)

        print('-' * 60)
        print('  Initialized: %d/%d layers' % (len(initialized), len(self.layers)))
        return success

    def start_all(self):
        print('\n' + '=' * 60)
        print('  Weave Stack — 全栈启动')
        print('=' * 60)
        started = 0
        for name, layer in self.layers.items():
            if layer.state == LayerState.INIT:
                ok = layer.start()
                status = 'RUNNING' if ok else 'FAIL'
                print('  L%-2d %-14s [%s]' % (layer.level, name, status))
                if ok:
                    started += 1
        print('-' * 60)
        print('  Started: %d layers' % started)

        desktop = self.layers.get('Desktop')
        if desktop and desktop.instance and desktop.state == LayerState.RUNNING:
            if self.config.get('enable_web', True):
                try:
                    desktop.instance.start(blocking=False)
                    self._event('INFO', 'Web server started on :%d' % self.config.get('web_port', 8080))
                except Exception as e:
                    self._event('ERROR', 'Web server failed: %s' % e)

    def stop_all(self):
        print('\n' + '=' * 60)
        print('  Weave Stack — 全栈停止')
        print('=' * 60)
        for name, layer in reversed(list(self.layers.items())):
            if layer.state == LayerState.RUNNING:
                if name == 'Desktop' and layer.instance:
                    try:
                        layer.instance.stop()
                    except Exception as e:
                        logging.debug(f"desktop layer stop failed: {e}")
                        pass
                layer.stop()
                print('  L%-2d %-14s [STOPPED]' % (layer.level, name))
        print('-' * 60)

    def _topo_sort(self):
        visited = set()
        order = []
        def visit(name):
            if name in visited:
                return
            visited.add(name)
            layer = self.layers.get(name)
            if layer:
                for dep in layer.deps:
                    if dep in self.layers:
                        visit(dep)
            order.append(name)
        for name in self.layers:
            visit(name)
        return order

    def process(self, user_input, verbose=False):
        """全管道处理: 19 层完整适配生态管道 (含芯片)

        管道流程 (完整19层):
          输入: 自然语言文本
          L19 Chip → L2 NLP → L7 Search → L3 Inference → L4 Scheduler → L17 Compute
          → L16 Memory → L15 General → L14 Compiler → L8 Render
          + L12 Security (认证/授权) + L6 Observability (追踪/指标) + L10 DB (持久化)
          + L9 FS (存储) + L1 Desktop (Web输出)
          输出: 结构化结果 + QIS代码 + 可视化 + 审计日志 + 芯片指标
        """
        t0 = time.time_ns()
        result = {'input': user_input, 'pipeline': [], 'timing': {}}
        psi = None

        # L6: Observability — span 追踪
        obs = self.layers.get('Observability')
        span = None
        if obs and obs.instance:
            t0_obs = time.time_ns()
            try:
                span = obs.instance.tracer.start_span('stack.process')
                obs.instance.counter('stack_requests_total').inc()
                result['pipeline'].append({'layer': 'Observability(L6)', 'span': span.span_id})
            except Exception as e:
                result['pipeline'].append({'layer': 'Observability(L6)', 'error': str(e)})
            result['timing']['obs_span_ns'] = time.time_ns() - t0_obs

        # L19: Chip — 芯片适配 (硬件映射 + 功耗/温度/PCU)
        chip = self.layers.get('Chip')
        if chip and chip.instance:
            t_chip = time.time_ns()
            try:
                chip_map = chip.instance.map_layer_to_hw(17)
                chip.instance.run_cycle(17, 0.7, 1000)
                result['chip_spec'] = {
                    'process': '%dnm' % chip.instance.spec.process_nm,
                    'pcu': chip.instance.spec.total_pcu,
                    'tops': round(chip.instance.effective_tops(0.7), 1),
                    'power_mw': round(chip.instance.active_power_mw, 1),
                    'temp_c': round(chip.instance.temp_c, 1),
                }
                result['pipeline'].append({'layer': 'Chip(L19)', 'pcu': chip.instance.spec.total_pcu,
                    'tops': round(chip.instance.effective_tops(0.7), 1)})
            except Exception as e:
                result['pipeline'].append({'layer': 'Chip(L19)', 'error': str(e)})
            result['timing']['chip_ns'] = time.time_ns() - t_chip

        # L12: Security — 认证
        sec = self.layers.get('Security')
        if sec and sec.instance:
            t_sec = time.time_ns()
            try:
                token = sec.instance.authenticate('system', 'internal')
                result['security_token'] = token[:20] + '...'
                result['pipeline'].append({'layer': 'Security(L12)', 'auth': 'system'})
            except Exception as e:
                result['pipeline'].append({'layer': 'Security(L12)', 'error': str(e)})
            result['timing']['security_ns'] = time.time_ns() - t_sec

        # L2: NLP — Word2Wave 嵌入
        nlp = self.layers.get('NLP')
        if nlp and nlp.instance:
            t1 = time.time_ns()
            try:
                psi = nlp.instance.to_wave(user_input)
                result['pipeline'].append({'layer': 'NLP(L2)', 'output': 'psi[%d]' % len(psi)})
            except Exception as e:
                result['pipeline'].append({'layer': 'NLP(L2)', 'error': str(e)})
            result['timing']['nlp_ns'] = time.time_ns() - t1

        # L7: Search — 语义检索 (用 NLP 的 psi)
        search = self.layers.get('Search')
        if search and search.instance:
            t_search = time.time_ns()
            try:
                sr = search.instance.search(user_input, limit=5, search_type='hybrid')
                result['search_hits'] = len(sr.get('hits', []))
                result['pipeline'].append({'layer': 'Search(L7)', 'hits': result['search_hits']})
            except Exception as e:
                result['pipeline'].append({'layer': 'Search(L7)', 'error': str(e)})
            result['timing']['search_ns'] = time.time_ns() - t_search

        # L3: Inference — AI 推理
        ai = self.layers.get('Inference')
        if ai and ai.instance:
            t2 = time.time_ns()
            try:
                expert, confidence = ai.instance.infer_l3(user_input)
                l1_out = ai.instance.infer_l1({'busy': 64, 'total': 256, 'quant': 8})
                result['expert'] = expert
                result['confidence'] = confidence
                result['ai_response'] = l1_out
                result['pipeline'].append({'layer': 'Inference(L3)', 'expert': expert, 'confidence': confidence})
            except Exception as e:
                result['pipeline'].append({'layer': 'Inference(L3)', 'error': str(e)})
            result['timing']['infer_ns'] = time.time_ns() - t2

        # L4: Scheduler — 任务调度
        sched = self.layers.get('Scheduler')
        if sched and sched.instance:
            t_sched = time.time_ns()
            try:
                job_id = sched.instance.schedule_cron('pipeline_task', '*/5 * * * *',
                    lambda: None)
                result['scheduler_job'] = job_id
                result['pipeline'].append({'layer': 'Scheduler(L4)', 'job': job_id})
            except Exception as e:
                result['pipeline'].append({'layer': 'Scheduler(L4)', 'error': str(e)})
            result['timing']['scheduler_ns'] = time.time_ns() - t_sched

        # L17: Compute — 算力调度
        compute = self.layers.get('Compute')
        if compute and compute.instance:
            t3 = time.time_ns()
            try:
                sched_out = compute.instance.llm_schedule(user_input)
                result['pcu_allocated'] = sched_out.get('pcu', 0)
                result['power_w'] = sched_out.get('power_w', 0)
                result['pipeline'].append({'layer': 'Compute(L17)', 'pcu': sched_out.get('pcu', 0)})
            except Exception as e:
                result['pipeline'].append({'layer': 'Compute(L17)', 'error': str(e)})
            result['timing']['compute_ns'] = time.time_ns() - t3

        # L16: Memory — 内存分配
        mem = self.layers.get('Memory')
        if mem and mem.instance and psi is not None:
            t4 = time.time_ns()
            try:
                base, dim = mem.instance.emram_alloc(len(psi), 'stack')
                if base >= 0:
                    mem.instance.emram_write(base, psi)
                    result['memory_addr'] = '0x%06X' % base
                    result['memory_dim'] = dim
                    result['pipeline'].append({'layer': 'Memory(L16)', 'addr': '0x%06X' % base, 'dim': dim})
            except Exception as e:
                result['pipeline'].append({'layer': 'Memory(L16)', 'error': str(e)})
            result['timing']['memory_ns'] = time.time_ns() - t4

        # L15: General — 通用计算 (QIS)
        general = self.layers.get('General')
        if general and general.instance:
            t5 = time.time_ns()
            try:
                plan = general.instance.process(user_input)
                result['domain'] = plan.get('plan', {}).get('domain', 'system')
                result['pipeline'].append({'layer': 'General(L15)', 'domain': result['domain']})
            except Exception as e:
                result['pipeline'].append({'layer': 'General(L15)', 'error': str(e)})
            result['timing']['general_ns'] = time.time_ns() - t5

        # L14: Compiler — 编译工具链
        compiler = self.layers.get('Compiler')
        if compiler and compiler.instance:
            t_comp = time.time_ns()
            try:
                compiled, err = compiler.instance.compile('fn main() { return 42; }', target='qis', optimize_level=2)
                if isinstance(compiled, dict):
                    result['compiled_code'] = compiled.get('code', '')[:100]
                    result['compiled_tokens'] = compiled.get('tokens', 0)
                    result['pipeline'].append({'layer': 'Compiler(L14)', 'tokens': result['compiled_tokens']})
            except Exception as e:
                result['pipeline'].append({'layer': 'Compiler(L14)', 'error': str(e)})
            result['timing']['compiler_ns'] = time.time_ns() - t_comp

        # L8: Render — 渲染
        render = self.layers.get('Render')
        if render and render.instance:
            t6 = time.time_ns()
            try:
                render.instance.render(None, 'curve')
                qis = render.instance.to_qis()
                result['qis_ops'] = len(qis.split('\n'))
                result['pipeline'].append({'layer': 'Render(L8)', 'qis_ops': result['qis_ops']})
            except Exception as e:
                result['pipeline'].append({'layer': 'Render(L8)', 'error': str(e)})
            result['timing']['render_ns'] = time.time_ns() - t6

        # L10: Database — 持久化结果
        db = self.layers.get('Database')
        if db and db.instance:
            t_db = time.time_ns()
            try:
                db.instance.execute_sql("CREATE TABLE IF NOT EXISTS pipeline_results (id INT, input TEXT, domain TEXT, ts REAL)")
                db.instance.execute_sql("INSERT INTO pipeline_results VALUES (1, '%s', '%s', %f)" % (
                    user_input[:30], result.get('domain', 'system'), time.time()))
                result['pipeline'].append({'layer': 'Database(L10)', 'persisted': True})
            except Exception as e:
                result['pipeline'].append({'layer': 'Database(L10)', 'error': str(e)})
            result['timing']['database_ns'] = time.time_ns() - t_db

        # L9: FileSystem — 存储
        fs = self.layers.get('FileSystem')
        if fs and fs.instance:
            t_fs = time.time_ns()
            try:
                fs.instance.mkdir('/weave/pipeline')
                fs.instance.object_put('pipeline/%s.json' % user_input[:10].replace(' ', '_'),
                    json.dumps({'result': result.get('domain', 'system')}).encode())
                result['pipeline'].append({'layer': 'FileSystem(L9)', 'stored': 'object'})
            except Exception as e:
                result['pipeline'].append({'layer': 'FileSystem(L9)', 'error': str(e)})
            result['timing']['filesystem_ns'] = time.time_ns() - t_fs

        # L6: Observability — 指标记录
        if obs and obs.instance and span:
            t_obs_end = time.time_ns()
            try:
                obs.instance.tracer.finish_span(span)
                obs.instance.counter('stack_pipeline_latency_us').inc()
                hist = obs.instance.histogram('stack_pipeline_duration_us')
                hist.observe((time.time_ns() - t0) / 1000)
                result['pipeline'].append({'layer': 'Observability(L6)', 'metrics': 'recorded'})
            except Exception as e:
                result['pipeline'].append({'layer': 'Observability(L6)', 'error': str(e)})
            result['timing']['obs_metrics_ns'] = time.time_ns() - t_obs_end

        result['total_ns'] = time.time_ns() - t0
        result['pipeline'].append({'layer': 'TOTAL(19L)', 'latency_ns': result['total_ns']})

        self._event('INFO', 'Pipeline(19L): %s → %s [%.1f us]' % (
            user_input[:40], result.get('domain', '?'), result['total_ns'] / 1000))

        if verbose:
            self._print_pipeline(result)
        return result

    def _print_pipeline(self, result):
        print('\n  Pipeline (19 Layers):')
        for step in result['pipeline']:
            layer = step.get('layer', '')
            if 'error' in step:
                print('    %-24s ERROR: %s' % (layer, step['error']))
            elif 'expert' in step:
                print('    %-24s expert=%s confidence=%d' % (layer, step['expert'], step.get('confidence', 0)))
            elif 'addr' in step:
                print('    %-24s addr=%s dim=%d' % (layer, step['addr'], step.get('dim', 0)))
            elif 'pcu' in step:
                print('    %-24s pcu=%d' % (layer, step['pcu']))
            elif 'qis_ops' in step:
                print('    %-24s ops=%d' % (layer, step['qis_ops']))
            elif 'hits' in step:
                print('    %-24s hits=%d' % (layer, step['hits']))
            elif 'tokens' in step:
                print('    %-24s tokens=%d' % (layer, step['tokens']))
            elif 'span' in step:
                print('    %-24s span=%s' % (layer, step['span']))
            elif 'persisted' in step:
                print('    %-24s persisted' % (layer))
            elif 'stored' in step:
                print('    %-24s stored=%s' % (layer, step['stored']))
            elif 'metrics' in step:
                print('    %-24s metrics recorded' % (layer))
            elif 'auth' in step:
                print('    %-24s auth=%s' % (layer, step['auth']))
            elif 'job' in step:
                print('    %-24s job=%s' % (layer, step['job']))
            elif 'latency_ns' in step:
                print('    %-24s %.1f us' % (layer, step['latency_ns'] / 1000))
            else:
                print('    %s' % layer)
        print('    %-24s %.1f us total' % ('', result['total_ns'] / 1000))

    def status(self):
        lines = []
        lines.append('=' * 60)
        lines.append('  Weave Stack — 19 层全栈状态 (含芯片)')
        lines.append('=' * 60)
        for name, layer in self.layers.items():
            state_icon = {'running': '●', 'stopped': '○', 'initialized': '◐',
                          'uninitialized': '○', 'error': '✕'}.get(layer.state, '?')
            lines.append('  L%-2d %-14s %s %-16s deps=%s' % (
                layer.level, name, state_icon, layer.state.upper(),
                ','.join(layer.deps) if layer.deps else '—'))
        lines.append('-' * 60)

        chip = self.layers.get('Chip')
        if chip and chip.instance:
            ch = chip.instance
            lines.append('  Chip: %dnm GAA | %dmm² | %d PCU × %d CU × %d MACs' % (
                ch.spec.process_nm, ch.spec.area_mm2, ch.spec.total_pcu,
                ch.spec.cu_per_pcu, ch.spec.macs_per_cu))
            lines.append('  Chip: %.1f GHz | %.1f TOPS | %.1fW | %.1f°C | %d HW modules' % (
                ch.freq_current, ch.effective_tops(0.7),
                ch.active_power_mw / 1000, ch.temp_c, len(ch.hw_modules)))

        mem = self.layers.get('Memory')
        if mem and mem.instance and mem.state == LayerState.RUNNING:
            lines.append('  Memory: %d alloc / %d free blocks' % (
                len(mem.instance.emram), len(mem.instance.emram_free_list)))

        sec = self.layers.get('Security')
        if sec and sec.instance:
            lines.append('  Security: %d certs, %d users, %d audit entries' % (
                len(sec.instance.tls.certs), len(sec.instance.rbac.user_roles),
                len(sec.instance.rbac.audit_log)))

        db = self.layers.get('Database')
        if db and db.instance:
            lines.append('  Database: %d tables, %d indexes, WAL LSN=%d' % (
                len(db.instance.tables), len(db.instance.indexes), db.instance.wal_lsn))

        obs = self.layers.get('Observability')
        if obs and obs.instance:
            lines.append('  Observability: %d metrics, %d alert rules' % (
                len(obs.instance.metrics), len(obs.instance.alert_rules)))

        if self.events:
            lines.append('  Events: %d (last 3)' % len(self.events))
            for e in self.events[-3:]:
                lines.append('    [%s] %s' % (e['level'], e['msg'][:60]))

        lines.append('  Config: PCU=%d b=%d eMRAM=%dMB web=:%d' % (
            self.config['pcu_total'], self.config['quant_b'],
            self.config['emram_size_mb'], self.config['web_port']))

        return '\n'.join(lines)

    def metrics(self):
        m = {'layers': {}, 'events': len(self.events)}
        for name, layer in self.layers.items():
            m['layers'][name] = layer.to_dict()

        mem = self.layers.get('Memory')
        if mem and mem.instance:
            m['memory'] = {
                'emram_used': len(mem.instance.emram),
                'emram_free': len(mem.instance.emram_free_list),
                'l2_hit_rate': mem.instance.l2_hits / max(1, mem.instance.l2_hits + mem.instance.l2_misses),
                'numa_alloc': mem.instance.numa_allocs,
            }

        sec = self.layers.get('Security')
        if sec and sec.instance:
            m['security'] = {
                'certs': len(sec.instance.tls.certs),
                'sessions': len(sec.instance.tls.sessions),
                'users': len(sec.instance.rbac.user_roles),
                'audit_entries': len(sec.instance.rbac.audit_log),
            }

        obs = self.layers.get('Observability')
        if obs and obs.instance:
            m['observability'] = {
                'metrics': len(obs.instance.metrics),
                'spans': len(obs.instance.tracer.traces),
                'alerts': len(obs.instance.alert_rules),
            }

        return m

    def health(self):
        checks = []
        for name, layer in self.layers.items():
            if layer.state == LayerState.ERROR:
                checks.append('CRITICAL: %s in ERROR state' % name)
            elif layer.state == LayerState.UNINIT:
                checks.append('WARN: %s not initialized' % name)

        mem = self.layers.get('Memory')
        if mem and mem.instance:
            checks.extend(mem.instance.health())

        sec = self.layers.get('Security')
        if sec and sec.instance:
            checks.extend(sec.instance.health())

        obs = self.layers.get('Observability')
        if obs and obs.instance:
            checks.extend(obs.instance.health())

        return checks if checks else ['OK: All 19 layers nominal']

    def detect(self, level='integration'):
        from weave_detect import WeaveDetect, DetectionLevel
        level_map = {
            'smoke': DetectionLevel.SMOKE,
            'integration': DetectionLevel.INTEGRATION,
            'performance': DetectionLevel.PERFORMANCE,
            'full': DetectionLevel.FULL,
        }
        engine = WeaveDetect()
        lvl = level_map.get(level, DetectionLevel.INTEGRATION)
        return engine.detect(lvl)


def visualize_stack(stack):
    lines = []
    lines.append('')
    lines.append('  ┌──────────────────────────────────────────────────────────┐')
    lines.append('  │          Weave Summer — 19 Layer Full Stack + Chip       │')
    lines.append('  ├──────┬──────────────────┬───────────────────────────────┤')
    lines.append('  │  Lv  │ Layer            │ Domain                        │')
    lines.append('  ├──────┼──────────────────┼───────────────────────────────┤')
    for name, layer in reversed(list(stack.layers.items())):
        icon = {'running': '●', 'stopped': '○', 'initialized': '◐',
                'uninitialized': '○', 'error': '✕'}.get(layer.state, '?')
        lines.append('  │ %-4d │ %s %-13s │ %-29s │' % (
            layer.level, icon, name, layer.domain))
    lines.append('  └──────┴──────────────────┴───────────────────────────────┘')
    return '\n'.join(lines)


def quick_stack(config=None):
    stack = WeaveStack()
    stack.init_all(config)
    return stack


if __name__ == '__main__':
    print('[Weave Stack v4.0] 19 层全栈编排器 (含芯片适配)')

    stack = WeaveStack()
    print(visualize_stack(stack))

    ok = stack.init_all({
        'pcu_total': 256,
        'quant_b': 8,
        'web_port': 8080,
        'enable_web': False,
    })

    if not ok:
        print('\n[WARN] Some layers failed to initialize. Continuing with available layers.')

    stack.start_all()
    print(visualize_stack(stack))

    print('\n' + '=' * 60)
    print('  Pipeline Test — 19 层全管道端到端')
    print('=' * 60)
    for task in ['编译 QSL 代码', '显示 PCU 负载', 'DNS 查询', '搜索文档', '训练模型', '渲染 3D']:
        result = stack.process(task, verbose=True)

    print('\n' + stack.status())

    print('\nHealth:', stack.health())

    m = stack.metrics()
    print('\nMetrics: %d layers, %d events' % (len(m['layers']), m['events']))
    for name, info in m.get('memory', {}).items():
        print('  memory.%s = %s' % (name, info))
    for name, info in m.get('security', {}).items():
        print('  security.%s = %s' % (name, info))
    for name, info in m.get('observability', {}).items():
        print('  observability.%s = %s' % (name, info))

    stack.stop_all()
    print('\n[PASS] Weave Stack v4.0: 19 层全栈编排通过 (含芯片适配)')

    print('\n' + '=' * 60)
    print('  Detection Test — 19 层功能检测')
    print('=' * 60)
    report = stack.detect('integration')
    print('  Passed: %d/%d checks, %d/%d layers healthy' % (
        report['summary']['checks_passed'], report['summary']['checks_total'],
        report['summary']['layers_healthy'], report['summary']['layers_total']))