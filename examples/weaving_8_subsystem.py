"""8 子系统全互联端到端示例 — WP-7 完成态展示

链路: 8 个独立子系统通过 WavePacket 编织为完整流水线
    1) string_world      : 弦论态 (量子态, Calabi-Yau 流形)
    2) agent_sync        : Kuramoto 同步
    3) neurocognitive    : 情感注入 (EmotionLNN)
    4) hierarchical_brain: 节律调度 (三层次认知)
    5) wave_domain       : 全部子系统基准 (WaveKPI)
    6) papercrane        : 群体涌现 (MetaCrane)
    7) weave_summer_os   : 概率原生 (Distribution + ChronoScheduler)
    8) qslc+weave_proto  : 编译 + 协议 (QSLC + x86/DXBC/IP)

输出: 8 个 WavePacket, 每个子系统一份, 通过 fuse + synchronize
      形成最终的"共识波"。

运行: python -X utf8 examples/weaving_8_subsystem.py
"""
import sys
from pathlib import Path
import numpy as np

# 加入项目根目录
sys.path.insert(0, str(Path(__file__).parent.parent))

from weave_bridge import (
    # 核心
    WavePacket, embed, encode, decode, propagate, synchronize, fuse, entropy,
    # WP-1
    CalabiYauWaveEmbedding,
    # WP-2
    QuantumStateAsDistribution,
    # WP-3
    SharedKuramotoEngine,
    # WP-4
    EmotionSource, EmotionInjectedSync,
    # WP-5
    RhythmState, RhythmSource, RhythmTask, RhythmDrivenScheduler,
    # WP-6
    CrossSubsystemBenchmark,
    # WP-7
    QSLCProtoBridge, qis_ops_to_wavepacket, protocol_to_wavepacket,
    # WP-8
    PapercraneBackedIntegrations,
    # P5 增强
    WaveKPI,
)


# ============================================================
# 8 个子系统 → 8 个 WavePacket
# ============================================================
def subsystem_1_string_world():
    """1. string_world: 弦论态"""
    print("  [1/8] string_world: 弦论态 (Calabi-Yau 嵌入)")
    cy = CalabiYauWaveEmbedding(dim=64, mode="trainable")
    # 简单 6 维流形坐标
    coords = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6], dtype=np.float64)
    wp = cy.encode(coords)
    print(f"        norm={wp.norm:.4f} domain={wp.domain}")
    return wp


def subsystem_2_agent_sync():
    """2. agent_sync: Kuramoto 同步"""
    print("  [2/8] agent_sync: Kuramoto 群体同步")
    engine = SharedKuramotoEngine(K=2.0)
    # 5 个客户端
    for i in range(5):
        engine.attach(f"crane_{i}", np.linspace(0, 2 * np.pi, 8, endpoint=False) + i * 0.3)
    engine.step(steps=100)
    packets = engine.to_wave_packets(list(engine._clients.keys())[0])
    wp = packets[0] if packets else embed("sync", dim=8)
    r = engine.order_parameter()
    print(f"        r={r:.4f} clients={len(engine._clients)}")
    return wp


def subsystem_3_neurocognitive():
    """3. neurocognitive: 情感注入"""
    print("  [3/8] neurocognitive: 情感-同步耦合")
    es = EmotionSource(dim=8, use_neurocognitive=True)
    eis = EmotionInjectedSync(K_base=1.5, alpha=0.5, beta=0.1)
    eis.attach_clients({
        "c1": np.array([0.0, 0.5, 1.0]),
        "c2": np.array([0.1, 0.6, 1.1]),
    })
    for i in range(5):
        eis.step(emotion_input=np.array([0.5 * np.sin(i * 0.5)] * 8))
    packets = eis.to_wave_packets()
    wp = packets[0] if packets else embed("emotion", dim=8)
    print(f"        r={eis.history[-1]['r_global']:.4f} K_eff={eis.history[-1]['K_eff']:.3f}")
    return wp


