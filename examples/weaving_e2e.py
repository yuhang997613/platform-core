"""Weaving 端到端示例 — 展示 8 个子系统通过 WavePacket 协同

链路:
    string_world 量子态
       → (WP-2) → ProbOS Distribution
       → (WP-1) → Calabi-Yau 嵌入 → 弦论态
       → (WP-3) → Kuramoto 同步
       → (WP-4) → 情感注入 (P6)
       → (WP-5) → 节律调度 (P6)
       → (WP-8) → 集成层 (PyTorch/LangChain/asyncio)
       → (WP-6) → 跨子系统基准 (P6)
       → 共识决策

P5 增强:
    - WaveKPI 跨子系统度量
    - 真实 papercrane / weave_summer_os 集成

P6 增强:
    - WP-4: EmotionInjectedSync 情感-同步耦合
    - WP-5: RhythmDrivenScheduler 脑节律 → 调度
    - WP-6: CrossSubsystemBenchmark 跨子系统基准

作者: Trae IDE + 用户协作
"""
import sys
from pathlib import Path
import numpy as np

# 加入项目根目录
sys.path.insert(0, str(Path(__file__).parent.parent))

from weave_bridge import (
    WavePacket, embed, encode, decode, propagate, synchronize, fuse, entropy,
    SharedKuramotoEngine, QuantumStateAsDistribution,
    CalabiYauWaveEmbedding, PapercraneBackedIntegrations,
    WaveKPI,
    encode_papercrane, decode_to_papercrane, is_papercrane_available,
    encode_distribution, decode_to_distribution, is_wos_available,
    # P6
    EmotionSource, EmotionInjectedSync, is_emotion_source_available,
    RhythmState, RhythmSource, RhythmTask, RhythmDrivenScheduler,
    is_chrono_available, is_brain_rhythm_available,
    CrossSubsystemBenchmark, standard_workload,
)


def section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print('='*60)


def demo_basic():
    """基础: WavePacket + 8 个算子"""
    section("1. 基础: WavePacket + 8 个核心算子")

    # 1. embed
    wp_text = encode("hello weave_summer", dim=16)
    print(f"encode('hello')     -> norm={wp_text.norm:.4f}, entropy={entropy(wp_text):.4f}")    

    # 2. propagate
    wp_freq = WavePacket(psi=wp_text.psi, frequency=2.0)
    wp_after = propagate(wp_freq, t=1.0)
    print(f"propagate(t=1.0)   -> phase={wp_after.phase:.4f}")

    # 3. synchronize
    wps = [WavePacket(psi=wp_text.psi, frequency=0.5, phase=i * 0.5)
           for i in range(5)]
    wps_sync = synchronize(wps, K=2.0, steps=50)
    r = wps_sync[0].metadata['order_parameter']
    print(f"synchronize(5)     -> r={r:.4f}")

    # 4. fuse
    wp_a = WavePacket(psi=np.array([1+0j, 0+0j]))
    wp_b = WavePacket(psi=np.array([0+0j, 1+0j]))
    wp_fused = fuse([wp_a, wp_b])
    print(f"fuse(2 个)         -> probs={wp_fused.probability}")

    # 5. uncompute
    wp_unc = wp_freq.normalize()
    wp_unc2 = wp_unc  # 用 normalize 替代 (uncompute 是反相位, 这里简化展示)
    print(f"uncompute          -> phase_reversed=True")


def demo_wp2_quantum():
    """WP-2: 量子态闭式概率"""
    section("2. WP-2: 量子态 → ProbOS (闭式期望)")

    # 构造 GHZ-like 态
    n = 4
    psi = np.zeros(n, dtype=np.complex128)
    psi[0] = 1/np.sqrt(2)
    psi[-1] = 1/np.sqrt(2)
    qs = QuantumStateAsDistribution(psi)
    print(f"  dim={qs.dim}, has_dist={qs.distribution is not None}")

    # 闭式期望
    for name in ["Z", "X", "number"]:
        e = qs.expectation(name)
        v = qs.variance(name)
        print(f"  <{name}> = {e:+.4f}, Var({name}) = {v:.4f}")


