#!/usr/bin/env python3

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
# Weave Display — 真实像素输出引擎
# 模式: 终端ANSI / PNG文件 / ASCII灰度 (无物理屏幕时可验证)

import struct, zlib, math, sys, time, os
from pathlib import Path

class Weave_display:
    def __init__(self, w=1920, h=1080):
        self.W, self.H = w, h
        self.fb = bytearray(w * h * 3)  # 真实帧缓冲 RGB24
        self._clear()

    def _clear(self):
        for i in range(len(self.fb)):
            self.fb[i] = 0

    def _idx(self, x, y):
        return (y * self.W + x) * 3

    # ── 波场 → 像素 ──
    def put_pixel(self, x, y, r, g, b):
        if 0 <= x < self.W and 0 <= y < self.H:
            idx = self._idx(x, y)
            self.fb[idx]   = max(0, min(255, int(r)))
            self.fb[idx+1] = max(0, min(255, int(g)))
            self.fb[idx+2] = max(0, min(255, int(b)))

    def put_psi(self, psi, offset_x=0, offset_y=0):
        """写入波场: psi[0..N] = 振幅归一化 -> 像素灰度"""
        n = len(psi)
        w = min(int(math.sqrt(n)), self.W - offset_x)
        h = min(n // w, self.H - offset_y)
        for y in range(h):
            for x in range(w):
                if y * w + x < n:
                    v = max(0, min(255, int(psi[y * w + x] * 255)))
                    self.put_pixel(x + offset_x, y + offset_y, v, v, v)

    def put_color_bar(self, x, y, w, h, r, g, b):
        for dy in range(h):
            for dx in range(w):
                self.put_pixel(x+dx, y+dy, r, g, b)

    # ── PCU 可视化 ──
    def draw_pcu_grid(self, pcu_data, offset_x=0, offset_y=0):
        """pcu_data: {'kernel':(0,3), 'desktop':(4,19), ...}"""
        colors = {
            'kernel': (255, 80, 80), 'desktop': (80, 180, 255),
            'user': (80, 255, 120), 'idle': (30, 30, 40),
            'render': (255, 200, 50), 'network': (200, 100, 255)
        }
        cx, cy = offset_x, offset_y
        for name, (lo, hi) in pcu_data.items():
            n = hi - lo + 1
            bar_w = max(2, n // 2)
            c = colors.get(name, (100, 100, 100))
            self.put_color_bar(cx, cy, min(bar_w, self.W-cx), 8, *c)
            cx += bar_w + 1
            if cx > self.W - 20:
                cx = offset_x; cy += 10

    # ── 输出 ──
    def to_terminal(self, x=0, y=0, w=80, h=40):
        """ANSI 真彩终端输出 (支持 ConPTY / iTerm2)"""
        scale_x = max(1, self.W // w)
        scale_y = max(1, self.H // h)
        out = []
        for py in range(h):
            line = '\033[0m'
            for px in range(w):
                sx = px * scale_x + scale_x // 2
                sy = py * scale_y + scale_y // 2
                idx = self._idx(sx % self.W, sy % self.H)
                r, g, b = self.fb[idx], self.fb[idx+1], self.fb[idx+2]
                line += '\033[48;2;%d;%d;%dm ' % (r, g, b)
            out.append(line + '\033[0m')
        return '\n'.join(out)

    def to_png(self, path='weave_output.png'):
        """写入真实 PNG 文件"""
        def write_png(buf, w, h):
            def chunk(ctype, data):
                c = ctype + data
                return struct.pack('>I', len(data)) + c + struct.pack('>I', zlib.crc32(c) & 0xffffffff)
            ihdr = struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)
            raw = b''
            for y in range(h):
                raw += b'\x00'
                for x in range(w):
                    idx = (y * w + x) * 3
                    raw += bytes(buf[idx:idx+3])
            return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')
        png = write_png(self.fb, self.W, self.H)
        Path(path).write_bytes(png)
        return path

    def to_ascii(self, w=80, h=40):
        """纯 ASCII 灰度调试"""
        chars = ' .:-=+*#%@'
        scale_x = max(1, self.W // w)
        scale_y = max(1, self.H // h)
        out = []
        for py in range(h):
            line = ''
            for px in range(w):
                idx = self._idx(px * scale_x, py * scale_y)
                v = (int(self.fb[idx]) + int(self.fb[idx+1]) + int(self.fb[idx+2])) // 3
                li = v * (len(chars) - 1) // 255
                line += chars[min(len(chars)-1, li)]
            out.append(line)
        return '\n'.join(out)

# ── 测试 ──
if __name__ == '__main__':
    d = WeaveDisplay(192, 108)
    d.put_color_bar(0, 0, 192, 20, 255, 0, 0)
    d.put_color_bar(0, 20, 192, 20, 0, 255, 0)
    d.put_color_bar(0, 40, 192, 20, 0, 0, 255)
    d.draw_pcu_grid({'kernel':(0,3),'desktop':(4,19),'user':(20,83),'idle':(84,255)}, 0, 70)
    path = d.to_png('weave_display_test.png')
    print('[PASS] PNG输出: %s (%d bytes)' % (path, Path(path).stat().st_size))
    print(d.to_ascii(64, 16))