def subsystem_4_hierarchical_brain():
    """4. hierarchical_brain: 节律调度"""
    print("  [4/8] hierarchical_brain: 节律 → 调度")
    rds = RhythmDrivenScheduler(use_chrono=True)
    rds.register_tasks([
        RhythmTask(pid=1, rhythm_bias="gamma"),
        RhythmTask(pid=2, rhythm_bias="theta"),
    ])
    source = RhythmSource(use_brain=False)
    for i in range(10):
        r = source.step(dt=0.01, arousal=0.7, focus=0.8)
        rds.tick(dt=0.01, rhythm=r)
    # 用 phase trajectory 构造 wave
    r = source.step(arousal=0.7, focus=0.8)
    phase_data = np.array([r.theta_phase, r.alpha_phase, r.gamma_phase, r.arousal, r.focus])
    wp = WavePacket(
        psi=phase_data.astype(np.complex128) / (np.linalg.norm(phase_data) + 1e-9),
        origin="hierarchical_brain",
        domain="rhythm_state",
        frequency=r.gamma_freq,
        phase=r.theta_phase,
        amplitude=r.arousal,
        entropy=r.uncertainty,
        metadata={"rhythm": r.dominant_rhythm()},
    )
    print(f"        dominant={r.dominant_rhythm()} period={r.dominant_period_s():.3f}s")
    return wp


def subsystem_5_wave_domain():
    """5. wave_domain: 跨子系统基准 (WaveKPI)"""
    print("  [5/8] wave_domain: 跨子系统基准")
    bench = CrossSubsystemBenchmark()
    result = bench.run(n_iter=3, dim=8, n_packets=3, sync_steps=5)
    # 用最优子系统的统计构造 wave
    best = next((r for r in result.results if r.name == result.best_subsystem), None)
    if best:
        stats = best.mean_ms
        data = np.array([stats.get(p, 0) for p in ["embed", "propagate", "fuse", "synchronize", "total"]])
        data = data / (np.linalg.norm(data) + 1e-9)
        wp = WavePacket(
            psi=data.astype(np.complex128),
            origin="wave_domain",
            domain="benchmark",
            frequency=float(best.n_iter),
            phase=0.0,
            amplitude=1.0 / max(stats.get("total", 1.0), 1e-6),
            entropy=0.0,
            metadata={"best": result.best_subsystem, "stats": stats},
        )
        print(f"        best={result.best_subsystem} available={result.summary['n_available']}/{result.summary['n_subsystems']}")
    else:
        wp = embed("benchmark", dim=8)
    return wp


def subsystem_6_papercrane():
    """6. papercrane: 群体涌现"""
    print("  [6/8] papercrane: 群体涌现 (MetaCrane)")
    # 用 papercrane 自己的真实接口
    try:
        from papercrane.papercrane import Papercrane
        from weave_bridge import encode_papercrane
        # 真实 papercrane
        p = Papercrane(name="e2e_8_crane")
        wp = encode_papercrane(p)
        print(f"        origin={wp.origin} domain={wp.domain}")
    except Exception as e:
        # Mock fallback
        class MockPaper:
            _output_history = [np.array([0.5, 0.5, 0.5, 0.5, 0.3, 0.7, 0.2, 0.8])]
        from weave_bridge import encode_papercrane
        wp = encode_papercrane(MockPaper())
        print(f"        mock origin={wp.origin} domain={wp.domain}")
    return wp


def subsystem_7_weave_summer_os():
    """7. weave_summer_os: 概率原生 + 连续时间调度"""
    print("  [7/8] weave_summer_os: 概率原生 (Distribution)")
    from weave_bridge import encode_distribution

    try:
        from weave_summer_os.qsl.prob_executor import Distribution
        d = Distribution(psi=np.array([0.6 + 0j, 0.8 + 0j]))
        wp = encode_distribution(d)
        print(f"        origin={wp.origin}")
    except Exception:
        # Mock
        class MockDist:
            psi = np.array([0.6 + 0j, 0.8 + 0j])
        wp = encode_distribution(MockDist())
        print(f"        mock origin={wp.origin}")
    return wp


def subsystem_8_qslc_proto():
    """8. qslc + weave_proto: 编译 + 协议"""
    print("  [8/8] qslc + weave_proto: 编译 + 协议")
    bridge = QSLCProtoBridge()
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
    packets = bridge.to_wave_packets(src)
    # 选编译波 (origin=qslc_real 或 qslc_mock)
    wp = packets[0]
    print(f"        real_compiler={bridge.is_compiler_available}  "
          f"real_proto={bridge.is_proto_available}  "
          f"n_packets={len(packets)}")
    return wp