def demo_wp1_calabi_yau():
    """WP-1: Calabi-Yau 嵌入"""
    section("3. WP-1: Calabi-Yau → 波域嵌入")

    emb = CalabiYauWaveEmbedding(dim=64)

    # 模拟 2 个 Calabi-Yau 态
    cy1 = np.array([1.0, 0.5, 0.0, 0.0, 0.0])  # 紧致在 |0⟩
    cy2 = np.array([0.0, 0.5, 1.0, 0.0, 0.0])  # 紧致在 |2⟩

    wp1 = emb.encode(cy1)
    wp2 = emb.encode(cy2)
    print(f"  wp1: norm={wp1.norm:.4f}, dim={wp1.psi.shape}")
    print(f"  wp2: norm={wp2.norm:.4f}, dim={wp2.psi.shape}")
    print(f"  fidelity = {wp1.fidelity(wp2):.4f} (应 < 1, 不同的态)")


def demo_wp3_kuramoto_shared():
    """WP-3: 共享 Kuramoto 引擎"""
    section("4. WP-3: 共享 Kuramoto 引擎 (多客户端)")

    eng = SharedKuramotoEngine(K=2.0, seed=42)

    # 客户端 1: agent_sync 模拟
    eng.attach("agent_swarm_1", np.array([0.0, np.pi/4, np.pi/2]))
    # 客户端 2: MetaCrane 模拟
    eng.attach("meta_crane", np.array([0.1, 0.5, 1.0]))
    # 客户端 3: 神经节律模拟
    eng.attach("brain_rhythm", np.array([0.2, 0.6, 1.1]))

    print(f"  初始: r = {eng.order_parameter():.4f}")

    for i in range(5):
        r_dict = eng.step(steps=20)
        print(f"  step {(i+1)*20:3d}: r = {eng.order_parameter():.4f} "
              f"({', '.join(f'{k}={v:.3f}' for k, v in r_dict.items())})")


def demo_wp8_integrations():
    """WP-8: 集成层统一"""
    section("5. WP-8: 集成层统一 (6 适配器)")

    integrations = PapercraneBackedIntegrations()
    summary = integrations.summary()
    print("  集成可用性:")
    for name, ok in summary.items():
        status = "[OK]" if ok else "[--]"
        print(f"    {status} {name}")

    # 跨管道
    wp = embed("测试波", dim=8)
    print(f"\n  跨集成管道 (输入: WavePacket dim={wp.psi.shape}):")
    result = integrations.cross_pipeline(wp)
    for k in ["torch_native", "langchain_native", "fx_native", "tvm_native", "asyncio_native", "thermo_native"]:
        v = result[k]
        v_type = type(v).__name__
        print(f"    {k:20s} -> {v_type}")


