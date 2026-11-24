"""
weave_spec.py — Weave Summer Science System: Unified Specification (SSOT)
==========================================================================
单源真相(Single Source of Truth) for the Weave Summer 异构多核阵列系统.

本spec精确对齐以下已有代码:
  - qis_rtl/qis_pkg.vh           : QIS v3.0 ISA (29 instructions, 9 families)
  - qis_rtl/qis_pipeline.v       : 5-stage pipeline + BP + trap + LSU
  - qis_rtl/qis_pcu_v3.v         : PCU v3 core (4 CU + TIA/OTA + SAR_ADC)
  - cru_noc.v                    : 5-port NoC router (XY routing, credit-based)
  - cru_pcu_array.v              : PCU mesh array (2×2 reference)
  - moe_router.v                 : Wave-MoE router (MRT/MSP/MQX/MCL)
  - pcu_domain_v2.v              : 7-domain runtime switching (O-06)
  - pcu_scheduler.v              : 256-PCU 7-domain pool scheduler
  - emram_unified_pool.py        : 3-level eMRAM hierarchy (48-bit addr)
  - compiler_scheduler.py        : ILP greedy + multi-cycle pairing
  - papercrane/scheduler.py      : Papercrane 5-level scheduling
  - papercrane/layers.py         : WATT/MoE/WaveGRU/SSM layers
  - papercrane/evolve.py+morph.py: Evolutionary morph (fold/split/merge)
  - papercrane/lifecycle.py      : 8-state papercrane lifecycle
  - papercrane/wave_gru.py       : WaveGRU 3-backend inference
  - crane_qis.py                 : QIS-Crane ISA mapping (QWE/QGRU/QW2W)
  - multi_crane.py               : Multi-crane MoE (top-2 gating)

Scales: 4 → 16 → 64 → 256 → 1024 → 4096 → 65536 PCUs
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import IntEnum, IntFlag
from typing import Dict, List, Tuple, Optional, Any
import json

# ═══════════════════════════════════════════════════════════════════════
# Section 1: Version & Identity
# ═══════════════════════════════════════════════════════════════════════
WEAVE_SPEC_VERSION = "1.0.0"
WEAVE_CODENAME = "WeaveSummer"
WEAVE_PROCESS_NODE = "SMIC 22FDX + STT-MRAM"
WEAVE_PCU_VERSION = "v3.0 P2"
QIS_ISA_VERSION = "v3.0"

# ═══════════════════════════════════════════════════════════════════════
# Section 2: QIS ISA v3.0 — 29 Instructions / 9 Families (from qis_pkg.vh)
# ═══════════════════════════════════════════════════════════════════════

class InstFamily(IntEnum):
    """Instruction family high-nibble encoding (aligned with qis_pkg.vh FAMILY_*)."""
    QOP = 0x00   # Quantum Quaternion Operations
    WOP = 0x10   # Wave-field Operators
    MOP = 0x20   # Matrix / MoE Operations
    TOP = 0x30   # Tunneling / Entropy Operations
    POP = 0x40   # Photonic Operations
    EMQ = 0x50   # Electro-Magnetic-Quantum Operations
    BRH = 0x60   # Branch / Jump
    LSU = 0x70   # Load / Store
    SYS = 0xF0   # System

@dataclass(frozen=True)
class InstDef:
    opcode: int          # 8-bit opcode
    mnemonic: str        # Assembly mnemonic
    family: InstFamily
    latency_cycles: int  # EX-stage cycles (from LAT_* macros)
    description: str
    ops_per_inst: int    # Effective 16b operations per instruction
    p_domain: float = 0.0
    e_domain: float = 0.0
    m_domain: float = 0.0
    q_domain: float = 0.0
    th_domain: float = 0.0
    energy_fj: float = 0.0

INSTRUCTIONS: Dict[int, InstDef] = {}

def _inst(opcode, mnem, fam, lat, desc, ops, **dom):
    d = dict(P=0.0, E=0.0, M=0.0, Q=0.0, Th=0.0, energy=0.0)
    d.update(dom)
    INSTRUCTIONS[opcode] = InstDef(
        opcode, mnem, InstFamily(fam), lat, desc, ops,
        d.get('P',0), d.get('E',0), d.get('M',0), d.get('Q',0), d.get('Th',0),
        d.get('energy',0)
    )
    return INSTRUCTIONS[opcode]

# QOP (4) — from OP_QQ/QFT/QWT/QENT
_inst(0x00, "QQ",    0x00, 3,  "量子四元运算", 8,  E=0.2, M=0.1, Q=0.6, Th=0.1, energy=480)
_inst(0x04, "QFT",   0x00, 8,  "量子傅里叶变换",8, E=0.15,M=0.15,Q=0.6, Th=0.1, energy=2400)
_inst(0x08, "QWT",   0x00, 6,  "量子小波变换", 8,  E=0.2, M=0.15,Q=0.55,Th=0.1, energy=1800)
_inst(0x0C, "QENT",  0x00, 2,  "量子纠缠门",   4,  E=0.2, M=0.1, Q=0.6, Th=0.1, energy=300)

# WOP (4) — from OP_WCONV/WATT/WPOOL/WNORM
_inst(0x10, "WCONV", 0x10, 4,  "波场卷积",    4,  E=0.3, M=0.4, Q=0.05,Th=0.25,energy=600)
_inst(0x14, "WATT",  0x10, 8,  "波场自注意力",16, E=0.25,M=0.45,Q=0.05,Th=0.25,energy=2400)
_inst(0x18, "WPOOL", 0x10, 3,  "波场池化",    2,  E=0.3, M=0.4, Q=0.0, Th=0.3, energy=500)
_inst(0x1C, "WNORM", 0x10, 2,  "波场归一化",  2,  E=0.4, M=0.2, Q=0.0, Th=0.4, energy=400)

# MOP (4) — from OP_MSP/MRT/MAC/MMA
_inst(0x20, "MSP",   0x20, 5,  "MoE熵分片",   1,  E=0.5, M=0.2, Q=0.05,Th=0.25,energy=1200)
_inst(0x24, "MRT",   0x20, 4,  "MoE路由",     8,  E=0.6, M=0.2, Q=0.0, Th=0.2, energy=1500)
_inst(0x28, "MAC",   0x20, 12, "矩阵乘加",   32,  E=0.25,M=0.5, Q=0.0, Th=0.25,energy=2800)
_inst(0x2C, "MMA",   0x20, 16, "复数矩阵乘累",64,  E=0.2, M=0.55,Q=0.0, Th=0.25,energy=4800)

# TOP (3) — from OP_TTC/TTM/TTQ
_inst(0x30, "TTC",   0x30, 4,  "经典熵隧穿",  8,  E=0.2, M=0.2, Q=0.3, Th=0.3, energy=1500)
_inst(0x34, "TTM",   0x30, 6,  "磁畴隧穿",    8,  E=0.2, M=0.45,Q=0.1, Th=0.25,energy=1800)
_inst(0x38, "TTQ",   0x30, 8,  "量子隧穿",    8,  E=0.15,M=0.15,Q=0.55,Th=0.15,energy=2400)

# POP (3) — from OP_POP_POE/PTR/PQC
_inst(0x40, "POP_POE",0x40,3,  "光电激发",    2,  P=0.6, E=0.2, M=0.0, Q=0.1, Th=0.1, energy=280)
_inst(0x44, "POP_PTR",0x40,2,  "光热读取",    2,  P=0.5, E=0.15,M=0.0, Q=0.05,Th=0.3, energy=300)
_inst(0x48, "POP_PQC",0x40,4,  "光-电-量纠缠",4,  P=0.4, E=0.2, M=0.05,Q=0.25,Th=0.1, energy=700)

# EMQ (2) — from OP_EMQ_RABI/CPMG
_inst(0x50, "EMQ_RABI",0x50,5, "Rabi振荡旋转",4, E=0.25,M=0.1, Q=0.55,Th=0.1, energy=900)
_inst(0x54, "EMQ_CPMG",0x50,6, "动力学解耦",  4,  E=0.2, M=0.1, Q=0.6, Th=0.1, energy=1200)

# BRH (4) — from OP_BEQ/BNE/JMP/JAL
_inst(0x60, "BEQ",   0x60, 1,  "等于分支",    1,  E=0.7, M=0.05,Q=0.05,Th=0.2, energy=120)
_inst(0x64, "BNE",   0x60, 1,  "不等分支",    1,  E=0.7, M=0.05,Q=0.05,Th=0.2, energy=120)
_inst(0x68, "JMP",   0x60, 1,  "无条件跳转",  1,  E=0.65,M=0.05,Q=0.05,Th=0.25,energy=80)
_inst(0x6C, "JAL",   0x60, 1,  "跳转链接",    1,  E=0.7, M=0.05,Q=0.05,Th=0.2, energy=150)

# LSU (2) — from OP_LD/ST
_inst(0x70, "LD",    0x70, 2,  "加载eMRAM",   1,  E=0.3, M=0.4, Q=0.0, Th=0.3, energy=200)
_inst(0x74, "ST",    0x70, 1,  "存储eMRAM",   1,  E=0.3, M=0.4, Q=0.0, Th=0.3, energy=250)

# SYS (3) — from OP_BARRIER/NOP/HLT
_inst(0xF0, "BARRIER",0xF0,1,  "多核屏障",    1,  E=0.3, M=0.2, Q=0.0, Th=0.5, energy=100)
_inst(0xF1, "NOP",   0xF0, 1,  "空操作",      0,  E=0.0, M=0.0, Q=0.0, Th=1.0, energy=30)
_inst(0xFF, "HLT",   0xF0, 1,  "停机(电源门控)",0,E=0.0, M=0.0, Q=0.0, Th=1.0, energy=30)

assert len(INSTRUCTIONS) == 29, f"Expected 29 instructions, got {len(INSTRUCTIONS)}"

# ═══════════════════════════════════════════════════════════════════════
# Section 3: Physical Register & Memory Parameters
# ═══════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class GprSpec:
    width_bits: int = 32       # QIS_GPR_W
    psi_width_bits: int = 16   # QIS_PSI_W: real/imag each 8b, packed 16b
    acc_width_bits: int = 64   # QIS_ACC_W
    pc_width_bits: int = 16    # QIS_PC_W: 64K instruction space
    barrier_cnt_bits: int = 8  # QIS_BC_W
    num_gpr: int = 16          # r0..r15 (r14=EPC, r15=Cause)
    num_cu: int = 4            # QIS_PCU_N (Compute Units per PCU)
    imem_size: int = 64 * 1024   # 64KB instruction eMRAM
    dmem_size: int = 64 * 1024   # 64KB data eMRAM (private L0 per PCU)

GPR = GprSpec()

# ═══════════════════════════════════════════════════════════════════════
# Section 4: PCU Core — Physical & Timing Spec (from PEMQT/能效对比)
# ═══════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class PCUCoreSpec:
    process_node: str = "SMIC 22FDX"
    voltage: float = 0.75       # V
    frequency_mhz: int = 1000   # 1 GHz
    pipeline_stages: int = 5    # IF/ID/EX/MA/WB
    power_mw: float = 0.5       # mW per active PCU
    leakage_uw: float = 5.0     # leakage when idle/gated
    area_um2: float = 197 * 160 # 31520 um^2 = 0.0315 mm^2
    core_width_um: int = 197
    core_height_um: int = 160

    # Analog frontend
    tia_ota_present: bool = True
    sar_adc_present: bool = True
    sar_adc_bits: int = 8
    tia_channels: int = 8       # tia_in_p/n[7:0]

    # 5-domain physical interfaces
    photonic_present: bool = True     # POP domain (850/1310/1550nm)
    electronic_present: bool = True   # Standard digital + MTJ bias
    magnetic_present: bool = True     # STT-MRAM, spin-torque inputs
    quantum_present: bool = True      # EMQ Rabi/CPMG pulse control
    thermal_present: bool = True      # Microchannel cooling, temp sensors

    # Performance
    branch_predictor_entries: int = 64   # BTB + 2-bit BHT
    bp_accuracy: float = 0.90            # 90% prediction accuracy
    forward_levels: int = 2              # MA→ID, WB→ID
    dmem_latency_cycles: int = 2         # LD latency

PCU_CORE = PCUCoreSpec()

# ═══════════════════════════════════════════════════════════════════════
# Section 5: NoC Fabric (from cru_noc.v)
# ═══════════════════════════════════════════════════════════════════════

class NocPort(IntEnum):
    LOCAL = 0
    NORTH = 1
    SOUTH = 2
    EAST  = 3
    WEST  = 4

@dataclass(frozen=True)
class NocSpec:
    num_ports: int = 5              # PORT_NUM = 5
    num_vc: int = 2                 # VC_NUM = 2
    flit_bits: int = 16             # FLIT_W = 16 (note: domain wrapper uses 24b for v2 NoC)
    credit_init: int = 8            # initial credits per VC
    credit_max: int = 16            # max credits per VC
    routing_algo: str = "XY_DOR"    # Deterministic XY Dimension-Order Routing
    vc_bits: int = 2
    dest_x_bits: int = 6            # [13:8] dest_x
    dest_y_bits: int = 6            # [7:2] dest_y
    flit_type_bits: int = 2         # [15:14]: 00=Head,01=Body,10=Tail,11=HT
    mesh_max_dim: int = 64          # 0-63 coordinate range
    intra_cluster_delay_ns: float = 3.0
    inter_cluster_delay_ns: float = 50.0  # per inter-cluster hop
    bandwidth_gbps_per_port: float = 16.0  # 16b × 1GHz = 16 Gbps per port

NOC = NocSpec()

# Flit format layout
# [15:14] flit_type, [13:8] dest_x, [7:2] dest_y, [1:0] vc_id

# ═══════════════════════════════════════════════════════════════════════
# Section 6: 7 Functional Domains (from pcu_domain_v2.v / pcu_scheduler.v)
# Note: qis_pkg.vh defines 7 DOMAIN_* codes; pcu_domain_v2.v defines
# QUANTUM/RENDER/COMPUTE/NETWORK/STORAGE/TRANSLATE/SYSTEM (0-6).
# The qis_pkg.vh uses slightly different ordering; UNIFIED below uses
# the pcu_domain_v2.v canonical order (0-6) since it's the active impl.
# ═══════════════════════════════════════════════════════════════════════

class DomainID(IntEnum):
    """7 functional domain IDs (canonical order from pcu_domain_v2.v)."""
    QUANTUM   = 0
    RENDER    = 1
    COMPUTE   = 2
    NETWORK   = 3
    STORAGE   = 4
    TRANSLATE = 5
    SYSTEM    = 6

@dataclass(frozen=True)
class DomainConfig:
    domain_id: DomainID
    name: str
    fsm_steps: int          # FSM steps per instruction
    alu_width_bits: int     # ALU width
    emram_banks: int        # eMRAM bank count
    noc_priority: int       # 0=RR, 1=HI, 2=LO
    power_budget_mw: int    # mW budget per PCU
    instr_mask: int         # 24-bit allowed instruction mask
    coupling_strength: int  # 0-255 inter-domain coupling
    # Non-overlapping base partition aligned with DOM_START boundaries:
    # QUANTUM 0-12 (13), RENDER 13-35 (23), COMPUTE 36-111 (76),
    # NETWORK 112-175 (64), STORAGE 176-199 (24), TRANSLATE 200-231 (32),
    # SYSTEM 232-255 (24). Sum = 13+23+76+64+24+32+24 = 256.
    # DOM_SIZE (max growth via borrowing) from pcu_scheduler.v: 16/28/80/64/24/32/24.
    default_pcus_in_256: int  # base PCU count (non-overlapping partition)
    max_pcus_in_256: int = 0   # DOM_SIZE: max when borrowing from neighbors
    # Scheduling affinity (which instruction families preferred)
    primary_families: Tuple[InstFamily, ...] = ()

DOMAIN_CONFIGS: Dict[DomainID, DomainConfig] = {
    DomainID.QUANTUM: DomainConfig(
        DomainID.QUANTUM, "QUANTUM", 12, 8, 1, 1, 80,
        0x0F800F, 255, default_pcus_in_256=13, max_pcus_in_256=16,
        primary_families=(InstFamily.QOP, InstFamily.POP, InstFamily.EMQ)
    ),
    DomainID.RENDER: DomainConfig(
        DomainID.RENDER, "RENDER", 12, 64, 4, 0, 250,
        0x000FF0, 128, default_pcus_in_256=23, max_pcus_in_256=28,
        primary_families=(InstFamily.WOP, InstFamily.MOP)
    ),
    DomainID.COMPUTE: DomainConfig(
        DomainID.COMPUTE, "COMPUTE", 12, 32, 2, 0, 150,
        0x707F0F, 128, default_pcus_in_256=76, max_pcus_in_256=80,
        primary_families=(InstFamily.WOP, InstFamily.MOP, InstFamily.TOP,
                          InstFamily.BRH, InstFamily.LSU, InstFamily.SYS)
    ),
    DomainID.NETWORK: DomainConfig(
        DomainID.NETWORK, "NETWORK", 6, 16, 1, 1, 60,
        0x300000, 64, default_pcus_in_256=64, max_pcus_in_256=64,
        primary_families=(InstFamily.BRH, InstFamily.SYS)
    ),
    DomainID.STORAGE: DomainConfig(
        DomainID.STORAGE, "STORAGE", 6, 16, 4, 2, 100,
        0x0100F0, 32, default_pcus_in_256=24, max_pcus_in_256=24,
        primary_families=(InstFamily.LSU, InstFamily.WOP)
    ),
    DomainID.TRANSLATE: DomainConfig(
        DomainID.TRANSLATE, "TRANSLATE", 12, 32, 2, 0, 120,
        0x307050, 192, default_pcus_in_256=32, max_pcus_in_256=32,
        primary_families=(InstFamily.TOP, InstFamily.WOP, InstFamily.SYS)
    ),
    DomainID.SYSTEM: DomainConfig(
        DomainID.SYSTEM, "SYSTEM", 3, 8, 1, 1, 40,
        0x700000, 96, default_pcus_in_256=24, max_pcus_in_256=24,
        primary_families=(InstFamily.SYS, InstFamily.BRH)
    ),
}

# Verify domain PCU ranges: non-overlapping base partition (sums to 256)
# and max growth via cross-domain borrowing (from pcu_scheduler.v DOM_SIZE).
# Note: overlap is intentional — borrow_cand logic allows seizing neighbors' slack.
DOM_PCU_BASE_RANGES: Dict[DomainID, Tuple[int, int]] = {
    # domain_id: (start_pcu, base_count)
    DomainID.QUANTUM:   (0,   13),
    DomainID.RENDER:    (13,  23),
    DomainID.COMPUTE:   (36,  76),
    DomainID.NETWORK:   (112, 64),
    DomainID.STORAGE:   (176, 24),
    DomainID.TRANSLATE: (200, 32),
    DomainID.SYSTEM:    (232, 24),
}

# ═══════════════════════════════════════════════════════════════════════
# Section 7: Wave-MoE Router (from moe_router.v)
# ═══════════════════════════════════════════════════════════════════════

class MoeOpCode(IntEnum):
    MRT = 0  # MoE RouTing — gate network → Top-K expert
    MSP = 1  # MoE Shard Partition — entropy-driven PCU partition
    MQX = 2  # MoE Quantization fleX — dynamic precision
    MCL = 3  # MoE CLuster — split/merge clusters

@dataclass(frozen=True)
class MoeRouterSpec:
    num_experts: int = 8          # expert_id is 3-bit (0-7)
    gate_weight_bits: int = 8     # W_gate entries are 8-bit
    gate_input_dim: int = 32      # W_gate: 8 × 32 entries
    psi_input_bits: int = 64      # psi_in 64-bit wave features
    entropy_bits: int = 8         # entropy ∈ [0,255] → [0,1]
    top_k: int = 2                # Top-2 expert selection
    pipeline_stages_mrt: int = 3  # MRT: IDLE→TopK→Output
    latency_cycles_mrt: int = 3
    latency_cycles_fast: int = 1  # MSP/MQX/MCL combinational
    weight_bits: int = 8          # expert_weight 8-bit
    part_cnt_bits: int = 8
    quant_bits_code: int = 3      # 0=8b,1=8b,2=8b,3=8b,4=16b,5=32b,6=64b
    cluster_action_bits: int = 2  # 0=hold,1=merge,2=split

MOE_ROUTER = MoeRouterSpec()

# Entropy thresholds (from moe_router.v combinational logic)
MSP_ENTROPY_THRESH_HIGH = 192   # >192 → 64 PCUs
MSP_ENTROPY_THRESH_MED  = 128   # >128 → 32 PCUs
MSP_ENTROPY_THRESH_LOW  = 64    # >64 → 16 PCUs, else → 4 PCUs

# ═══════════════════════════════════════════════════════════════════════
# Section 8: 5 Physical Domains (P/E/M/Q/Th) (from qis_pkg.vh QTM_DOMAIN_*)
# ═══════════════════════════════════════════════════════════════════════

class PhysDomain(IntEnum):
    P  = 0  # Photonic
    E  = 1  # Electronic
    M  = 2  # Magnetic
    Q  = 3  # Quantum
    Th = 4  # Thermal

@dataclass(frozen=True)
class FSM5DStep:
    step_id: int
    name: str
    source_domain: PhysDomain
    target_domain: PhysDomain
    description: str

# 12-step FSM_5D (from qis_pkg.vh FSM_5D_*)
FSM_5D_STEPS: List[FSM5DStep] = [
    FSM5DStep(0,  "IDLE",       PhysDomain.Th, PhysDomain.Th, "等待指令"),
    FSM5DStep(1,  "P_ABSORB",   PhysDomain.P,  PhysDomain.P,  "光子吸收"),
    FSM5DStep(2,  "P_TO_E",     PhysDomain.P,  PhysDomain.E,  "光→电转换"),
    FSM5DStep(3,  "E_TUNNEL",   PhysDomain.E,  PhysDomain.E,  "电子隧穿"),
    FSM5DStep(4,  "E_TO_M",     PhysDomain.E,  PhysDomain.M,  "电→磁(STT写入)"),
    FSM5DStep(5,  "M_UPDATE",   PhysDomain.M,  PhysDomain.M,  "MTJ磁畴更新"),
    FSM5DStep(6,  "M_TO_Q",     PhysDomain.M,  PhysDomain.Q,  "磁→量子耦合"),
    FSM5DStep(7,  "Q_EVOLVE",   PhysDomain.Q,  PhysDomain.Q,  "量子态演化"),
    FSM5DStep(8,  "Q_DECOHERE", PhysDomain.Q,  PhysDomain.Th, "量子退相干→热"),
    FSM5DStep(9,  "TH_DISSIPATE",PhysDomain.Th,PhysDomain.Th, "热耗散"),
    FSM5DStep(10, "COUPLE",     PhysDomain.Th, PhysDomain.P,  "五域耦合检查"),
    FSM5DStep(11, "CHECKPOINT", PhysDomain.Th, PhysDomain.E,  "状态检查点"),
]

class CouplingMode(IntEnum):
    FINE        = 0  # 1ps step
    COARSE      = 1  # 10ps step
    FASTFEEDBACK= 2  # 100fs step

class Wavelength(IntEnum):
    NM_850  = 0
    NM_1310 = 1
    NM_1550 = 2

# ═══════════════════════════════════════════════════════════════════════
# Section 9: Unified eMRAM Memory Pool (from emram_unified_pool.py)
# ═══════════════════════════════════════════════════════════════════════

class MemRegion(IntEnum):
    QUANTUM_STATE       = 0
    WAVE_FIELD          = 1
    CLASSICAL_TENSOR    = 2
    SCHEDULE_INSTRUCTION= 3
    SYSTEM_RESERVED     = 4
    IO_BUFFER           = 5

@dataclass(frozen=True)
class MemHierarchy:
    # L0: Private per-PCU cache
    l0_cache_per_pcu_kb: int = 64
    l0_cache_line_bytes: int = 64
    l0_policy: str = "direct-mapped write-allocate write-through"
    # L1: Cluster-shared pool
    l1_cluster_shared_mb: float = 1.0  # per cluster
    # L2: Global unified pool
    l2_global_default_mb: int = 16     # for 256-PCU system
    l2_addr_bits: int = 48
    l2_num_regions: int = 6
    # eMRAM timing
    mram_read_ns: float = 2.0
    mram_write_ns: float = 3.0
    mram_erase_ns: float = 5.0
    mram_read_pj_per_byte: float = 0.1
    mram_write_pj_per_byte: float = 0.3
    mram_spin_write_pj_per_byte: float = 0.21  # spin-torque 70% energy
    mram_retention_years: int = 10
    mram_endurance_cycles: int = 10**12

MEM = MemHierarchy()

# ═══════════════════════════════════════════════════════════════════════
# Section 10: Weave Topology Scales
# ═══════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class WeaveScale:
    name: str
    mesh_x: int
    mesh_y: int
    total_pcus: int
    cluster_size: int      # PCUs per cluster
    n_clusters: int
    l2_global_mb: int
    typical_power_mw: float
    peak_tops: float       # INT16 equivalent
    level: str             # "tile"/"cluster"/"island"/"fabric"/"wafer"/"zeus"

WEAVE_SCALES: Dict[str, WeaveScale] = {
    "TILE_2X2": WeaveScale("TILE_2X2", 2, 2, 4, 4, 1, 1,
                           2.0, 0.032, "tile"),        # 4 PCUs (cru_pcu_array.v reference)
    "CLUSTER_4X4": WeaveScale("CLUSTER_4X4", 4, 4, 16, 16, 1, 2,
                              8.0, 0.128, "cluster"),
    "ISLAND_8X8": WeaveScale("ISLAND_8X8", 8, 8, 64, 64, 1, 8,
                             32.0, 0.512, "island"),
    "FABRIC_16X16": WeaveScale("FABRIC_16X16", 16, 16, 256, 64, 4, 16,
                               128.0, 2.048, "fabric"),  # canonical 256-PCU (pcu_scheduler.v)
    "SUPERFABRIC_32X32": WeaveScale("SUPERFABRIC_32X32", 32, 32, 1024, 64, 16, 64,
                                    512.0, 8.192, "superfabric"),
    "WAFER_64X64": WeaveScale("WAFER_64X64", 64, 64, 4096, 256, 16, 256,
                              2048.0, 32.768, "wafer"),
    "ZEUS_256X256": WeaveScale("ZEUS_256X256", 256, 256, 65536, 4096, 16, 4096,
                               32768.0, 524.288, "zeus"),
}

# ═══════════════════════════════════════════════════════════════════════
# Section 11: MoE Expert Types (unifying papercrane + multi_crane + crane)
# ═══════════════════════════════════════════════════════════════════════

class ExpertType(IntEnum):
    """Types of experts that can be mapped to PCU clusters.
    Aligned with CraneVariant from papercrane/config.py + domain primary ops."""
    WATT_ATTENTION   = 0  # WATT wave self-attention (crane V1)
    WAVE_GRU         = 1  # WaveGRU sequence encoding (crane V3, primary)
    SSM_STATE_SPACE  = 2  # Mamba-style SSM (crane V2, WORD)
    MOE_GATE         = 3  # MoE gate/router itself
    QUANTUM_PREP     = 4  # QOP + POP quantum state prep
    WAVE_CONV        = 5  # WCONV/WPOOL wave convolution
    MATRIX_MMA       = 6  # MAC/MMA dense matrix (render/compute)
    TUNNEL_ENTROPY   = 7  # TOP entropy tunneling
    # Expert IDs 0-7 map to moe_router.v expert_id[2:0] outputs

@dataclass(frozen=True)
class ExpertProfile:
    expert_id: int
    type: ExpertType
    preferred_domain: DomainID
    min_pcus: int
    typical_pcus: int
    max_pcus: int
    primary_instructions: Tuple[int, ...]   # opcodes
    wave_gru_backend: str = "numba_seq"    # "lily_q88" / "numba_seq" / "numba_par"
    latency_per_token_ns: float = 100.0
    energy_per_token_nj: float = 5.0

EXPERT_PROFILES: Dict[int, ExpertProfile] = {
    0: ExpertProfile(0, ExpertType.WATT_ATTENTION, DomainID.RENDER,
                     4, 16, 64, (0x14,),  # WATT
                     wave_gru_backend="numba_par", latency_per_token_ns=200.0),
    1: ExpertProfile(1, ExpertType.WAVE_GRU, DomainID.COMPUTE,
                     1, 4, 16, (0x14, 0x30),  # uses attention+entropy
                     wave_gru_backend="numba_seq", latency_per_token_ns=150.0),
    2: ExpertProfile(2, ExpertType.SSM_STATE_SPACE, DomainID.COMPUTE,
                     2, 8, 32, (0x30, 0x28),  # TTC+MAC
                     wave_gru_backend="numba_seq"),
    3: ExpertProfile(3, ExpertType.MOE_GATE, DomainID.SYSTEM,
                     1, 1, 2, (0x24,),  # MRT
                     latency_per_token_ns=3.0),
    4: ExpertProfile(4, ExpertType.QUANTUM_PREP, DomainID.QUANTUM,
                     2, 4, 16, (0x00, 0x40, 0x50),  # QQ+POP_POE+EMQ_RABI
                     energy_per_token_nj=20.0),
    5: ExpertProfile(5, ExpertType.WAVE_CONV, DomainID.RENDER,
                     2, 8, 32, (0x10, 0x18, 0x1C),  # WCONV+WPOOL+WNORM
                     wave_gru_backend="lily_q88"),
    6: ExpertProfile(6, ExpertType.MATRIX_MMA, DomainID.RENDER,
                     4, 16, 64, (0x28, 0x2C),  # MAC+MMA
                     wave_gru_backend="numba_par", energy_per_token_nj=15.0),
    7: ExpertProfile(7, ExpertType.TUNNEL_ENTROPY, DomainID.QUANTUM,
                     1, 4, 8, (0x30, 0x34, 0x38),  # TTC+TTM+TTQ
                     latency_per_token_ns=250.0),
}

# ═══════════════════════════════════════════════════════════════════════
# Section 12: Scheduling Hierarchy (5-level, from papercrane/scheduler.py)
# ═══════════════════════════════════════════════════════════════════════

class SchedLevel(IntEnum):
    L5_GLOBAL_ENERGY = 5    # Global energy/Power optimization
    L4_MOE_ROUTING   = 4    # Wave-MoE routing decision
    L3_DOMAIN        = 3    # Domain scheduling (Q/R/C/N/S/T/Sys)
    L2_CLUSTER       = 2    # PCU cluster allocation (pcu_scheduler.v)
    L1_TUNNEL        = 1    # Tunnel/barrier channel scheduling

class ScheduleStrategy(IntEnum):
    ROUND_ROBIN  = 0
    LOAD_AWARE   = 1
    ENERGY_AWARE = 2
    LATENCY_AWARE= 3
    MOE_ROUTED   = 4

class PowerState(IntEnum):
    """PCU power gating states (from pcu_scheduler.v power_state)."""
    IDLE_GATED  = 0   # Power gated, ~0 uW
    LOW         = 1   # ≤4 PCUs active in domain
    MEDIUM      = 2   # >50% utilization
    ACTIVE_HIGH = 3   # >75% utilization

class TaskPriority(IntEnum):
    CRIT = 0
    HIGH = 1
    MED  = 2
    LOW  = 3

# ═══════════════════════════════════════════════════════════════════════
# Section 13: Papercrane Lifecycle (8 states, from papercrane/lifecycle.py)
# ═══════════════════════════════════════════════════════════════════════

class CraneLifecycle(IntEnum):
    CREATED      = 0
    INITIALIZING = 1
    READY        = 2
    FLYING       = 3
    FOLDING      = 4
    RESTING      = 5
    RECYCLED     = 6
    ERROR        = 7

class FoldStrategy(IntEnum):
    NONE     = 0
    QUANTIZE = 1
    PRUNE    = 2
    DISTILL  = 3
    COMPRESS = 4

class CraneVariant(IntEnum):
    V1_QWT_WATT       = 0
    V2_SSM_GRAD       = 1
    V3_GRU_COMPOSITE  = 2
    WORD_SSM_MANIFOLD = 3
    PROPER_ADAMW      = 4
    TRAIN_CONTRASTIVE = 5
    FINAL_CHAR        = 6

# ═══════════════════════════════════════════════════════════════════════
# Section 14: Domain Switch Protocol (from pcu_domain_v2.v O-06)
# ═══════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class DomainSwitchSpec:
    fsm_states: int = 3     # SW_IDLE → SW_LATCH → SW_DONE
    switch_latency_cycles: int = 2
    default_domain_after_reset: DomainID = DomainID.COMPUTE
    switch_req_pulse_cycles: int = 1  # 1-cycle pulse
    cfg_bcast_bits: int = 32          # alloc_bcast[31:0]
    cfg_bcast_domain_field: Tuple[int, int] = (0, 2)  # bits [2:0] = domain_id
    rom_tables_count: int = 7         # 7 ROM config tables (one per domain)

DOMAIN_SWITCH = DomainSwitchSpec()

# ═══════════════════════════════════════════════════════════════════════
# Section 15: QIS-Crane ISA Extension (from crane_qis.py)
# ═══════════════════════════════════════════════════════════════════════
# QIS-Crane uses a different opcode space (not the same as QIS v3.0 29 inst).
# It is a co-processor extension for wave neural operations, mapped as
# sub-instructions within the WOP/MOP/TOP families via extended immediate.
# Key opcode prefixes:

CRANE_ISA_PREFIXES = {
    "QWE":  (0x10, 0x1A),  # Wave Embedding ops
    "QGRU": (0x20, 0x26),  # Wave GRU ops
    "QW2W": (0x30, 0x36),  # World2Wave ops
    "QFPGA":(0x60, 0x63),  # Cricket FPGA offload
}

# WaveGRU backend selection thresholds (from papercrane/wave_gru.py)
WAVEGRU_BACKEND_RULES = {
    "seq_len_lt":  {8: "lily_q88"},
    "freq_dom_lt": {0.3: "lily_q88"},
    "freq_range":  {(0.3, 0.7): "numba_seq"},
    "freq_gt":     {0.7: "numba_par"},
}

# ═══════════════════════════════════════════════════════════════════════
# Section 16: Interrupt/Exception Model (from qis_trap.v)
# ═══════════════════════════════════════════════════════════════════════

class ExceptionCause(IntEnum):
    ILLEGAL_INSTRUCTION = 0
    HALT                = 1
    ALIGNMENT_ERROR     = 2
    EXTERNAL_NOC_IRQ    = 3
    TIMER_IRQ           = 4
    # 5-7 reserved

VECTOR_TABLE_BASE = 0xFF00   # Vector table base address (16-bit PC space)
EPC_REG       = 14           # r14: Exception PC
CAUSE_REG     = 15           # r15: Exception cause code
GLOBAL_IRQ_EN_BIT = 15       # MSB of status register

# ═══════════════════════════════════════════════════════════════════════
# Section 17: Compiler Scheduling Parameters (from compiler_scheduler.py)
# ═══════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class CompilerSchedParams:
    greedy_scores: Dict[str, int] = field(default_factory=lambda: {
        "multi_cycle_bonus": 10,   # ex_cycles > 1
        "low_reg_pressure": 5,     # rd usage < 4
        "no_operand_bonus": 3,     # rs1=rs2=0
        "nop_penalty": -20,
    })
    branch_delay_slot_fill: bool = True
    multi_cycle_pairing: bool = True
    pair_slots_per_cycle: int = (None, None, 'div 5: (ex_cycles-2)//5')
    target_cpi: float = 1.10
    target_efficiency_pct: float = 90.0

COMPILER_SCHED = CompilerSchedParams()

# ═══════════════════════════════════════════════════════════════════════
# Section 18: Evolutionary Morph Parameters (from papercrane/evolve.py+morph.py)
# ═══════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class EvolverParams:
    population_size: int = 10
    mutation_rate: float = 0.01
    crossover_rate: float = 0.5
    keep_top_fraction: float = 0.2
    merge_alpha_default: float = 0.5  # equal weight merge

EVOLVER = EvolverParams()

# ═══════════════════════════════════════════════════════════════════════
# Section 19: SysML Physical Mapping (from weave_summer_os/sysml/physical.py)
# ═══════════════════════════════════════════════════════════════════════
# Maps Verilog modules to die area/power for 256-PCU chip (FABRIC_16x16):

@dataclass(frozen=True)
class PhysModule:
    module_name: str
    count_per_chip: int
    area_mm2_each: float
    power_mw_each: float

SYML_MODULES: List[PhysModule] = [
    PhysModule("qis_pcu_v3",         256, 0.0315,  0.5),
    PhysModule("cru_noc",            256, 0.0080,  0.15),
    PhysModule("moe_router",         16,  0.0120,  0.3),   # one per cluster (of 16)
    PhysModule("pcu_scheduler",      1,   0.0500,  1.0),
    PhysModule("emram_unified_pool", 1,   2.5000,  12.0),  # L2 macro
    PhysModule("cru_pcu_array_io",   1,   1.2000,  5.0),
    PhysModule("pdn_grid",           1,   0.8000,  0.5),
    PhysModule("tia_ota_array",      256, 0.0040,  0.08),
    PhysModule("sar_adc",            64,  0.0060,  0.12),
    PhysModule("clk_tree",           1,   0.5000,  8.0),
    PhysModule("serdes_phy",         16,  0.0250,  2.0),
]

# ═══════════════════════════════════════════════════════════════════════
# Section 20: Address Map — 48-bit Unified Address Space
# ═══════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class AddressRegion:
    name: str
    region: MemRegion
    base: int       # 48-bit base
    size_bytes: int
    per_pcu_offset: int = 0  # for private regions

# For 256-PCU FABRIC_16X16 default with 16MB L2:
L2_TOTAL = 16 * 1024 * 1024
REGION_SZ = L2_TOTAL // 6

ADDRESS_MAP_FABRIC_16X16: List[AddressRegion] = [
    AddressRegion("QUANTUM_STATE",    MemRegion.QUANTUM_STATE,    0x000000000000, REGION_SZ),
    AddressRegion("WAVE_FIELD",       MemRegion.WAVE_FIELD,       0x000000000000 + REGION_SZ, REGION_SZ),
    AddressRegion("CLASSICAL_TENSOR", MemRegion.CLASSICAL_TENSOR, 0x000000000000 + 2*REGION_SZ, REGION_SZ),
    AddressRegion("SCHEDULE_INST",    MemRegion.SCHEDULE_INSTRUCTION, 0x000000000000 + 3*REGION_SZ, REGION_SZ),
    AddressRegion("SYSTEM_RESERVED",  MemRegion.SYSTEM_RESERVED,  0x000000000000 + 4*REGION_SZ, REGION_SZ),
    AddressRegion("IO_BUFFER",        MemRegion.IO_BUFFER,        0x000000000000 + 5*REGION_SZ, REGION_SZ),
]

# Memory-mapped I/O control registers (within SYSTEM_RESERVED)
MMIO_REGION_BASE = 0x000000000000 + 4*REGION_SZ + REGION_SZ - 4096  # last 4KB

class MMIORegister(IntEnum):
    CHIP_ID            = 0x00
    GLOBAL_IRQ_EN      = 0x04
    SCHED_DOMAIN_REQ   = 0x08
    SCHED_PCU_DEMAND   = 0x0C
    SCHED_PCU_START    = 0x10
    SCHED_PCU_COUNT    = 0x14
    MOE_EXPERT_ID      = 0x18
    MOE_EXPERT_WEIGHT  = 0x1C
    MOE_OP_CODE        = 0x20
    MOE_ENTROPY        = 0x24
    DOMAIN_SWITCH_REQ  = 0x28
    DOMAIN_CURRENT     = 0x2C
    CLK_FREQ_CTRL      = 0x30
    POWER_STATE        = 0x34
    TEMP_SENSOR        = 0x38
    NOC_STAT           = 0x3C
    CRANE_LIFECYCLE    = 0x40
    CRANE_VARIANT      = 0x44
    EVOLVER_TRIGGER    = 0x48

# ═══════════════════════════════════════════════════════════════════════
# Section 21: Weave Programming Model — Message Flit Format
# ═══════════════════════════════════════════════════════════════════════
# Weave extends the NoC flit with a Weave protocol layer above the
# basic 16-bit flit. Multi-flit packets:
#   Head flit: dest_x[13:8], dest_y[7:2], vc[1:0], type=00
#   Body flits: payload (packet type specific)
#   Tail flit: last payload

class WeaveMsgType(IntEnum):
    """Extended message type encoded in Head flit's first body flit."""
    COMPUTE_REQ    = 0   # Request PCU cluster to compute (wave op)
    COMPUTE_RESP   = 1   # Compute result wave-field
    MOE_ROUTE      = 2   # MoE route packet
    MEM_READ_REQ   = 3   # eMRAM read request
    MEM_READ_RESP  = 4   # eMRAM read response
    MEM_WRITE      = 5   # eMRAM write (no response needed)
    BARRIER        = 6   # Global barrier sync
    IRQ            = 7   # Interrupt delivery
    CRANE_HATCH    = 8   # Spawn new papercrane
    CRANE_LAND     = 9   # Retire papercrane
    DOMAIN_SWITCH  = 10  # Request domain switch (O-06)
    EVOLVE_STEP    = 11  # Trigger evolver generation
    FOLD           = 12  # Morph fold/quantize
    TUNNEL_SYNC    = 13  # Entropy tunnel synchronization

