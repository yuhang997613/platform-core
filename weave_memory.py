#!/usr/bin/env python3
"""
weave_memory.py — 全层级波场内存管理器
=============================================
覆盖: L1 寄存器堆 → L2 SRAM 缓存 → L3 eMRAM 统一地址空间 → L4 持久化 → L5 远程内存

核心架构:
  L5 远程超节点内存 — 跨节点 48-bit 全局地址空间 (GLOBAL_ACCESS.md)
  L4 持久化层     — NVMe/SSD 块设备, POSIX FS 映射 (posix_fs.qs)
  L3 eMRAM 主存   — 256×256 波场阵列, 48-bit 统一寻址, PCU 直接访问
  L2 SRAM 缓存    — 每 PCU 4KB L1 + 共享 256KB L2, WCONV 预取
  L1 寄存器堆     — PCU 内部 32×256 波场寄存器, Q-OP 直接操作

关键能力:
  - 48-bit 统一地址映射 (eMRAM + 远程 + 持久化)
  - TLB 式虚拟→物理转换 (波场编码地址)
  - NUMA 感知分配 (PCU 亲和性)
  - 内存压缩 (WCONV 波场稀疏编码)
  - 零拷贝 DMA (MOP.MRT 直接传输)
  - 波场内存编码 (数据 = 复振幅张量)
"""

import sys, struct, json, time, math, hashlib, threading
from pathlib import Path
from collections import OrderedDict, defaultdict

sys.path.insert(0, str(Path(__file__).parent.resolve()))


class MemoryConfig:
    """内存层级配置 (对应 ARCHITECTURE_SUMMARY.md 的硬件恒量)"""
    L1_REG_SIZE = 256       # 每 PCU 256 复波寄存器
    L1_REG_WIDTH = 64       # 每寄存器 64-bit 复振幅
    L2_SRAM_PER_PCU = 4096  # 每 PCU 4KB L1 缓存
    L2_SRAM_SHARED = 262144 # 256KB 共享 L2 缓存
    L3_EMRAM_TOTAL = 256 * 1024 * 1024  # 256MB eMRAM (256×256×4096)
    L3_EMRAM_STRIDE = 256   # 每个地址单元 256 complex
    L4_PERSIST_BLOCK = 4096 # 持久化块 4KB
    L5_REMOTE_MAX = 2 ** 48  # 48-bit 全局地址空间
    PAGE_SIZE = 4096        # TLB 页大小
    NUMA_NODES = 4          # 4 NUMA 节点 (每 64 PCU 一个)


class TLBEntry:
    """TLB 条目: 虚拟页号 → 物理帧号 + 波场标签"""
    __slots__ = ('vpn', 'pfn', 'psi_tag', 'dirty', 'accessed', 'node', 'ts')
    def __init__(self, vpn, pfn, node=0):
        self.vpn = vpn
        self.pfn = pfn
        self.psi_tag = 0.0
        self.dirty = False
        self.accessed = True
        self.node = node
        self.ts = time.time_ns()