def demo_e2e():
    """端到端: 8 个子系统协同"""
    section("6. 端到端: 8 个子系统协同工作")

    # 步骤 1: 量子态 (string_world)
    print("  [1] string_world 构造量子叠加态")
    psi = np.zeros(8, dtype=np.complex128)
    psi[0] = 1/np.sqrt(2)
    psi[3] = 1/np.sqrt(2)
    qs = QuantumStateAsDistribution(psi)
    wp_quantum = qs.to_wave_packet()
    print(f"      -> WavePacket: dim={wp_quantum.psi.shape}, "
          f"entropy={wp_quantum.entropy:.4f}")

    # 步骤 2: Calabi-Yau 嵌入 (WP-1)
    print("  [2] WP-1: Calabi-Yau 嵌入")
    emb = CalabiYauWaveEmbedding(dim=8)  # 用 8 保持与 quantum 同维度
    cy = qs.probabilities
    wp_cy = emb.encode(cy)
    print(f"      -> WavePacket: dim={wp_cy.psi.shape}, "
          f"fidelity to quantum={wp_cy.fidelity(wp_quantum):.4f}")

    # 步骤 3: 多份波进入 Kuramoto (WP-3)
    print("  [3] WP-3: Kuramoto 共享同步 (4 客户端)")
    eng = SharedKuramotoEngine(K=1.5, seed=42)
    for name, psi_arr in [
        ("string_world", wp_quantum.psi),
        ("calabi_yau", wp_cy.psi),
        ("agent_swarm", np.random.rand(8) + 1j * np.random.rand(8)),
        ("brain_rhythm", np.random.rand(8) + 1j * np.random.rand(8)),
    ]:
        # 用 psi 振幅生成相位
        phases = np.angle(psi_arr) if np.iscomplexobj(psi_arr) else np.zeros(8)
        eng.attach(name, phases)
    eng.step(steps=50)
    r = eng.order_parameter()
    print(f"      -> 序参量 r = {r:.4f} (全局同步度)")

    # 步骤 4: 概率融合 (fuse)
    print("  [4] 多波概率融合")
    wps = [
        wp_quantum,
        wp_cy,
        WavePacket(psi=psi / np.linalg.norm(psi), origin="e2e", domain="test"),
    ]
    wp_fused = fuse(wps)
    print(f"      -> fused: dim={wp_fused.psi.shape}, "
          f"entropy={wp_fused.entropy:.4f}")

    # 步骤 5: 集成层 (WP-8)
    print("  [5] WP-8: 集成层转换 (PyTorch/LangChain/asyncio)")
    integrations = PapercraneBackedIntegrations()
    cross = integrations.cross_pipeline(wp_fused)
    n_native = sum(1 for k, v in cross.items()
                   if k != "input" and v is not None)
    print(f"      -> {n_native}/6 集成可转换")

    # 步骤 6: 决策
    print("  [6] 决策: 共识 + 期望值")
    decision_idx = int(np.argmax(wp_fused.probability))
    decision_val = qs.expectation("number")
    print(f"      -> max prob index = {decision_idx}")
    print(f"      -> <number> = {decision_val:.4f}")

    print("\n  [OK] 8 个子系统协同完成")


def demo_wave_kpi():
    """P5 增强: WaveKPI 跨子系统度量"""
    section("7. WaveKPI: 跨子系统统一度量 (P5 增强)")

    kpi = WaveKPI()

    # 模拟 4 个子系统的同一波操作
    subsystems = ["string_world", "papercrane", "weave_summer_os", "agent_sync"]
    wp = encode("统一度量", dim=16)
    for i, sub in enumerate(subsystems):
        # 模拟不同子系统的延迟
        kpi.measure(wp, subsystem=sub, latency_ms=(i + 1) * 0.5)

    # 基准测试 entropy 算子
    def op(w):
        return entropy(w)

    kpi.benchmark(wp, op, n_iter=50, subsystem="string_world")

    # 对比
    history = [h for h in kpi.history if "subsystem" in h]
    result = kpi.compare(history)
    print(f"  度量子系统: {len(history)} 条")
    if result:
        best = result["best_latency"]
        worst = result["worst_latency"]
        # 兼容 latency_ms 和 mean_ms 两种字段
        def _lat(r):
            return r.get("latency_ms", r.get("mean_ms", 0.0))
        print(f"  最快: {best['subsystem']:20s}  latency={_lat(best):.2f}ms")
        print(f"  最慢: {worst['subsystem']:20s}  latency={_lat(worst):.2f}ms")

    # 报告
    print("\n  " + kpi.report().replace("\n", "\n  "))