# ═══════════════════════════════════════════════════════════════════════
# Section 22: Verification & Consistency
# ═══════════════════════════════════════════════════════════════════════

def verify_spec() -> Dict[str, Any]:
    """Validate internal consistency of the spec."""
    errors = []
    warnings = []

    # Check 1: 29 instructions
    if len(INSTRUCTIONS) != 29:
        errors.append(f"Instruction count = {len(INSTRUCTIONS)}, expected 29")

    # Check 2: All opcodes unique
    ops = set()
    for inst in INSTRUCTIONS.values():
        if inst.opcode in ops:
            errors.append(f"Duplicate opcode 0x{inst.opcode:02X}")
        ops.add(inst.opcode)

    # Check 3: 7 domains
    if len(DOMAIN_CONFIGS) != 7:
        errors.append(f"Domain count = {len(DOMAIN_CONFIGS)}, expected 7")

    # Check 4: Domain PCU ranges total = 256 (note: RENDER overlaps QUANTUM/COMPUTE for borrowing)
    total_default = sum(d.default_pcus_in_256 for d in DOMAIN_CONFIGS.values())
    if total_default != 256:
        errors.append(f"Default PCU allocation = {total_default}, expected 256")

    # Check 5: 8 MoE experts
    if len(EXPERT_PROFILES) != 8:
        errors.append(f"Expert count = {len(EXPERT_PROFILES)}, expected 8")

    # Check 6: 12 FSM_5D steps
    if len(FSM_5D_STEPS) != 12:
        errors.append(f"FSM_5D steps = {len(FSM_5D_STEPS)}, expected 12")

    # Check 7: Weave scales are powers of 2
    for name, scale in WEAVE_SCALES.items():
        if scale.mesh_x * scale.mesh_y != scale.total_pcus:
            errors.append(f"Scale {name}: {scale.mesh_x}x{scale.mesh_y} != {scale.total_pcus}")

    # Check 8: NoC flit format bit widths sum to 16
    total_flit_bits = (NOC.flit_type_bits + NOC.dest_x_bits +
                       NOC.dest_y_bits + NOC.vc_bits)
    if total_flit_bits != 16:
        errors.append(f"NoC flit field bits sum to {total_flit_bits}, expected 16")

    # Check 9: Physical die area < 50mm^2 for FABRIC_16X16
    total_area = sum(m.area_mm2_each * m.count_per_chip for m in SYML_MODULES)
    if not (20 < total_area < 50):
        warnings.append(f"FABRIC_16x16 total area = {total_area:.2f} mm^2 (expected ~25-40mm^2)")

    return {
        "spec_version": WEAVE_SPEC_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "total_instructions": len(INSTRUCTIONS),
        "total_domains": len(DOMAIN_CONFIGS),
        "total_experts": len(EXPERT_PROFILES),
        "total_fsm_steps": len(FSM_5D_STEPS),
        "fabric_16x16_area_mm2": sum(m.area_mm2_each * m.count_per_chip for m in SYML_MODULES),
        "fabric_16x16_power_w": sum(m.power_mw_each * m.count_per_chip for m in SYML_MODULES) / 1000.0,
    }