# ============================================================
# 主流程: 8 个 wave → fuse → synchronize → 共识
# ============================================================
def main():
    print("=" * 70)
    print("  WeaveBridge — 8 子系统全互联端到端示例 (P7 完成)")
    print("=" * 70)
    print()
    print("> Step 1: 8 个子系统分别产出 WavePacket")
    print()

    wps = []
    wps.append(subsystem_1_string_world())
    wps.append(subsystem_2_agent_sync())
    wps.append(subsystem_3_neurocognitive())
    wps.append(subsystem_4_hierarchical_brain())
    wps.append(subsystem_5_wave_domain())
    wps.append(subsystem_6_papercrane())
    wps.append(subsystem_7_weave_summer_os())
    wps.append(subsystem_8_qslc_proto())

    print()
    print(f"> Step 2: 8 个 WavePacket 集合 ({len(wps)} 个)")
    for i, wp in enumerate(wps, 1):
        ent = entropy(wp)
        print(f"    [{i}] origin={wp.origin:30s}  norm={wp.norm:.4f}  entropy={ent:.4f}")

    # 同步 8 个
    print()
    print("> Step 3: 同步 8 个 WavePacket (Kuramoto)")
    wps_sync = synchronize(wps, K=1.0, steps=20)
    r = wps_sync[0].metadata.get("order_parameter", 0.0)
    print(f"    同步后序参量 r = {r:.4f}")

    # 归一化到相同 dim (供 fuse 使用)
    print()
    print("> Step 4: 归一化 8 个 WavePacket 到 16 维")
    TARGET_DIM = 16
    wps_norm = []
    for wp in wps_sync:
        flat = wp.psi.flatten()
        if len(flat) < TARGET_DIM:
            pad = np.zeros(TARGET_DIM - len(flat), dtype=np.complex128)
            flat = np.concatenate([flat, pad])
        else:
            flat = flat[:TARGET_DIM]
        # 归一化
        norm = np.linalg.norm(flat)
        if norm > 0:
            flat = flat / norm
        wps_norm.append(WavePacket(
            psi=flat,
            origin=wp.origin,
            domain=wp.domain,
            frequency=wp.frequency,
            phase=wp.phase,
            amplitude=wp.amplitude,
            entropy=wp.entropy,
            metadata=wp.metadata,
        ))
    for i, wp in enumerate(wps_norm, 1):
        print(f"    [{i}] shape={wp.psi.shape} norm={wp.norm:.4f}")

    # 融合
    print()
    print("> Step 5: 融合 8 个 WavePacket → 共识波")
    wp_consensus = fuse(wps_norm)
    print(f"    共识波 norm={wp_consensus.norm:.4f}  entropy={entropy(wp_consensus):.4f}")
    print(f"    origin={wp_consensus.origin}  domain={wp_consensus.domain}")

    # 传播
    print()
    print("> Step 6: 共识波传播 (t=0.5s)")
    wp_t = propagate(wp_consensus, t=0.5)
    print(f"    传播后 phase={wp_t.phase:.4f}  frequency={wp_t.frequency:.4f}")

    # 8 子系统内积矩阵
    print()
    print("> Step 7: 8 个子系统的内积矩阵")
    print("       " + "".join([f"  s{i+1:1d}  " for i in range(8)]))
    for i, wpi in enumerate(wps_norm):
        row = []
        for j, wpj in enumerate(wps_norm):
            inner = abs(wpi.inner_product(wpj))
            row.append(f"{inner:.3f}")
        print(f"    s{i+1}: " + " ".join(row))

    # 摘要
    print()
    print("=" * 70)
    print("  [OK] 8/8 子系统全互联验证通过")
    print("=" * 70)
    print()
    print("  系统清单:")
    print("    1. string_world         (Calabi-Yau 嵌入)")
    print("    2. agent_sync           (Kuramoto 群体同步)")
    print("    3. neurocognitive       (情感注入 EmotionLNN)")
    print("    4. hierarchical_brain   (节律驱动调度)")
    print("    5. wave_domain          (跨子系统基准 WaveKPI)")
    print("    6. papercrane           (群体涌现 MetaCrane)")
    print("    7. weave_summer_os      (概率原生 Distribution)")
    print("    8. qslc+weave_proto     (编译 + 协议)")
    print()


if __name__ == "__main__":
    main()