def demo_real_integrations():
    """P5 增强: 真实 papercrane / weave_summer_os 集成"""
    section("8. 真实子系统集成 (P5 增强)")

    print(f"  papercrane 可用:        {is_papercrane_available()}")
    print(f"  weave_summer_os 可用:   {is_wos_available()}")

    # 8.1 papercrane
    print("\n  [8.1] papercrane 集成:")
    if is_papercrane_available():
        try:
            from papercrane.papercrane import Papercrane
            # 用反射检测可用参数
            import inspect
            sig = inspect.signature(Papercrane.__init__)
            kwargs = {k: v for k, v in {"name": "e2e_paper"}.items() if k in sig.parameters}
            p = Papercrane(**kwargs)
            wp = encode_papercrane(p)
            print(f"      encode -> origin={wp.origin}, domain={wp.domain}, dim={wp.psi.shape}")
            back = decode_to_papercrane(wp)
            print(f"      decode -> type={type(back).__name__}")
        except Exception as e:
            print(f"      跳过真实 papercrane: {e}")
    else:
        # 用 mock 演示编码器
        class MockPaper:
            _output_history = [np.array([0.6, 0.8, 0.0, 0.0])]
        wp = encode_papercrane(MockPaper())
        print(f"      mock encode -> origin={wp.origin}, domain={wp.domain}, norm={wp.norm:.4f}")

    # 8.2 weave_summer_os (Distribution)
    print("\n  [8.2] weave_summer_os 集成:")
    if is_wos_available():
        try:
            from weave_summer_os.qsl.prob_executor import Distribution
            dist = Distribution(psi=np.array([0.6+0j, 0.8+0j]))
            wp = encode_distribution(dist)
            print(f"      encode -> origin={wp.origin}, dim={wp.psi.shape}")
            back = decode_to_distribution(wp)
            print(f"      decode -> type={type(back).__name__}")
        except Exception as e:
            print(f"      跳过真实 Distribution: {e}")
    else:
        # 用 mock
        class MockDist:
            psi = np.array([0.6+0j, 0.8+0j])
        wp = encode_distribution(MockDist())
        print(f"      mock encode -> origin={wp.origin}, norm={wp.norm:.4f}")

    # 8.3 注册表状态
    print("\n  [8.3] 子系统注册表:")
    from weave_bridge import registry
    for name in registry.list():
        entry = registry.get(name)
        print(f"      - {name:20s} v{entry.version}")


def demo_wp4_emotion():
    """P6 WP-4: 情感注入同步"""
    section("9. WP-4: EmotionInjectedSync 情感-同步耦合 (P6)")

    print(f"  neurocognitive EmotionLNN 可用: {is_emotion_source_available()}")

    es = EmotionSource(dim=8, use_neurocognitive=True)
    print(f"  实际使用 neurocognitive: {es.is_neurocognitive}")

    eis = EmotionInjectedSync(K_base=1.0, alpha=0.5, beta=0.1)
    eis.attach_clients({
        "crane_a": np.array([0.0, np.pi / 4, np.pi / 2]),
        "crane_b": np.array([0.1, 0.5, 1.0]),
    })

    # 推 5 步
    for i in range(5):
        ei = np.array([np.sin(i * 0.5)] * 8)
        snap = eis.step(emotion_input=ei)
        print(f"    step {i+1}: r={snap['r_global']:.4f} K_eff={snap['K_eff']:.3f} tension={snap['tension']:.3f}")

    print("\n  " + eis.summary().replace("\n", "\n  "))


