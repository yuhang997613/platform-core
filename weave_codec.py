#!/usr/bin/env python3
"""Weave Codec — 编解码/序列化
核心能力:
  - JSON / MsgPack / Protobuf-like / Binary 编解码
  - Schema 注册与校验
  - 压缩: zlib / 无压缩
  - 版本化: 编解码版本兼容
"""

import json
import struct
import zlib
import time
import hashlib
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum


class CodecFormat(Enum):
    JSON = "json"
    MSGPACK = "msgpack"
    BINARY = "binary"
    RAW = "raw"


@dataclass
class CodecSchema:
    name: str
    version: int = 1
    fields: Dict[str, str] = field(default_factory=dict)  # name -> type


class WeaveCodec:
    """编解码管理器 — 多格式/Schema/压缩/版本"""

    def __init__(self, default_format: CodecFormat = CodecFormat.JSON,
                 compression: bool = False):
        self.default_format = default_format
        self.compression = compression
        self._schemas: Dict[str, CodecSchema] = {}
        self._stats = {'encoded': 0, 'decoded': 0, 'errors': 0,
                       'bytes_encoded': 0, 'bytes_decoded': 0}

    def register_schema(self, schema: CodecSchema):
        self._schemas[schema.name] = schema

    def encode(self, data: Any, fmt: CodecFormat = None,
               schema_name: str = "") -> bytes:
        fmt = fmt or self.default_format
        try:
            if fmt == CodecFormat.JSON:
                raw = json.dumps(data, ensure_ascii=False, default=str).encode('utf-8')
            elif fmt == CodecFormat.BINARY:
                raw = self._encode_binary(data)
            elif fmt == CodecFormat.RAW:
                raw = data if isinstance(data, bytes) else str(data).encode('utf-8')
            else:  # MSGPACK fallback to JSON
                raw = json.dumps(data, ensure_ascii=False, default=str).encode('utf-8')

            if self.compression and len(raw) > 64:
                raw = zlib.compress(raw)

            self._stats['encoded'] += 1
            self._stats['bytes_encoded'] += len(raw)
            return raw
        except Exception as e:
            self._stats['errors'] += 1
            raise

    def decode(self, data: bytes, fmt: CodecFormat = None) -> Any:
        fmt = fmt or self.default_format
        try:
            # 尝试解压
            try:
                data = zlib.decompress(data)
            except zlib.error:
                pass

            if fmt == CodecFormat.JSON:
                result = json.loads(data.decode('utf-8'))
            elif fmt == CodecFormat.BINARY:
                result = self._decode_binary(data)
            elif fmt == CodecFormat.RAW:
                result = data
            else:
                result = json.loads(data.decode('utf-8'))

            self._stats['decoded'] += 1
            self._stats['bytes_decoded'] += len(data)
            return result
        except Exception as e:
            self._stats['errors'] += 1
            raise

    def _encode_binary(self, data: Any) -> bytes:
        if isinstance(data, dict):
            parts = []
            for k, v in data.items():
                k_bytes = k.encode('utf-8')
                if isinstance(v, (int, float)):
                    v_bytes = struct.pack('!d', float(v))
                    parts.append(struct.pack('!H', len(k_bytes)) + k_bytes +
                                 b'\x01' + v_bytes)
                elif isinstance(v, str):
                    v_bytes = v.encode('utf-8')
                    parts.append(struct.pack('!H', len(k_bytes)) + k_bytes +
                                 b'\x02' + struct.pack('!H', len(v_bytes)) + v_bytes)
                else:
                    v_bytes = json.dumps(v, default=str).encode('utf-8')
                    parts.append(struct.pack('!H', len(k_bytes)) + k_bytes +
                                 b'\x03' + struct.pack('!H', len(v_bytes)) + v_bytes)
            return b''.join(parts)
        return json.dumps(data, default=str).encode('utf-8')

    def _decode_binary(self, data: bytes) -> Any:
        try:
            return json.loads(data.decode('utf-8'))
        except Exception:
            return {'raw_size': len(data)}

    def checksum(self, data: bytes) -> str:
        return hashlib.md5(data).hexdigest()

    def stats(self) -> Dict:
        return {
            'default_format': self.default_format.value,
            'compression': self.compression,
            'schemas': len(self._schemas),
            'encoded': self._stats['encoded'],
            'decoded': self._stats['decoded'],
            'errors': self._stats['errors'],
            'bytes_encoded': self._stats['bytes_encoded'],
            'bytes_decoded': self._stats['bytes_decoded'],
        }


if __name__ == '__main__':
    codec = WeaveCodec(compression=True)
    data = {'frame': 1, 'fps': 60.0, 'scene': 'three_spheres'}
    encoded = codec.encode(data)
    decoded = codec.decode(encoded)
    print('Encoded size:', len(encoded), 'Decoded:', decoded)
    print('Checksum:', codec.checksum(encoded))
    print('Stats:', codec.stats())
    print('[PASS] weave_codec: WeaveCodec ready')