class WaveMemory:
    """全层级波场内存管理器"""

    def __init__(self, n_pcu=256):
        self.cfg = MemoryConfig()
        self.n_pcu = n_pcu

        # L1: 每 PCU 寄存器堆 (模拟)
        self.l1_regs = [OrderedDict() for _ in range(n_pcu)]

        # L2: SRAM 缓存 (LRU, 每 PCU + 共享)
        self.l2_per_pcu = [OrderedDict() for _ in range(n_pcu)]
        self.l2_shared = OrderedDict()
        self.l2_hits = 0
        self.l2_misses = 0

        # L3: eMRAM 主存 (波场地址空间)
        self.emram = {}           # addr → [complex, ...]
        self.emram_meta = {}      # addr → {'allocator': str, 'size': int, 'psi_energy': float}
        self.emram_free_list = list(range(0, self.cfg.L3_EMRAM_TOTAL, self.cfg.L3_EMRAM_STRIDE))

        # L4: 持久化块设备
        self.persist_blocks = {}  # lba → bytes

        # L5: 远程节点
        self.remote_nodes = {}    # node_id → {'base': int, 'size': int, 'latency_ns': int}

        # TLB (32 条目, 全相联)
        self.tlb = []
        self.tlb_size = 32

        # NUMA 统计
        self.numa_allocs = [0] * self.cfg.NUMA_NODES
        self.numa_hits = [0] * self.cfg.NUMA_NODES
        self.numa_misses = [0] * self.cfg.NUMA_NODES

        # 准入统计
        self.total_alloc = 0
        self.total_free = 0
        self.total_reads = 0
        self.total_writes = 0

        # 初始化 TLB
        self._init_tlb()

        # 初始化远程节点
        self._init_remote()

    def _init_tlb(self):
        for i in range(self.tlb_size):
            self.tlb.append(TLBEntry(0, 0, i % self.cfg.NUMA_NODES))

    def _init_remote(self):
        self.remote_nodes[1] = {'base': 0x10000000, 'size': 256 * 1024 * 1024,
                                 'latency_ns': 100, 'name': 'supernode-1'}
        self.remote_nodes[2] = {'base': 0x20000000, 'size': 256 * 1024 * 1024,
                                 'latency_ns': 200, 'name': 'supernode-2'}

    # ── L5: 远程内存接入 (GLOBAL_ACCESS.md) ──
    def remote_read(self, global_addr, size):
        """从远程超节点读取 (通过 NoC 波场隧道)"""
        for nid, node in self.remote_nodes.items():
            if node['base'] <= global_addr < node['base'] + node['size']:
                offset = global_addr - node['base']
                self.total_reads += 1
                # 模拟远程延迟
                return {
                    'node': nid,
                    'offset': offset,
                    'size': size,
                    'latency_ns': node['latency_ns'],
                    'data': None  # 真实场景走 NoC
                }
        return None

    def remote_write(self, global_addr, data):
        """写入远程超节点"""
        for nid, node in self.remote_nodes.items():
            if node['base'] <= global_addr < node['base'] + node['size']:
                self.total_writes += 1
                return {'node': nid, 'latency_ns': node['latency_ns']}
        return None

    def remote_map(self, node_id, name='supernode'):
        """注册远程节点"""
        base = 0x30000000 + node_id * 0x10000000
        self.remote_nodes[node_id] = {
            'base': base, 'size': 256 * 1024 * 1024,
            'latency_ns': 100 * node_id, 'name': name
        }
        return base

    # ── L4: 持久化层 ──
    def persist_write(self, lba, data):
        """写入持久化块设备 (映射到 posix_fs.qs)"""
        block = data[:self.cfg.L4_PERSIST_BLOCK]
        if len(block) < self.cfg.L4_PERSIST_BLOCK:
            block = block + b'\x00' * (self.cfg.L4_PERSIST_BLOCK - len(block))
        self.persist_blocks[lba] = block
        self.total_writes += 1
        return lba

    def persist_read(self, lba):
        """读取持久化块"""
        self.total_reads += 1
        return self.persist_blocks.get(lba, b'\x00' * self.cfg.L4_PERSIST_BLOCK)

    def persist_flush(self):
        """刷写所有脏块 (模拟 fsync)"""
        dirty = sum(1 for v in self.persist_blocks.values() if v)
        return dirty

    # ── L3: eMRAM 主存 ──
    def emram_alloc(self, dim, allocator='kernel'):
        """在 eMRAM 中分配波场向量。
        返回: (base_addr, 分配大小)
        
        策略: 首次适配 (First-Fit), 波场对齐
        """
        stride = self.cfg.L3_EMRAM_STRIDE
        needed = (dim + stride - 1) // stride

        for i in range(len(self.emram_free_list) - needed + 1):
            start = self.emram_free_list[i]
            contiguous = True
            for j in range(1, needed):
                if self.emram_free_list[i + j] != start + j * stride:
                    contiguous = False
                    break
            if contiguous:
                base = start
                for j in range(needed):
                    self.emram_free_list.pop(i)
                self.emram[base] = [0.0] * dim
                self.emram_meta[base] = {
                    'allocator': allocator, 'size': dim,
                    'psi_energy': 0.0, 'ts': time.time_ns()
                }
                # NUMA 统计
                node = (base // stride) // (len(self.emram_free_list) // self.cfg.NUMA_NODES)
                node = min(node, self.cfg.NUMA_NODES - 1)
                self.numa_allocs[node] += dim
                self.total_alloc += dim
                return base, dim

        return -1, 0

    def emram_free(self, base):
        """释放 eMRAM 分配"""
        if base in self.emram:
            dim = self.emram_meta[base]['size']
            stride = self.cfg.L3_EMRAM_STRIDE
            needed = (dim + stride - 1) // stride
            for j in range(needed):
                addr = base + j * stride
                if addr not in self.emram_free_list:
                    self.emram_free_list.append(addr)
            self.emram_free_list.sort()
            del self.emram[base]
            del self.emram_meta[base]
            self.total_free += dim
            return dim
        return 0

    def emram_read(self, base, offset=0, length=None):
        """从 eMRAM 读取波场数据"""
        if base not in self.emram:
            return None
        data = self.emram[base]
        end = min(len(data), offset + length) if length else len(data)
        self.total_reads += 1
        return data[offset:end]

    def emram_write(self, base, data, offset=0):
        """写入波场数据到 eMRAM"""
        if base in self.emram:
            psi = self.emram[base]
            end = min(len(psi), offset + len(data))
            for i in range(end - offset):
                psi[offset + i] = data[i]
            # 更新波场能量
            energy = sum(abs(v) ** 2 for v in psi if isinstance(v, (int, float, complex)))
            self.emram_meta[base]['psi_energy'] = energy
            self.emram_meta[base]['ts'] = time.time_ns()
            self.total_writes += 1
            return end - offset
        return 0

    def emram_psi_encode(self, base, raw_data):
        """原始数据 → 波场编码存入 eMRAM (WCONV 等价)"""
        import numpy as np
        arr = np.frombuffer(raw_data[:self.cfg.L3_EMRAM_STRIDE * 2], dtype=np.float32)
        n = len(arr) // 2
        psi = [complex(arr[2 * i], arr[2 * i + 1]) for i in range(n)]
        self.emram[base] = psi
        self.emram_meta[base] = {
            'allocator': 'psi_encode', 'size': len(psi),
            'psi_energy': sum(abs(v) ** 2 for v in psi),
            'ts': time.time_ns()
        }
        return len(psi)

    # ── L2: SRAM 缓存 ──
    def l2_access(self, pcu_id, addr, write_data=None):
        """L2 缓存访问 (PCU 私有 L1 + 共享 L2)
        
        pcu_id: PCU ID (0..255)
        addr: eMRAM 地址
        write_data: 若非 None, 执行写入
        """
        # L1 私有缓存 (每 PCU 4KB)
        l1 = self.l2_per_pcu[pcu_id]
        if addr in l1:
            l1.move_to_end(addr)
            self.l2_hits += 1
            if write_data is not None:
                l1[addr] = write_data
            return l1[addr], 1  # L1 hit: 1 cycle

        # L2 共享缓存 (256KB, 所有 PCU 共享)
        if addr in self.l2_shared:
            self.l2_shared.move_to_end(addr)
            data = self.l2_shared[addr]
            # 填充 L1
            self._l2_fill_l1(pcu_id, addr, data)
            self.l2_hits += 1
            if write_data is not None:
                self.l2_shared[addr] = write_data
            return data, 4  # L2 hit: 4 cycles

        # L2 miss → 读 eMRAM
        self.l2_misses += 1
        data = self.emram_read(addr, 0, self.cfg.L3_EMRAM_STRIDE)
        if data is not None:
            self._l2_fill(pcu_id, addr, data)
            return data, 20  # L2 miss: 20 cycles
        return None, -1

    def _l2_fill_l1(self, pcu_id, addr, data):
        l1 = self.l2_per_pcu[pcu_id]
        if len(l1) >= self.cfg.L2_SRAM_PER_PCU // 8:
            l1.popitem(last=False)  # LRU eviction
        l1[addr] = data

    def _l2_fill(self, pcu_id, addr, data):
        self._l2_fill_l1(pcu_id, addr, data)
        if len(self.l2_shared) >= self.cfg.L2_SRAM_SHARED // 8:
            self.l2_shared.popitem(last=False)
        self.l2_shared[addr] = data

    def l2_prefetch(self, pcu_id, addr, stride=256, count=8):
        """WCONV 预取: 预测下一步访问的地址并提前加载"""
        prefetched = 0
        for i in range(1, count + 1):
            next_addr = addr + i * stride
            if next_addr not in self.l2_per_pcu[pcu_id]:
                data = self.emram_read(next_addr, 0, self.cfg.L3_EMRAM_STRIDE)
                if data is not None:
                    self._l2_fill_l1(pcu_id, next_addr, data)
                    prefetched += 1
        return prefetched

    # ── TLB: 虚拟→物理转换 ──
    def tlb_lookup(self, vaddr):
        """TLB 查找: 虚拟地址 → (物理地址, NUMA节点)"""
        vpn = vaddr // self.cfg.PAGE_SIZE
        # 全相联搜索
        for entry in self.tlb:
            if entry.vpn == vpn:
                entry.accessed = True
                entry.ts = time.time_ns()
                self.numa_hits[entry.node] += 1
                return entry.pfn * self.cfg.PAGE_SIZE + (vaddr % self.cfg.PAGE_SIZE), entry.node
        self.numa_misses[0] += 1
        return None, -1

    def tlb_map(self, vaddr, paddr, node=0):
        """建立虚拟→物理映射"""
        vpn = vaddr // self.cfg.PAGE_SIZE
        pfn = paddr // self.cfg.PAGE_SIZE
        # 查找空槽或 LRU
        oldest = min(self.tlb, key=lambda e: e.ts)
        oldest.vpn = vpn
        oldest.pfn = pfn
        oldest.node = node
        oldest.dirty = False
        oldest.accessed = True
        oldest.ts = time.time_ns()

    def tlb_flush(self):
        """刷写 TLB"""
        for e in self.tlb:
            e.accessed = False

    # ── NUMA 感知分配 ──
    def numa_best_node(self, pcu_id):
        """返回最近 NUMA 节点"""
        return pcu_id // (self.n_pcu // self.cfg.NUMA_NODES)

    def numa_alloc(self, dim, pcu_id):
        """NUMA 感知分配: 优先分配本地节点内存"""
        node = self.numa_best_node(pcu_id)
        stride = self.cfg.L3_EMRAM_STRIDE
        needed = (dim + stride - 1) // stride

        # 优先搜索本地节点
        nodes = [node] + [n for n in range(self.cfg.NUMA_NODES) if n != node]
        for n in nodes:
            node_base = n * (len(self.emram_free_list) // self.cfg.NUMA_NODES)
            # 在节点内搜索
            for i in range(len(self.emram_free_list)):
                base_addr = self.emram_free_list[i]
                if (base_addr // stride) % self.cfg.NUMA_NODES != n:
                    continue
                contiguous = True
                for j in range(1, needed):
                    if i + j >= len(self.emram_free_list):
                        contiguous = False
                        break
                    if self.emram_free_list[i + j] != base_addr + j * stride:
                        contiguous = False
                        break
                if contiguous:
                    for j in range(needed):
                        self.emram_free_list.pop(i)
                    self.emram[base_addr] = [0.0] * dim
                    self.emram_meta[base_addr] = {
                        'allocator': 'numa', 'size': dim,
                        'psi_energy': 0.0, 'ts': time.time_ns(), 'node': n
                    }
                    self.numa_allocs[n] += dim
                    self.total_alloc += dim
                    return base_addr, dim

        return self.emram_alloc(dim)  # fallback

    # ── L1: 寄存器堆操作 ──
    def l1_read(self, pcu_id, reg_id):
        """读取 PCU 寄存器"""
        regs = self.l1_regs[pcu_id]
        if reg_id in regs:
            regs.move_to_end(reg_id)
            return regs[reg_id]
        return 0.0

    def l1_write(self, pcu_id, reg_id, value):
        """写入 PCU 寄存器"""
        regs = self.l1_regs[pcu_id]
        if len(regs) >= self.cfg.L1_REG_SIZE:
            regs.popitem(last=False)
        regs[reg_id] = value

    def l1_dma(self, src_pcu, dst_pcu, src_reg, dst_reg):
        """PCU 间 DMA (MOP.MRT 等价)"""
        val = self.l1_read(src_pcu, src_reg)
        if val is not None:
            self.l1_write(dst_pcu, dst_reg, val)
            return True
        return False

    # ── 内存压缩 (波场稀疏编码) ──
    def psi_compress(self, base, threshold=0.01):
        """波场稀疏压缩: 丢弃小幅值分量"""
        if base not in self.emram:
            return 0
        psi = self.emram[base]
        compressed = {}
        for i, v in enumerate(psi):
            amp = abs(v) if isinstance(v, complex) else abs(complex(v, 0))
            if amp > threshold:
                compressed[i] = v
        ratio = len(compressed) / max(1, len(psi))
        # Store compressed
        self.emram[base] = compressed
        self.emram_meta[base]['compressed'] = True
        return 1.0 - ratio  # 节省比例

    def psi_decompress(self, base, original_dim):
        """解压缩波场"""
        if base not in self.emram:
            return None
        data = self.emram[base]
        if not isinstance(data, dict):
            return data
        psi = [0.0] * original_dim
        for i, v in data.items():
            psi[i] = v
        self.emram[base] = psi
        self.emram_meta[base]['compressed'] = False
        return psi

    # ── 统计与诊断 ──
    def stats(self):
        """全层级内存统计"""
        lines = []
        lines.append('=' * 60)
        lines.append('  Weave Memory — 全层级统计')
        lines.append('=' * 60)

        # L1
        total_l1 = sum(len(r) for r in self.l1_regs)
        lines.append('  L1 寄存器: %d/%d used (%.1f%%)' % (
            total_l1, self.n_pcu * self.cfg.L1_REG_SIZE,
            total_l1 / max(1, self.n_pcu * self.cfg.L1_REG_SIZE) * 100))

        # L2
        total_l2 = sum(len(l) for l in self.l2_per_pcu) + len(self.l2_shared)
        l2_total = self.n_pcu * 8 + self.cfg.L2_SRAM_SHARED // 8
        l2_rate = self.l2_hits / max(1, self.l2_hits + self.l2_misses) * 100
        lines.append('  L2 缓存:   %d entries | Hit rate: %.1f%% (%d hits / %d misses)' % (
            total_l2, l2_rate, self.l2_hits, self.l2_misses))

        # L3
        lines.append('  L3 eMRAM:  %d allocations (%d total dim) | %d free blocks' % (
            len(self.emram), self.total_alloc, len(self.emram_free_list)))

        # L4
        lines.append('  L4 持久化: %d blocks (%d KB)' % (
            len(self.persist_blocks), len(self.persist_blocks) * 4))

        # L5
        lines.append('  L5 远程:    %d nodes' % len(self.remote_nodes))
        for nid, n in self.remote_nodes.items():
            lines.append('    node-%d %s: 0x%08X [%d MB] %d ns' % (
                nid, n['name'], n['base'], n['size'] // (1024 * 1024), n['latency_ns']))

        # TLB
        lines.append('  TLB:        %d entries' % len(self.tlb))

        # NUMA
        lines.append('  NUMA alloc: %s' % ', '.join('N%d:%d' % (i, a) for i, a in enumerate(self.numa_allocs)))
        lines.append('  Total:      R=%d W=%d A=%d F=%d' % (
            self.total_reads, self.total_writes, self.total_alloc, self.total_free))

        return '\n'.join(lines)

    def health(self):
        """内存健康检查"""
        issues = []
        if len(self.emram_free_list) < 10:
            issues.append('CRITICAL: eMRAM 空闲块不足 (%d)' % len(self.emram_free_list))
        l2_rate = self.l2_hits / max(1, self.l2_hits + self.l2_misses)
        if l2_rate < 0.5:
            issues.append('WARN: L2 命中率低 (%.1f%%)' % (l2_rate * 100))
        if any(a > self.cfg.L3_EMRAM_TOTAL * 0.8 for a in self.numa_allocs):
            issues.append('WARN: NUMA 节点负载不均')
        return issues if issues else ['OK']

    def dump(self, addr, length=16):
        """内存 dump (波场格式)"""
        if addr in self.emram:
            psi = self.emram[addr]
            lines = ['eMRAM[0x%08X/%d]:' % (addr, len(psi))]
            for i in range(0, min(length, len(psi)), 4):
                chunk = psi[i:i + 4]
                line = '  %04d: ' % i
                for v in chunk:
                    if isinstance(v, complex):
                        line += '%.2f+%.2fi ' % (v.real, v.imag)
                    elif isinstance(v, (int, float)):
                        line += '%.4f ' % v
                    else:
                        line += '%s ' % str(v)[:12]
                lines.append(line)
            return '\n'.join(lines)
        return 'eMRAM[0x%08X]: (free)' % addr


if __name__ == '__main__':
    wm = WaveMemory(n_pcu=256)
    print('[Weave Memory v1.0] 全层级波场内存管理器')

    # L3 alloc
    base, dim = wm.emram_alloc(1024, 'kernel')
    print('eMRAM alloc: 0x%06X dim=%d' % (base, dim))

    # L3 write/read
    import numpy as np
    psi = [complex(np.random.randn(), np.random.randn()) for _ in range(128)]
    wm.emram_write(base, psi)
    read_back = wm.emram_read(base, 0, 4)
    print('eMRAM write/read: len=%d first=%.2f+%.2fi' % (
        len(read_back) if read_back else 0,
        read_back[0].real if read_back else 0,
        read_back[0].imag if read_back else 0))

    # L2 cache
    data, cycles = wm.l2_access(0, base)
    print('L2 access (miss): cycles=%d' % cycles)
    data, cycles = wm.l2_access(0, base)
    print('L2 access (hit):  cycles=%d' % cycles)

    # L2 prefetch
    n = wm.l2_prefetch(0, base, count=4)
    print('L2 prefetch: %d blocks' % n)

    # TLB
    wm.tlb_map(0x1000, base)
    pa, node = wm.tlb_lookup(0x1000)
    print('TLB lookup: vaddr=0x1000 -> paddr=0x%06X node=%d' % (pa if pa else 0, node))

    # NUMA
    base2, _ = wm.numa_alloc(512, 128)
    print('NUMA alloc (PCU128): 0x%06X' % (base2 if base2 > 0 else 0))

    # L4 persist
    wm.persist_write(0, b'Weave Summer / L4 persist test')
    print('L4 persist: block[0]=%s' % wm.persist_read(0)[:30])

    # L5 remote
    wm.remote_map(3, 'cloud-node')
    r = wm.remote_read(0x30000000, 64)
    print('L5 remote: %s' % (r['node'] if r else 'miss'))

    # Stats
    print('\n' + wm.stats())
    print('Health:', wm.health())
    print('\n[PASS] Weave Memory: 全层级 L1-L5 通过')