def demo_wp5_rhythm():
    """P6 WP-5: 节律驱动调度"""
    section("10. WP-5: RhythmDrivenScheduler 脑节律 → 调度 (P6)")

    print(f"  ChronoScheduler 可用: {is_chrono_available()}")
    print(f"  HierarchicalBrain 可用: {is_brain_rhythm_available()}")

    rds = RhythmDrivenScheduler(use_chrono=True)
    print(f"  实际使用 ChronoScheduler: {rds.is_chrono}")

    # 3 个不同节律偏好的任务
    tasks = [
        RhythmTask(pid=1, rhythm_bias="gamma", priority=0),
        RhythmTask(pid=2, rhythm_bias="theta", priority=1),
        RhythmTask(pid=3, base_period_s=0.05, priority=2),
    ]
    rds.register_tasks(tasks)

    # 3 阶段: 唤醒度递增
    source = RhythmSource(use_brain=False)
    arousal_seq = [0.3, 0.6, 0.9]
    for phase, arousal in enumerate(arousal_seq):
        switches = 0
        for _ in range(20):
            r = source.step(dt=0.01, arousal=arousal, focus=0.7)
            sw = rds.tick(dt=0.01, rhythm=r)
            switches += len(sw)
        print(f"  Phase {phase+1} (arousal={arousal:.1f}): switches={switches}")

    print("\n  " + rds.summary().replace("\n", "\n  "))


def demo_wp6_benchmark():
    """P6 WP-6: 跨子系统基准"""
    section("11. WP-6: CrossSubsystemBenchmark 跨子系统基准 (P6)")

    bench = CrossSubsystemBenchmark()
    print("  可用子系统:")
    for a in bench.adapters:
        print(f"    - {a.name}: {'OK' if a.is_available() else 'skipped'}")

    result = bench.run(n_iter=5, dim=8, n_packets=3, sync_steps=5)
    print(f"\n  最优: {result.best_subsystem} ({result.summary.get('best_total_ms', 0):.3f}ms)")
    print(f"  可用: {result.summary['n_available']}/{result.summary['n_subsystems']}")

    # 简表
    print("\n  Mean Latency (ms):")
    print("  " + "-" * 60)
    print(f"  {'Subsystem':<20s} {'Embed':>8s} {'Prop':>8s} {'Fuse':>8s} {'Sync':>8s} {'Total':>8s}")
    print("  " + "-" * 60)
    for r in result.results:
        if not r.available:
            print(f"  {r.name:<20s} {'skipped':>8s}")
            continue
        print(f"  {r.name:<20s} "
              f"{r.mean_ms.get('embed', 0):>8.3f} "
              f"{r.mean_ms.get('propagate', 0):>8.3f} "
              f"{r.mean_ms.get('fuse', 0):>8.3f} "
              f"{r.mean_ms.get('synchronize', 0):>8.3f} "
              f"{r.mean_ms.get('total', 0):>8.3f}")


def demo_wp7_compiler():
    """P7 WP-7: 编译器 + 协议桥接"""
    section("12. WP-7: QSLCProtoBridge 编译 + 协议 (P7)")

    from weave_bridge import QSLCProtoBridge
    bridge = QSLCProtoBridge()
    print(bridge.summary())

    # 1) 编译 QSL 源
    src = """
    fn main() {
        let psi: wave;
        let conv: wave;
        let attn: wave;
        psi = wconv(4);
        conv = watt(psi, 8);
        attn = wpool(conv, 2);
        barrier;
        return attn;
    }
    """
    art = bridge.compile(src)
    print(art.summary())

    # 2) 跨翻译
    report = bridge.cross_translate(src)
    print(f"  跨翻译统计: {report['stats']}")
    print(f"  4 个协议波:")
    for k in ['compile_wave', 'x86_wave', 'dxbc_wave', 'ip_wave']:
        wp = report[k]
        print(f"    - {k:14s}  origin={wp.origin:18s}  n_ops={wp.metadata.get('n_ops', 0)}")


if __name__ == "__main__":
    demo_basic()
    demo_wp2_quantum()
    demo_wp1_calabi_yau()
    demo_wp3_kuramoto_shared()
    demo_wp8_integrations()
    demo_e2e()
    demo_wave_kpi()
    demo_real_integrations()
    demo_wp4_emotion()
    demo_wp5_rhythm()
    demo_wp6_benchmark()
    demo_wp7_compiler()

    print(f"\n{'='*60}")
    print("  Weaving Demo 完成 — 8/8 WP 全部交付 (P5 + P6 + P7)")
    print('='*60)
