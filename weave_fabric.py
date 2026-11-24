"""
weave_fabric.py — Weave Summer Fabric Builder & MoE Scheduler
=============================================================
Implements the unified Weave heterogeneous multi-core array runtime:

1. WeaveFabric    — builds PCU mesh topology (TILE→ZEUS scales), connects routers
2. WeavePCU       — PCU v3 tile model (core + NoC router + MoE router + eMRAM cache)
3. WeaveScheduler — 5-level unified scheduler (L5→L1) integrating:
                     - papercrane.scheduler.PapercranePoolScheduler
                     - pcu_scheduler.v hardware allocation
                     - moe_router.v MRT/MSP/MQX/MCL routing
                     - compiler_scheduler.py ILP schedule
                     - papercrane.evolve.Evolver genetic adaptation
4. WeavePacket    — NoC flit/packet model with WeaveMsgType
5. CraneInstance  — Papercrane lifecycle + morph integration

References and aligns with existing code:
  - qis_rtl/qis_pipeline.v       (5-stage pipeline behavior)
  - cru_noc.v                    (XY routing, credit flow control)
  - moe_router.v                 (MRT gate network, entropy thresholds)
  - pcu_domain_v2.v              (7-domain switching FSM)
  - pcu_scheduler.v              (4-stage alloc FSM, cross-domain borrow)
  - emram_unified_pool.py        (3-level mem hierarchy, spin-write)
  - papercrane/scheduler.py      (PoolTask/PoolAllocation, strategy enum)
  - papercrane/layers.py         (MoE top-1 routing, WATT/WaveGRU)
  - papercrane/evolve.py         (mutate/crossover/select)
  - papercrane/morph.py          (fold/split/merge/hatch/mirror)
  - papercrane/lifecycle.py      (CREATED→FLYING→FOLDING→RECYCLED)
  - multi_crane.py               (top-2 gating, weighted fusion)
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Dict, List, Tuple, Optional, Any
import time
import math

from weave_spec import (
    WEAVE_SPEC_VERSION, WEAVE_CODENAME, PCU_CORE, NOC, MOE_ROUTER, MEM,
    DOMAIN_CONFIGS, DOMAIN_SWITCH, EXPERT_PROFILES, WEAVE_SCALES,
    InstFamily, DomainID, MoeOpCode, ExpertType, PhysDomain,
    FSM_5D_STEPS, CouplingMode, Wavelength,
    SchedLevel, ScheduleStrategy, PowerState, TaskPriority,
    CraneLifecycle, FoldStrategy, CraneVariant,
    WeaveMsgType, MMIORegister, MemRegion, ExceptionCause,
    INSTRUCTIONS, verify_spec, export_json,
)


# ═══════════════════════════════════════════════════════════════════════
# WeavePacket — flit/packet model
# ═══════════════════════════════════════════════════════════════════════

@dataclass
class WeavePacket:
    msg_type: WeaveMsgType
    src_x: int
    src_y: int
    dest_x: int
    dest_y: int
    vc_id: int = 0
    payload: List[int] = field(default_factory=list)  # 16-bit words
    timestamp_ns: float = 0.0
    expert_id: int = 0
    entropy: int = 128       # 0-255
    psi_features: List[float] = field(default_factory=list)

    def num_flits(self) -> int:
        """Head + Body payload + Tail."""
        return 1 + len(self.payload) + 1  # minimum 3 flits (HT = 2)

    def route(self, cx: int, cy: int) -> Optional[int]:
        """XY routing: returns output port (NOC.PORT) or None if local.
        Mirrors cru_noc.v combinational route logic."""
        dx = self.dest_x - cx
        dy = self.dest_y - cy
        if dx > 0:
            return 3  # East
        elif dx < 0:
            return 4  # West
        elif dy > 0:
            return 2  # South
        elif dy < 0:
            return 1  # North
        else:
            return 0  # Local (deliver)

    def latency_estimate_ns(self, cx: int, cy: int, n_clusters: int,
                            cluster_size: int) -> float:
        """Estimate latency using intra/inter cluster model from topology.py."""
        manhattan = abs(self.dest_x - cx) + abs(self.dest_y - cy)
        # Approximate: each hop 1ns intra-cluster; inter-cluster hops add 50ns
        src_cluster = (cy * cluster_size + cx) // cluster_size
        dst_cluster = (self.dest_y * cluster_size + self.dest_x) // cluster_size
        inter_hops = abs(dst_cluster - src_cluster)
        return (manhattan * 1.0) + (inter_hops * 50.0)


# ═══════════════════════════════════════════════════════════════════════
# WeavePCU — single PCU tile model
# ═══════════════════════════════════════════════════════════════════════

@dataclass
class PCUCounters:
    cycles: int = 0
    inst_retired: int = 0
    branches: int = 0
    bp_mispredicts: int = 0
    ld_count: int = 0
    st_count: int = 0
    moc_calls: int = 0          # MOP/MoE operations
    qop_calls: int = 0
    wop_calls: int = 0
    pop_calls: int = 0
    emq_calls: int = 0
    noc_rx_flits: int = 0
    noc_tx_flits: int = 0
    domain_switches: int = 0


class WeavePCU:
    """Models a single PCU tile = qis_pcu_v3 + cru_noc + moe_router + L0 cache.

    Behavior matches:
    - qis_pipeline.v 5-stage pipeline (2 forward paths, BP flush, trap flush)
    - pcu_domain_v2.v 3-state domain switch FSM
    - moe_router.v MRT 3-stage pipeline
    """

    def __init__(self, pcu_id: int, x: int, y: int,
                 initial_domain: DomainID = DomainID.COMPUTE):
        self.pcu_id = pcu_id
        self.x = x
        self.y = y
        self.current_domain = initial_domain
        self.domain_switch_pending = False
        self.power_state = PowerState.LOW
        self.active = True  # not power-gated

        # Pipeline state
        self.pc = 0
        self.pipeline_stalled = False
        self.cpi_running = 1.0

        # MoE router gate weights (8 experts × 32 dim), 8-bit fixed point
        # Initialized deterministically per moe_router.v: W[i][j]=(i*32+j+0x40)&0x7F
        self.gate_W: List[List[int]] = [
            [(i*32 + j + 0x40) & 0x7F for j in range(MOE_ROUTER.gate_input_dim)]
            for i in range(MOE_ROUTER.num_experts)
        ]

        # Credit counters per output port × VC (mirrors cru_noc.v)
        self.credits: List[List[int]] = [
            [NOC.credit_init for _ in range(NOC.num_vc)]
            for _ in range(NOC.num_ports)
        ]

        # L0 eMRAM cache (simplified)
        self.l0_cache: Dict[int, int] = {}
        self.l0_hits = 0
        self.l0_misses = 0

        # Statistics
        self.ctr = PCUCounters()
        self.temperature_c = 35.0
        self.power_mw = 0.5  # active by default

        # Attached crane (if any)
        self.crane_id: Optional[str] = None

    # ── Domain Switch (pcu_domain_v2.v O-06 FSM) ──────────────────────

    def request_domain_switch(self, target: DomainID) -> int:
        """Trigger O-06 domain switch. Returns switch latency in cycles."""
        if target == self.current_domain and not self.domain_switch_pending:
            return 0
        self.domain_switch_pending = True
        self.ctr.domain_switches += 1
        return DOMAIN_SWITCH.switch_latency_cycles

    def complete_domain_switch(self):
        if self.domain_switch_pending:
            self.current_domain = self.current_domain  # updated externally
            self.domain_switch_pending = False

    # ── MoE Router (moe_router.v) ─────────────────────────────────────

    def moe_mrt(self, psi: List[int]) -> Tuple[int, int]:
        """MRT: gate network dot-product → top-1 expert selection.
        Returns (expert_id, expert_weight). Mirrors moe_router.v 3-stage pipeline.
        psi: list of 32 8-bit signed values (Q1.7 fixed point)."""
        scores = [0] * MOE_ROUTER.num_experts
        for i in range(MOE_ROUTER.num_experts):
            acc = 0
            for j in range(min(len(psi), MOE_ROUTER.gate_input_dim)):
                acc += self.gate_W[i][j] * (psi[j] if j < len(psi) else 0)
            scores[i] = acc >> 6  # arithmetic right shift 6 (normalize)

        # Top-1 argmax (abs as in papercrane MoE.forward)
        best_id = 0
        best_score = abs(scores[0])
        for i in range(1, MOE_ROUTER.num_experts):
            s = abs(scores[i])
            if s > best_score:
                best_score = s
                best_id = i
        # Saturate to 8-bit
        weight = max(0, min(255, best_score & 0xFF))
        self.ctr.moc_calls += 1
        return best_id, weight

    @staticmethod
    def moe_msp(entropy: int) -> int:
        """MSP: entropy-driven partition count. Mirrors moe_router.v comb logic."""
        if entropy > 192:
            return 64
        elif entropy > 128:
            return 32
        elif entropy > 64:
            return 16
        else:
            return 4

    @staticmethod
    def moe_mqx(entropy: int) -> int:
        """MQX: dynamic quantization bits. Returns code 0-6 → 8-64 bits."""
        if entropy > 192:
            return 6  # 64-bit float
        elif entropy > 128:
            return 5  # 32-bit
        elif entropy > 64:
            return 4  # 16-bit
        else:
            return 3  # 8-bit

    @staticmethod
    def moe_mcl(entropy: int) -> int:
        """MCL: cluster action. 0=hold, 1=merge, 2=split."""
        if entropy > 192:
            return 1  # merge
        elif entropy < 64:
            return 2  # split
        return 0  # hold

    # ── Instruction Execution Model ───────────────────────────────────

    def execute(self, opcode: int) -> Tuple[int, float]:
        """Execute one instruction. Returns (cycles_taken, energy_fj).
        Models pipeline CPI based on instruction latency and forwarding."""
        inst = INSTRUCTIONS.get(opcode)
        if inst is None:
            # Illegal instruction → trap (qis_trap.v)
            return 3, 50.0  # trap flush penalty

        cycles = inst.latency_cycles
        energy = inst.energy_fj
        self.ctr.inst_retired += 1
        self.ctr.cycles += cycles

        if inst.family == InstFamily.BRH:
            self.ctr.branches += 1
        elif inst.family == InstFamily.LSU:
            if opcode == 0x70:
                self.ctr.ld_count += 1
            else:
                self.ctr.st_count += 1
        elif inst.family == InstFamily.MOP:
            self.ctr.moc_calls += 1
        elif inst.family == InstFamily.QOP:
            self.ctr.qop_calls += 1
        elif inst.family == InstFamily.WOP:
            self.ctr.wop_calls += 1
        elif inst.family == InstFamily.POP:
            self.ctr.pop_calls += 1
        elif inst.family == InstFamily.EMQ:
            self.ctr.emq_calls += 1

        return cycles, energy

    def power_gate(self, gated: bool):
        if gated:
            self.power_state = PowerState.IDLE_GATED
            self.power_mw = 0.0
            self.active = False
        else:
            self.power_state = PowerState.LOW
            self.power_mw = 0.5
            self.active = True


# ═══════════════════════════════════════════════════════════════════════
# WeaveFabric — mesh topology constructor
# ═══════════════════════════════════════════════════════════════════════

class WeaveFabric:
    """Builds and manages a PCU mesh at any WeaveScale.

    Tiles are indexed by (x, y) coordinates. Routers are connected via
    bidirectional links with credit-based flow control per cru_noc.v.
    """

    def __init__(self, scale_name: str = "FABRIC_16X16"):
        if scale_name not in WEAVE_SCALES:
            raise ValueError(f"Unknown scale: {scale_name}")
        self.scale = WEAVE_SCALES[scale_name]
        self.scale_name = scale_name
        self.mesh_x = self.scale.mesh_x
        self.mesh_y = self.scale.mesh_y
        self.total_pcus = self.scale.total_pcus
        self.cluster_size = self.scale.cluster_size
        self.n_clusters = self.scale.n_clusters

        # Build PCU tiles
        self.pcus: List[List[WeavePCU]] = []
        pcu_id = 0
        for y in range(self.mesh_y):
            row = []
            for x in range(self.mesh_x):
                # Assign default domain based on position (matching pcu_scheduler.v ranges)
                domain = self._default_domain_for_position(x, y)
                pcu = WeavePCU(pcu_id, x, y, domain)
                # Start all PCUs power-gated except SYSTEM domain (scheduler/NoC always on)
                if domain != DomainID.SYSTEM:
                    pcu.power_gate(True)
                row.append(pcu)
                pcu_id += 1
            self.pcus.append(row)

        # Link statistics
        self.link_utilization: Dict[Tuple, int] = {}
        self.total_packets = 0
        self.sim_time_ns = 0.0

        # Memory system reference (set by scheduler)
        self.memory = None  # will be UnifiedMemoryPool instance if attached

    def _default_domain_for_position(self, x: int, y: int) -> DomainID:
        """Map linear PCU index to default domain using scale-proportional partitions.
        Partition ratios derived from 256-PCU base:
          QUANTUM=13/256≈5%, RENDER=23/256≈9%, COMPUTE=76/256≈30%,
          NETWORK=64/256=25%, STORAGE=24/256≈9%, TRANSLATE=32/256≈12.5%,
          SYSTEM=24/256≈9%.
        For very small scales (<16 PCUs), everything maps to COMPUTE with 1 SYSTEM."""
        idx = y * self.mesh_x + x
        total = self.total_pcus
        if total < 16:
            if idx == 0:
                return DomainID.SYSTEM
            return DomainID.COMPUTE
        # Proportional allocation, SYSTEM always gets last ceil(0.09*total) PCs
        sys_count = max(1, int(total * 0.09 + 0.5))
        net_count = max(1, int(total * 0.25 + 0.5))
        storage_count = max(1, int(total * 0.09 + 0.5))
        trans_count = max(1, int(total * 0.125 + 0.5))
        render_count = max(1, int(total * 0.09 + 0.5))
        quantum_count = max(1, int(total * 0.05 + 0.5))
        # Compute gets the remainder
        compute_count = total - sys_count - net_count - storage_count - trans_count - render_count - quantum_count
        compute_count = max(1, compute_count)

        boundaries = [
            (DomainID.QUANTUM,   quantum_count),
            (DomainID.RENDER,    render_count),
            (DomainID.COMPUTE,   compute_count),
            (DomainID.NETWORK,   net_count),
            (DomainID.STORAGE,   storage_count),
            (DomainID.TRANSLATE, trans_count),
            (DomainID.SYSTEM,    sys_count),
        ]
        pos = 0
        for dom, cnt in boundaries:
            if idx < pos + cnt:
                return dom
            pos += cnt
        return DomainID.COMPUTE

    def get_pcu(self, x: int, y: int) -> Optional[WeavePCU]:
        if 0 <= x < self.mesh_x and 0 <= y < self.mesh_y:
            return self.pcus[y][x]
        return None

    def route_packet(self, pkt: WeavePacket) -> Tuple[List[Tuple[int,int]], float]:
        """Compute XY route path and estimated latency.
        Returns (list of (x,y) hops taken, total_latency_ns)."""
        path = []
        cx, cy = pkt.src_x, pkt.src_y
        path.append((cx, cy))
        total_latency = 0.0
        hops = 0
        while (cx, cy) != (pkt.dest_x, pkt.dest_y):
            port = pkt.route(cx, cy)
            if port == 3:    cx += 1
            elif port == 4:  cx -= 1
            elif port == 2:  cy += 1
            elif port == 1:  cy -= 1
            else: break
            path.append((cx, cy))
            hops += 1
            # 1ns per hop router pipeline latency (1 cycle @ 1GHz)
            total_latency += 1.0
            # Add serial latency for multi-flit packets
            total_latency += max(0, pkt.num_flits() - 2) * 1.0  # body/tail serialization
        # Inter-cluster penalty
        src_cluster = (pkt.src_y * self.mesh_x + pkt.src_x) // self.cluster_size
        dst_cluster = (pkt.dest_y * self.mesh_x + pkt.dest_x) // self.cluster_size
        inter = abs(dst_cluster - src_cluster)
        total_latency += inter * 50.0
        self.total_packets += 1
        return path, total_latency

    def get_cluster_id(self, x: int, y: int) -> int:
        return (y * self.mesh_x + x) // self.cluster_size

    def active_pcus_in_domain(self, dom: DomainID) -> int:
        return sum(1 for row in self.pcus for p in row
                   if p.current_domain == dom and p.active)

    def idle_pcus_in_domain(self, dom: DomainID) -> List[WeavePCU]:
        return [p for row in self.pcus for p in row
                if p.current_domain == dom and p.active and p.crane_id is None]

    def total_power_mw(self) -> float:
        return sum(p.power_mw for row in self.pcus for p in row)

    def utilization(self) -> float:
        total = self.total_pcus
        active = sum(1 for row in self.pcus for p in row if p.active)
        return active / total if total else 0.0

    def stats(self) -> Dict[str, Any]:
        total_inst = sum(p.ctr.inst_retired for row in self.pcus for p in row)
        total_moc = sum(p.ctr.moc_calls for row in self.pcus for p in row)
        return {
            "scale": self.scale_name,
            "total_pcus": self.total_pcus,
            "active_pcus": sum(1 for r in self.pcus for p in r if p.active),
            "power_mw": self.total_power_mw(),
            "total_instructions": total_inst,
            "moe_operations": total_moc,
            "total_packets": self.total_packets,
            "mesh": f"{self.mesh_x}x{self.mesh_y}",
            "clusters": self.n_clusters,
        }


# ═══════════════════════════════════════════════════════════════════════
# CraneInstance — papercrane lifecycle + morph integration
# ═══════════════════════════════════════════════════════════════════════

@dataclass
class CraneInstance:
    crane_id: str
    variant: CraneVariant = CraneVariant.V3_GRU_COMPOSITE
    state: CraneLifecycle = CraneLifecycle.CREATED
    expert_type: ExpertType = ExpertType.WAVE_GRU
    bound_pcus: List[int] = field(default_factory=list)
    dim: int = 64
    created_at: float = field(default_factory=time.time)
    fitness: float = 0.0
    weights_digest: int = 0  # hash for morph identity

    def lifecycle_transition(self, new_state: CraneLifecycle) -> bool:
        """Attempt lifecycle transition per papercrane/lifecycle.py VALID_TRANSITIONS."""
        valid = _VALID_TRANSITIONS.get(self.state, set())
        if new_state not in valid:
            return False
        self.state = new_state
        return True

    def hatch(self):
        if self.lifecycle_transition(CraneLifecycle.INITIALIZING):
            self.lifecycle_transition(CraneLifecycle.READY)

    def fly(self):
        self.lifecycle_transition(CraneLifecycle.FLYING)

    def land(self):
        self.lifecycle_transition(CraneLifecycle.READY)

    def fold(self, strategy: FoldStrategy = FoldStrategy.QUANTIZE):
        if self.state == CraneLifecycle.READY:
            self.lifecycle_transition(CraneLifecycle.FOLDING)
            self.lifecycle_transition(CraneLifecycle.READY)

    def rest(self):
        if self.state == CraneLifecycle.READY:
            self.lifecycle_transition(CraneLifecycle.RESTING)

    def wake(self):
        if self.state == CraneLifecycle.RESTING:
            self.lifecycle_transition(CraneLifecycle.READY)

    def recycle(self):
        self.lifecycle_transition(CraneLifecycle.RECYCLED)


# Valid lifecycle transitions (from papercrane/lifecycle.py)
_VALID_TRANSITIONS: Dict[CraneLifecycle, set] = {
    CraneLifecycle.CREATED:      {CraneLifecycle.INITIALIZING},
    CraneLifecycle.INITIALIZING: {CraneLifecycle.READY},
    CraneLifecycle.READY:        {CraneLifecycle.FLYING, CraneLifecycle.FOLDING,
                                  CraneLifecycle.RESTING, CraneLifecycle.RECYCLED,
                                  CraneLifecycle.ERROR},
    CraneLifecycle.FLYING:       {CraneLifecycle.READY, CraneLifecycle.ERROR},
    CraneLifecycle.FOLDING:      {CraneLifecycle.READY},
    CraneLifecycle.RESTING:      {CraneLifecycle.READY, CraneLifecycle.RECYCLED},
    CraneLifecycle.RECYCLED:     {CraneLifecycle.READY},
    CraneLifecycle.ERROR:        {CraneLifecycle.READY, CraneLifecycle.RECYCLED},
}


# ═══════════════════════════════════════════════════════════════════════
# WeaveScheduler — 5-level unified scheduler
# ═══════════════════════════════════════════════════════════════════════

@dataclass
class PoolTask:
    """Mirrors papercrane/scheduler.py PoolTask with Weave extensions."""
    task_id: str
    required_dim: int = 64
    required_pcu: int = 1
    priority: TaskPriority = TaskPriority.MED
    max_latency_ns: float = 1000.0
    wave_entropy: float = 0.5
    preferred_domain: Optional[DomainID] = None
    expert_type: ExpertType = ExpertType.WAVE_GRU
    psi_features: List[float] = field(default_factory=list)
    opcode_trace: List[int] = field(default_factory=list)


@dataclass
class PoolAllocation:
    """Mirrors papercrane/scheduler.py PoolAllocation."""
    task_id: str
    crane_id: str = ""
    pcu_start: int = 0
    pcu_count: int = 1
    pcu_ids: List[int] = field(default_factory=list)
    domain: DomainID = DomainID.COMPUTE
    latency_estimate_ns: float = 0.0
    energy_estimate_nj: float = 0.0
    quant_bits: int = 16
    cluster_action: int = 0
    borrowed_from: Optional[DomainID] = None


class WeaveScheduler:
    """Unified 5-level scheduler combining:
      L5 GlobalEnergy: power/thermal budget management
      L4 MoERouting:  Wave-MoE expert selection (moe_router.v MRT)
      L3 Domain:      domain allocation + cross-domain borrowing (pcu_scheduler.v)
      L2 Cluster:     PCU cluster allocation within domain (PapercranePoolScheduler)
      L1 Tunnel:      barrier/tunnel channel scheduling
    """

    def __init__(self, fabric: WeaveFabric,
                 strategy: ScheduleStrategy = ScheduleStrategy.MOE_ROUTED):
        self.fabric = fabric
        self.strategy = strategy
        self.cranes: Dict[str, CraneInstance] = {}
        self.allocations: Dict[str, PoolAllocation] = {}
        self._next_crane_seq = 0

        # L2 domain allocation state (mirrors pcu_scheduler.v registers)
        self.domain_allocated: Dict[DomainID, int] = {d: 0 for d in DomainID}
        # Scheduling statistics
        self.total_tasks = 0
        self.total_borrows = 0
        self.total_cycles = 0
        self.energy_spent_nj = 0.0

        # Evolution state (papercrane/evolve.py)
        self.generation = 0
        self.population: List[CraneInstance] = []
        self.mutation_rate = 0.01
        self.crossover_rate = 0.5

    # ── Top-level dispatch ────────────────────────────────────────────

    def submit(self, task: PoolTask) -> Optional[PoolAllocation]:
        """Submit a task and walk down L5→L1 scheduling hierarchy."""
        self.total_tasks += 1

        # L5: Global energy/thermal check
        if not self._l5_global_check(task):
            return None  # reject: over budget

        # L4: MoE routing — pick expert if MSP partition needed
        expert_id = 0
        expert_weight = 128
        quant_bits = 16
        partition_count = task.required_pcu
        cluster_action = 0
        explicit_expert = task.expert_type != ExpertType.WAVE_GRU

        if self.strategy == ScheduleStrategy.MOE_ROUTED or task.wave_entropy > 0.3:
            expert_id, expert_weight = self._l4_moe_route(task)
            partition_count = WeavePCU.moe_msp(int(task.wave_entropy * 255))
            qcode = WeavePCU.moe_mqx(int(task.wave_entropy * 255))
            quant_bits = {3: 8, 4: 16, 5: 32, 6: 64}.get(qcode, 16)
            cluster_action = WeavePCU.moe_mcl(int(task.wave_entropy * 255))
            task.required_pcu = max(task.required_pcu, partition_count // 4)
            # Only override expert_type if task didn't explicitly specify one
            if not explicit_expert:
                task.expert_type = EXPERT_PROFILES[expert_id].type

        # L3: Domain allocation with cross-domain borrowing
        domain, borrowed_from = self._l3_domain_alloc(task)
        if domain is None:
            return None  # no PCUs available anywhere

        # L2: Cluster PCU allocation within domain
        alloc = self._l2_cluster_alloc(task, domain, borrowed_from, expert_id)
        if alloc is None:
            return None

        alloc.quant_bits = quant_bits
        alloc.cluster_action = cluster_action
        alloc.expert_type = task.expert_type  # type: ignore

        # L1: Tunnel/barrier channel setup
        self._l1_tunnel_setup(alloc)

        # Spawn crane and bind
        crane_id = self._spawn_crane(task, alloc)
        alloc.crane_id = crane_id

        # Bind PCUs
        for pid in alloc.pcu_ids:
            px = pid % self.fabric.mesh_x
            py = pid // self.fabric.mesh_x
            pcu = self.fabric.get_pcu(px, py)
            if pcu:
                pcu.crane_id = crane_id
                pcu.request_domain_switch(domain)
                if pcu.power_state == PowerState.IDLE_GATED:
                    pcu.power_gate(False)

        self.allocations[task.task_id] = alloc
        return alloc

    def release(self, task_id: str):
        """Release allocation: unbind PCUs, land crane, recycle if needed."""
        alloc = self.allocations.pop(task_id, None)
        if alloc is None:
            return
        crane = self.cranes.pop(alloc.crane_id, None)
        if crane:
            crane.land()
            crane.recycle()
        for pid in alloc.pcu_ids:
            px = pid % self.fabric.mesh_x
            py = pid // self.fabric.mesh_x
            pcu = self.fabric.get_pcu(px, py)
            if pcu:
                pcu.crane_id = None
                pcu.power_gate(True)  # gate all released PCUs
                dom = pcu.current_domain
                self.domain_allocated[dom] = max(0, self.domain_allocated[dom] - 1)

    # ── L5: Global energy/thermal ─────────────────────────────────────

    def _l5_global_check(self, task: PoolTask) -> bool:
        """Global power budget check."""
        current_mw = self.fabric.total_power_mw()
        budget_mw = self.fabric.scale.typical_power_mw
        # Allow burst up to 2× budget
        return current_mw < budget_mw * 2.0

    # ── L4: MoE Routing (moe_router.v gate network) ──────────────────

    def _l4_moe_route(self, task: PoolTask) -> Tuple[int, int]:
        """Run MRT on the SYSTEM-domain MoE router PCU at (0,0) or closest idle."""
        # Use a SYSTEM-domain PCU as the MoE router
        router_pcu = None
        for row in self.fabric.pcus:
            for p in row:
                if p.current_domain == DomainID.SYSTEM and p.active:
                    router_pcu = p
                    break
            if router_pcu:
                break
        if router_pcu is None:
            return 0, 128  # default to expert 0

        # Convert psi_features to 8-bit fixed point for gate network
        psi_q = []
        for v in (task.psi_features or [0.0]*32)[:32]:
            q = int(max(-128, min(127, v * 64)))  # Q1.7
            psi_q.append(q & 0xFF)
        while len(psi_q) < 32:
            psi_q.append(0)

        return router_pcu.moe_mrt(psi_q)

    # ── L3: Domain allocation with borrow (pcu_scheduler.v 4-stage FSM) ─

    def _l3_domain_alloc(self, task: PoolTask) -> Tuple[Optional[DomainID], Optional[DomainID]]:
        """Mimic pcu_scheduler.v stage0-2: check availability → borrow if needed."""
        expert_profile = EXPERT_PROFILES.get(0)
        for ep in EXPERT_PROFILES.values():
            if ep.type == task.expert_type:
                expert_profile = ep
                break

        target_domain = task.preferred_domain or expert_profile.preferred_domain
        dom_ranges = self._compute_domain_ranges()
        demand = task.required_pcu

        def dom_max(d: DomainID) -> int:
            if d in dom_ranges:
                return dom_ranges[d][1]
            return 0

        available = dom_max(target_domain) - self.domain_allocated.get(target_domain, 0)
        if available >= demand:
            self.domain_allocated[target_domain] = self.domain_allocated.get(target_domain, 0) + demand
            return target_domain, None

        # Cross-domain borrow: find domain with most slack
        best_dom = None
        best_slack = 0
        for d in DomainID:
            if d == target_domain:
                continue
            slack = dom_max(d) - self.domain_allocated.get(d, 0)
            if slack > best_slack:
                best_slack = slack
                best_dom = d

        if best_dom is not None and available + best_slack >= demand:
            self.domain_allocated[target_domain] = dom_max(target_domain)
            self.total_borrows += 1
            return target_domain, best_dom

        if available > 0:
            self.domain_allocated[target_domain] = dom_max(target_domain)
            task.required_pcu = available
            return target_domain, None

        return None, None

    # ── L2: Cluster PCU allocation ───────────────────────────────────

    def _compute_domain_ranges(self) -> Dict[DomainID, Tuple[int, int]]:
        """Compute (start_pid, count) for each domain based on actual fabric scale."""
        total = self.fabric.total_pcus
        if total < 16:
            return {
                DomainID.SYSTEM:  (0, 1),
                DomainID.COMPUTE: (1, total - 1),
            }
        sys_count = max(1, int(total * 0.09 + 0.5))
        net_count = max(1, int(total * 0.25 + 0.5))
        storage_count = max(1, int(total * 0.09 + 0.5))
        trans_count = max(1, int(total * 0.125 + 0.5))
        render_count = max(1, int(total * 0.09 + 0.5))
        quantum_count = max(1, int(total * 0.05 + 0.5))
        compute_count = max(1, total - sys_count - net_count - storage_count - trans_count - render_count - quantum_count)

        ranges = {}
        pos = 0
        for dom, cnt in [
            (DomainID.QUANTUM, quantum_count),
            (DomainID.RENDER, render_count),
            (DomainID.COMPUTE, compute_count),
            (DomainID.NETWORK, net_count),
            (DomainID.STORAGE, storage_count),
            (DomainID.TRANSLATE, trans_count),
            (DomainID.SYSTEM, sys_count),
        ]:
            ranges[dom] = (pos, cnt)
            pos += cnt
        return ranges

    def _l2_cluster_alloc(self, task: PoolTask, domain: DomainID,
                          borrowed_from: Optional[DomainID],
                          expert_id: int) -> Optional[PoolAllocation]:
        """Allocate PCUs in the target domain (first-fit, waking gated PCUs)."""
        dom_ranges = self._compute_domain_ranges()
        ranges_to_search = []
        if domain in dom_ranges:
            s, c = dom_ranges[domain]
            ranges_to_search.append((s, s + c))
        if borrowed_from is not None and borrowed_from in dom_ranges:
            s, c = dom_ranges[borrowed_from]
            ranges_to_search.append((s, s + c))

        free_pcus = []
        # First pass: find active idle PCUs
        for start, end in ranges_to_search:
            for pid in range(start, end):
                px = pid % self.fabric.mesh_x
                py = pid // self.fabric.mesh_x
                pcu = self.fabric.get_pcu(px, py)
                if pcu and pcu.crane_id is None and pcu.active:
                    free_pcus.append(pid)
                if len(free_pcus) >= task.required_pcu:
                    break
            if len(free_pcus) >= task.required_pcu:
                break

        # Second pass: wake gated PCUs
        if len(free_pcus) < task.required_pcu:
            for start, end in ranges_to_search:
                for pid in range(start, end):
                    px = pid % self.fabric.mesh_x
                    py = pid // self.fabric.mesh_x
                    pcu = self.fabric.get_pcu(px, py)
                    if pcu and pcu.crane_id is None and not pcu.active:
                        pcu.power_gate(False)
                        # Switch domain for borrowed PCUs
                        if borrowed_from is not None:
                            pcu.current_domain = domain
                        free_pcus.append(pid)
                    if len(free_pcus) >= task.required_pcu:
                        break
                if len(free_pcus) >= task.required_pcu:
                    break

        if not free_pcus:
            return None

        actual_count = len(free_pcus)
        # Latency estimate: intra-cluster 3ns + inter-cluster 50ns/hop
        cluster_ids = set()
        for pid in free_pcus:
            px = pid % self.fabric.mesh_x
            py = pid // self.fabric.mesh_x
            cluster_ids.add(self.fabric.get_cluster_id(px, py))
        latency = 3.0 + 50.0 * max(0, len(cluster_ids) - 1)
        latency += actual_count * 1.0
        energy = 0.5e-3 * actual_count * latency * 1e-9 * 1e9

        return PoolAllocation(
            task_id=task.task_id,
            pcu_start=free_pcus[0],
            pcu_count=actual_count,
            pcu_ids=free_pcus,
            domain=domain,
            latency_estimate_ns=latency,
            energy_estimate_nj=energy,
            borrowed_from=borrowed_from,
        )

    # ── L1: Tunnel/barrier channel ───────────────────────────────────

    def _l1_tunnel_setup(self, alloc: PoolAllocation):
        """Set up barrier synchronization between allocated PCUs.
        Mirrors qis_barrier.v and BARRIER instruction behavior."""
        # In hardware this would program barrier_cnt registers;
        # in model we just track allocations.
        pass

    # ── Crane lifecycle ──────────────────────────────────────────────

    def _spawn_crane(self, task: PoolTask, alloc: PoolAllocation) -> str:
        """Hatch a new papercrane and bind to allocation."""
        self._next_crane_seq += 1
        crane_id = f"crane_{self._next_crane_seq:06x}"
        expert = EXPERT_PROFILES.get(0)
        for ep in EXPERT_PROFILES.values():
            if ep.type == task.expert_type:
                expert = ep
                break
        crane = CraneInstance(
            crane_id=crane_id,
            variant=CraneVariant.V3_GRU_COMPOSITE,
            expert_type=expert.type,
            bound_pcus=list(alloc.pcu_ids),
            dim=task.required_dim,
        )
        crane.hatch()
        crane.fly()
        self.cranes[crane_id] = crane
        # Add to evolution population
        self.population.append(crane)
        if len(self.population) > 100:
            self.population = self.population[-100:]
        return crane_id

    # ── Evolution step (papercrane/evolve.py) ────────────────────────

    def evolve_step(self):
        """One generation: select → crossover → mutate.
        Mirrors papercrane/evolve.py Evolver.step()."""
        if len(self.population) < 4:
            return
        self.generation += 1
        # Sort by fitness
        self.population.sort(key=lambda c: c.fitness, reverse=True)
        keep = max(2, int(len(self.population) * 0.2))
        survivors = self.population[:keep]
        new_pop = list(survivors)
        # Crossover and mutate to refill
        while len(new_pop) < len(self.population):
            import random
            p1 = random.choice(survivors)
            if random.random() < self.crossover_rate and len(survivors) > 1:
                p2 = random.choice([s for s in survivors if s is not p1])
                child = CraneInstance(
                    crane_id=f"evolved_{self.generation}_{len(new_pop):04x}",
                    variant=p1.variant,
                    expert_type=p1.expert_type,
                    dim=p1.dim,
                    fitness=(p1.fitness + p2.fitness) * 0.5,
                )
            else:
                child = CraneInstance(
                    crane_id=f"clone_{self.generation}_{len(new_pop):04x}",
                    variant=p1.variant,
                    expert_type=p1.expert_type,
                    dim=p1.dim,
                    fitness=p1.fitness,
                )
            # Mutate
            if random.random() < self.mutation_rate:
                child.fitness *= (1.0 + random.gauss(0, 0.1))
                child.dim = max(16, min(256, child.dim + random.choice([-8, 8])))
            new_pop.append(child)
        self.population = new_pop[:100]

    # ── Statistics ───────────────────────────────────────────────────

    def stats(self) -> Dict[str, Any]:
        return {
            "total_tasks": self.total_tasks,
            "active_cranes": len(self.cranes),
            "total_borrows": self.total_borrows,
            "domain_allocation": {d.name: self.domain_allocated[d] for d in DomainID},
            "strategy": self.strategy.name,
            "generation": self.generation,
            "population_size": len(self.population),
        }


# ═══════════════════════════════════════════════════════════════════════
# Built-in demo: construct FABRIC_16x16, submit workload
# ═══════════════════════════════════════════════════════════════════════

def demo():
    """Demonstrate Weave fabric construction and MoE scheduling."""
    print(f"Weave Summer Fabric v{WEAVE_SPEC_VERSION} — {WEAVE_CODENAME}")
    print("="*60)

    # Build 16×16 fabric (256 PCUs)
    fabric = WeaveFabric("FABRIC_16X16")
    print(f"Fabric: {fabric.mesh_x}×{fabric.mesh_y} = {fabric.total_pcus} PCUs")
    print(f"Clusters: {fabric.n_clusters} × {fabric.cluster_size} PCUs")
    print(f"Power (idle): {fabric.total_power_mw():.1f} mW")

    # Create unified scheduler with MoE routing
    sched = WeaveScheduler(fabric, ScheduleStrategy.MOE_ROUTED)

    # Submit a diverse workload
    tasks = [
        PoolTask("infer_gru_0", required_dim=64, required_pcu=4,
                 priority=TaskPriority.HIGH, wave_entropy=0.5,
                 psi_features=[0.1*i - 1.6 for i in range(32)],
                 expert_type=ExpertType.WAVE_GRU),
        PoolTask("render_frame_0", required_dim=128, required_pcu=16,
                 priority=TaskPriority.MED, wave_entropy=0.8,
                 expert_type=ExpertType.WATT_ATTENTION),
        PoolTask("quantum_prep_0", required_dim=32, required_pcu=2,
                 priority=TaskPriority.CRIT, wave_entropy=0.9,
                 expert_type=ExpertType.QUANTUM_PREP),
        PoolTask("matrix_mma_0", required_dim=256, required_pcu=16,
                 priority=TaskPriority.HIGH, wave_entropy=0.7,
                 expert_type=ExpertType.MATRIX_MMA),
        PoolTask("network_pkt_0", required_dim=16, required_pcu=2,
                 priority=TaskPriority.LOW, wave_entropy=0.2,
                 expert_type=ExpertType.MOE_GATE),
        PoolTask("translate_0", required_dim=64, required_pcu=8,
                 priority=TaskPriority.MED, wave_entropy=0.45,
                 expert_type=ExpertType.TUNNEL_ENTROPY),
        PoolTask("conv_0", required_dim=64, required_pcu=8,
                 priority=TaskPriority.MED, wave_entropy=0.55,
                 expert_type=ExpertType.WAVE_CONV),
        PoolTask("ssm_0", required_dim=64, required_pcu=4,
                 priority=TaskPriority.MED, wave_entropy=0.4,
                 expert_type=ExpertType.SSM_STATE_SPACE),
    ]

    allocs = []
    total_latency = 0.0
    total_energy = 0.0
    for task in tasks:
        alloc = sched.submit(task)
        if alloc:
            allocs.append(alloc)
            total_latency = max(total_latency, alloc.latency_estimate_ns)
            total_energy += alloc.energy_estimate_nj
            dom_name = alloc.domain.name
            borrow = f" (borrowed from {alloc.borrowed_from.name})" if alloc.borrowed_from else ""
            print(f"  [{task.task_id:20s}] → domain={dom_name:10s} "
                  f"pcus={alloc.pcu_count:3d} lat={alloc.latency_estimate_ns:.1f}ns "
                  f"energy={alloc.energy_estimate_nj:.2f}nJ "
                  f"expert={task.expert_type.name}{borrow}")
        else:
            print(f"  [{task.task_id:20s}] → REJECTED (capacity)")

    # Route test packet
    pkt = WeavePacket(
        msg_type=WeaveMsgType.COMPUTE_REQ,
        src_x=0, src_y=0, dest_x=15, dest_y=15,
        vc_id=0, payload=[0x1234, 0x5678], entropy=128,
    )
    path, lat = fabric.route_packet(pkt)
    print(f"\nRoute test (0,0)→(15,15): {len(path)-1} hops, latency={lat:.1f}ns")

    # Statistics
    print(f"\n{'='*60}")
    print("Fabric stats:", fabric.stats())
    print("Scheduler stats:", sched.stats())
    print(f"Total energy: {total_energy:.2f} nJ")
    print(f"Makespan: {total_latency:.1f} ns")
    print(f"Active cranes: {len(sched.cranes)}")

    # Evolution test
    for _ in range(5):
        sched.evolve_step()
    print(f"After 5 evolve steps: generation={sched.generation}, "
          f"population={len(sched.population)}")

    # Release all tasks
    for task in tasks:
        sched.release(task.task_id)
    print(f"After release: active cranes = {len(sched.cranes)}")
    print(f"Power (after release): {fabric.total_power_mw():.1f} mW")

    return fabric, sched


if __name__ == "__main__":
    # Verify spec first
    spec_result = verify_spec()
    print(f"Spec valid: {spec_result['valid']}")
    if not spec_result["valid"]:
        for e in spec_result["errors"]:
            print(f"  ERROR: {e}")
    print()

    # Run demo
    demo()