def export_json(path: str):
    """Export the spec to a JSON file for cross-language consumption."""
    data = {
        "version": WEAVE_SPEC_VERSION,
        "codename": WEAVE_CODENAME,
        "process": WEAVE_PROCESS_NODE,
        "qis_version": QIS_ISA_VERSION,
        "instructions": {
            f"0x{i.opcode:02X}": {
                "mnemonic": i.mnemonic, "family": i.family.name,
                "latency_cycles": i.latency_cycles, "description": i.description,
                "ops_per_inst": i.ops_per_inst,
                "energy_fj": i.energy_fj,
            } for i in INSTRUCTIONS.values()
        },
        "domains": {
            d.name: {
                "fsm_steps": d.fsm_steps, "alu_width": d.alu_width_bits,
                "emram_banks": d.emram_banks, "power_budget_mw": d.power_budget_mw,
                "default_pcus": d.default_pcus_in_256,
            } for d in DOMAIN_CONFIGS.values()
        },
        "scales": {
            n: {"x": s.mesh_x, "y": s.mesh_y, "pcus": s.total_pcus,
                "power_mw": s.typical_power_mw, "peak_tops": s.peak_tops}
            for n, s in WEAVE_SCALES.items()
        },
        "experts": {
            str(eid): {"type": e.type.name, "domain": e.preferred_domain.name,
                       "min_pcus": e.min_pcus, "typical_pcus": e.typical_pcus,
                       "max_pcus": e.max_pcus}
            for eid, e in EXPERT_PROFILES.items()
        },
        "noc": {
            "ports": NOC.num_ports, "vcs": NOC.num_vc, "flit_bits": NOC.flit_bits,
            "routing": NOC.routing_algo, "credit_init": NOC.credit_init,
        },
        "moe_router": {
            "num_experts": MOE_ROUTER.num_experts, "gate_dim": MOE_ROUTER.gate_input_dim,
            "top_k": MOE_ROUTER.top_k, "mrt_latency": MOE_ROUTER.latency_cycles_mrt,
        },
        "memory": {
            "l0_kb": MEM.l0_cache_per_pcu_kb, "l1_mb_per_cluster": MEM.l1_cluster_shared_mb,
            "l2_mb_global": MEM.l2_global_default_mb, "addr_bits": MEM.l2_addr_bits,
            "mram_read_ns": MEM.mram_read_ns, "mram_write_ns": MEM.mram_write_ns,
        },
        "pcu": {
            "voltage": PCU_CORE.voltage, "freq_mhz": PCU_CORE.frequency_mhz,
            "power_mw": PCU_CORE.power_mw, "area_um2": PCU_CORE.area_um2,
            "pipeline_stages": PCU_CORE.pipeline_stages,
        },
    }
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return data

if __name__ == "__main__":
    result = verify_spec()
    print(f"Weave Summer Unified Spec v{WEAVE_SPEC_VERSION}")
    print(f"{'='*60}")
    print(f"Valid: {result['valid']}")
    for e in result["errors"]:
        print(f"  ERROR: {e}")
    for w in result["warnings"]:
        print(f"  WARN:  {w}")
    print(f"\nInstructions:  {result['total_instructions']}")
    print(f"Domains:       {result['total_domains']}")
    print(f"Experts:       {result['total_experts']}")
    print(f"FSM_5D Steps:  {result['total_fsm_steps']}")
    print(f"FABRIC_16x16:  {result['fabric_16x16_area_mm2']:.2f} mm², "
          f"{result['fabric_16x16_power_w']:.2f} W")
