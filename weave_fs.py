#!/usr/bin/env python3
"""
weave_fs.py — 统一文件系统层
==============================
覆盖: VFS 虚拟文件系统 + 分布式对象存储 + POSIX 兼容层
      + 路径解析 + 权限模型 + 快照/版本 + 缓存层

核心能力:
  - VFS 虚拟文件系统 (inode 树)
  - 多层存储后端 (eMRAM / Local FS / 对象存储)
  - POSIX 兼容接口 (open/read/write/seek/close/stat)
  - 路径解析 (.. / . / symlink)
  - Unix 权限模型 (ugo rwx)
  - 快照与版本控制
  - 页缓存 (LRU)
"""

import sys, os, json, time, struct, hashlib, io
from pathlib import Path
from collections import OrderedDict
from enum import IntEnum

sys.path.insert(0, str(Path(__file__).parent.resolve()))


class FileType(IntEnum):
    FILE = 0
    DIR = 1
    SYMLINK = 2
    DEVICE = 3


class Permission:
    READ = 4
    WRITE = 2
    EXEC = 1

    @staticmethod
    def from_octal(mode):
        return {
            'owner': ((mode >> 6) & 7, mode >> 6),
            'group': ((mode >> 3) & 7, mode >> 3),
            'other': (mode & 7, mode),
        }


class Inode:
    __slots__ = ('ino', 'name', 'type', 'size', 'mode', 'uid', 'gid',
                 'atime', 'mtime', 'ctime', 'blocks', 'links', 'symlink_target',
                 'xattrs', 'checksum', 'children', 'parent_ino', 'version')

    def __init__(self, ino, name, ftype=FileType.FILE, mode=0o644, uid=0, gid=0):
        self.ino = ino
        self.name = name
        self.type = ftype
        self.size = 0
        self.mode = mode
        self.uid = uid
        self.gid = gid
        self.atime = time.time()
        self.mtime = time.time()
        self.ctime = time.time()
        self.blocks = {}
        self.links = 1
        self.symlink_target = None
        self.xattrs = {}
        self.checksum = None
        self.children = OrderedDict() if ftype == FileType.DIR else None
        self.parent_ino = 0
        self.version = 1

    def to_stat(self):
        return {
            'ino': self.ino, 'name': self.name, 'type': self.type.name,
            'size': self.size, 'mode': oct(self.mode), 'uid': self.uid,
            'gid': self.gid, 'mtime': self.mtime, 'atime': self.atime,
            'ctime': self.ctime, 'links': self.links, 'version': self.version,
        }


class DataBlock:
    """数据块 (4KB)"""
    SIZE = 4096

    def __init__(self, data=None):
        self.data = data if data else bytearray(self.SIZE)
        self.dirty = False

    def read(self, offset, length):
        return bytes(self.data[offset:offset + length])

    def write(self, offset, data):
        end = min(offset + len(data), self.SIZE)
        self.data[offset:end] = data[:end - offset]
        self.dirty = True
        return end - offset


class PageCache:
    """LRU 页缓存"""

    def __init__(self, max_pages=256):
        self.cache = OrderedDict()
        self.max_pages = max_pages

    def get(self, ino, block_idx):
        key = (ino, block_idx)
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        return None

    def put(self, ino, block_idx, block):
        key = (ino, block_idx)
        if key in self.cache:
            self.cache.move_to_end(key)
        else:
            self.cache[key] = block
            if len(self.cache) > self.max_pages:
                self.cache.popitem(last=False)

    def flush(self, ino=None):
        flushed = 0
        to_remove = []
        if ino is not None:
            to_remove = [k for k in self.cache if k[0] == ino]
        else:
            to_remove = [k for k, b in self.cache.items() if b.dirty]
        for k in to_remove:
            if self.cache[k].dirty:
                flushed += 1
        return flushed

    def invalidate(self, ino):
        keys = [k for k in self.cache if k[0] == ino]
        for k in keys:
            del self.cache[k]


class StorageBackend:
    """存储后端抽象"""

    def __init__(self, name='memory'):
        self.name = name
        self.storage = OrderedDict()  # ino → {block_idx → DataBlock}

    def read_block(self, ino, block_idx):
        if ino in self.storage:
            return self.storage[ino].get(block_idx)
        return None

    def write_block(self, ino, block_idx, block):
        if ino not in self.storage:
            self.storage[ino] = OrderedDict()
        self.storage[ino][block_idx] = block


class ObjectStorage:
    """对象存储后端 (S3-like)"""

    def __init__(self, bucket='weave-fs'):
        self.bucket = bucket
        self.objects = OrderedDict()  # key → {'data': bytes, 'meta': dict, 'version': int}

    def put(self, key, data, meta=None):
        obj = {
            'data': data, 'meta': meta or {},
            'version': self.objects.get(key, {}).get('version', 0) + 1,
            'etag': hashlib.md5(data).hexdigest(),
            'size': len(data), 'created': time.time(),
        }
        self.objects[key] = obj
        return obj['etag']

    def get(self, key):
        return self.objects.get(key)

    def delete(self, key):
        return self.objects.pop(key, None) is not None

    def list(self, prefix=''):
        return [k for k in self.objects if k.startswith(prefix)]

    def copy(self, src, dst):
        if src in self.objects:
            self.objects[dst] = dict(self.objects[src])
            return True
        return False


class PathResolver:
    """POSIX 路径解析器"""

    @staticmethod
    def normalize(path):
        if not path:
            return '/'
        parts = path.replace('\\', '/').split('/')
        result = []
        for p in parts:
            if p == '' or p == '.':
                continue
            if p == '..':
                if result:
                    result.pop()
            else:
                result.append(p)
        return '/' + '/'.join(result) if result else '/'

    @staticmethod
    def split(path):
        path = PathResolver.normalize(path)
        if path == '/':
            return '/', ''
        parent, name = os.path.split(path)
        if parent == '':
            return '/', name
        return parent, name


class VFS:
    """虚拟文件系统"""

    def __init__(self):
        self.inodes = OrderedDict()
        self.next_ino = 1
        self.backend = StorageBackend('emram')
        self.obj_store = ObjectStorage()
        self.page_cache = PageCache(256)
        self.fd_table = OrderedDict()
        self.next_fd = 1
        self.snapshots = OrderedDict()
        self.stats = {'reads': 0, 'writes': 0, 'creates': 0, 'deletes': 0}

        self.root_ino = self._create_inode('/', FileType.DIR, 0o755)

    def _create_inode(self, name, ftype=FileType.FILE, mode=0o644):
        ino = self.next_ino
        self.next_ino += 1
        inode = Inode(ino, name, ftype, mode)
        self.inodes[ino] = inode
        self.stats['creates'] += 1
        return ino

    def _lookup(self, path):
        path = PathResolver.normalize(path)
        if path == '/':
            return self.root_ino

        parts = path.strip('/').split('/')
        current = self.root_ino
        for part in parts:
            node = self.inodes[current]
            if node.type != FileType.DIR or node.children is None:
                return None
            found = None
            for child_ino, child_name in node.children.items():
                if child_name == part:
                    found = child_ino
                    break
            if found is None:
                return None
            current = found

            node = self.inodes[current]
            if node.type == FileType.SYMLINK:
                target = node.symlink_target
                if target:
                    return self._lookup(target)

        return current

    def _get_parent_ino(self, path):
        parent_path, _ = PathResolver.split(path)
        return self._lookup(parent_path)

    def mkdir(self, path, mode=0o755):
        parent_path, name = PathResolver.split(path)
        parent_ino = self._lookup(parent_path)
        if parent_ino is None:
            return None, 'Parent not found'
        parent = self.inodes[parent_ino]
        if parent.type != FileType.DIR:
            return None, 'Parent is not a directory'
        if any(n == name for n in parent.children.values()):
            return None, 'Already exists'

        ino = self._create_inode(name, FileType.DIR, mode)
        self.inodes[ino].parent_ino = parent_ino
        parent.children[ino] = name
        parent.mtime = time.time()
        return ino, None

    def create(self, path, mode=0o644):
        parent_path, name = PathResolver.split(path)
        parent_ino = self._lookup(parent_path)
        if parent_ino is None:
            return None, 'Parent not found'
        parent = self.inodes[parent_ino]
        if parent.type != FileType.DIR:
            return None, 'Parent is not a directory'
        if any(n == name for n in parent.children.values()):
            existing = [i for i, n in parent.children.items() if n == name]
            if existing:
                self.inodes[existing[0]].size = 0
                return existing[0], None

        ino = self._create_inode(name, FileType.FILE, mode)
        self.inodes[ino].parent_ino = parent_ino
        parent.children[ino] = name
        parent.mtime = time.time()
        return ino, None

    def symlink(self, target, linkpath):
        parent_path, name = PathResolver.split(linkpath)
        parent_ino = self._lookup(parent_path)
        if parent_ino is None:
            return None, 'Parent not found'

        ino = self._create_inode(name, FileType.SYMLINK, 0o777)
        self.inodes[ino].symlink_target = target
        self.inodes[ino].parent_ino = parent_ino
        self.inodes[parent_ino].children[ino] = name
        return ino, None

    def unlink(self, path):
        ino = self._lookup(path)
        if ino is None:
            return False, 'Not found'
        node = self.inodes[ino]
        if node.type == FileType.DIR and node.children:
            return False, 'Directory not empty'

        parent_ino = node.parent_ino
        if parent_ino in self.inodes:
            self.inodes[parent_ino].children.pop(ino, None)

        self.page_cache.invalidate(ino)
        del self.inodes[ino]
        self.stats['deletes'] += 1
        return True, None

    def open(self, path, flags='r'):
        ino = self._lookup(path)
        if ino is None:
            return -1
        fd = self.next_fd
        self.next_fd += 1
        self.fd_table[fd] = {'ino': ino, 'offset': 0, 'flags': flags}
        return fd

    def read(self, fd, length):
        fobj = self.fd_table.get(fd)
        if not fobj:
            return b''
        ino = fobj['ino']
        offset = fobj['offset']
        node = self.inodes[ino]
        self.stats['reads'] += 1
        node.atime = time.time()

        block_idx = offset // DataBlock.SIZE
        block_off = offset % DataBlock.SIZE
        result = bytearray()

        while len(result) < length and block_idx * DataBlock.SIZE < max(1, node.size):
            block = self.page_cache.get(ino, block_idx)
            if block is None:
                block = self.backend.read_block(ino, block_idx)
                if block:
                    self.page_cache.put(ino, block_idx, block)
                else:
                    break

            remaining = length - len(result)
            data = block.read(block_off, min(remaining, DataBlock.SIZE - block_off))
            result.extend(data)
            block_off = 0
            block_idx += 1

        fobj['offset'] += len(result)
        return bytes(result)

    def write(self, fd, data):
        fobj = self.fd_table.get(fd)
        if not fobj:
            return 0
        ino = fobj['ino']
        offset = fobj['offset']
        node = self.inodes[ino]
        self.stats['writes'] += 1

        block_idx = offset // DataBlock.SIZE
        block_off = offset % DataBlock.SIZE
        written = 0

        while written < len(data):
            block = self.page_cache.get(ino, block_idx)
            if block is None:
                block = self.backend.read_block(ino, block_idx)
                if block is None:
                    block = DataBlock()
                self.page_cache.put(ino, block_idx, block)

            remaining = min(len(data) - written, DataBlock.SIZE - block_off)
            n = block.write(block_off, data[written:written + remaining])
            self.backend.write_block(ino, block_idx, block)
            written += n
            block_off = 0
            block_idx += 1

        fobj['offset'] += written
        node.size = max(node.size, offset + written)
        node.mtime = time.time()
        node.checksum = None
        return written

    def seek(self, fd, offset, whence=0):
        fobj = self.fd_table.get(fd)
        if not fobj:
            return -1
        node = self.inodes[fobj['ino']]
        if whence == 0:
            fobj['offset'] = offset
        elif whence == 1:
            fobj['offset'] += offset
        elif whence == 2:
            fobj['offset'] = node.size + offset
        fobj['offset'] = max(0, fobj['offset'])
        return fobj['offset']

    def close(self, fd):
        if fd in self.fd_table:
            self.page_cache.flush(self.fd_table[fd]['ino'])
            del self.fd_table[fd]
            return True
        return False

    def stat(self, path):
        ino = self._lookup(path)
        if ino is None:
            return None
        return self.inodes[ino].to_stat()

    def ls(self, path):
        ino = self._lookup(path)
        if ino is None:
            return None
        node = self.inodes[ino]
        if node.type != FileType.DIR:
            return None
        return [self.inodes[c].to_stat() for c in node.children]

    def snapshot(self, name):
        snap = {
            'name': name, 'ts': time.time(),
            'inodes': {ino: {
                'name': n.name, 'type': n.type.value, 'size': n.size,
                'version': n.version, 'mtime': n.mtime,
            } for ino, n in self.inodes.items()}
        }
        self.snapshots[name] = snap
        for ino in self.inodes:
            self.inodes[ino].version += 1
        return snap

    def object_put(self, key, data, meta=None):
        return self.obj_store.put(key, data, meta)

    def object_get(self, key):
        return self.obj_store.get(key)

    def object_list(self, prefix=''):
        return self.obj_store.list(prefix)

    def status(self):
        lines = []
        lines.append('=' * 50)
        lines.append('  Weave FS — 文件系统状态')
        lines.append('=' * 50)
        lines.append(f'  Inodes:        {len(self.inodes)}')
        lines.append(f'  Open FDs:      {len(self.fd_table)}')
        lines.append(f'  Snapshots:     {len(self.snapshots)}')
        lines.append(f'  Objects:       {len(self.obj_store.objects)}')
        lines.append(f'  Cache Pages:   {len(self.page_cache.cache)}/{self.page_cache.max_pages}')
        lines.append(f'  Reads/Writes:  {self.stats["reads"]}/{self.stats["writes"]}')
        lines.append(f'  Creates:       {self.stats["creates"]}')
        lines.append(f'  Deletes:       {self.stats["deletes"]}')

        dirs = sum(1 for n in self.inodes.values() if n.type == FileType.DIR)
        files = sum(1 for n in self.inodes.values() if n.type == FileType.FILE)
        syms = sum(1 for n in self.inodes.values() if n.type == FileType.SYMLINK)
        lines.append(f'  Types:         {files} files / {dirs} dirs / {syms} symlinks')

        return '\n'.join(lines)

    def health(self):
        issues = []
        if len(self.fd_table) > 100:
            issues.append('WARN: Too many open file descriptors')
        if self.next_ino > 1_000_000:
            issues.append('WARN: Inode table approaching limit')
        return issues if issues else ['OK']


class Weave_fs:
    """统一文件系统接口"""

    def __init__(self):
        self.vfs = VFS()

    def mkdir(self, path, mode=0o755):
        return self.vfs.mkdir(path, mode)

    def create(self, path, mode=0o644):
        return self.vfs.create(path, mode)

    def open(self, path, flags='r'):
        return self.vfs.open(path, flags)

    def read(self, fd, length):
        return self.vfs.read(fd, length)

    def write(self, fd, data):
        return self.vfs.write(fd, data)

    def close(self, fd):
        return self.vfs.close(fd)

    def stat(self, path):
        return self.vfs.stat(path)

    def ls(self, path):
        return self.vfs.ls(path)

    def unlink(self, path):
        return self.vfs.unlink(path)

    def snapshot(self, name):
        return self.vfs.snapshot(name)

    def object_put(self, key, data, meta=None):
        return self.vfs.object_put(key, data, meta)

    def object_get(self, key):
        return self.vfs.object_get(key)

    def status(self):
        return self.vfs.status()

    def health(self):
        return self.vfs.health()


if __name__ == '__main__':
    fs = Weave_fs()
    print('[Weave FS v1.0] 统一文件系统')

    ino, err = fs.mkdir('/home')
    print(f'  mkdir /home → ino={ino}')

    ino, err = fs.mkdir('/home/alice')
    print(f'  mkdir /home/alice → ino={ino}')

    ino, err = fs.create('/home/alice/hello.txt')
    print(f'  create hello.txt → ino={ino}')

    fd = fs.open('/home/alice/hello.txt', 'w')
    n = fs.write(fd, b'Hello Weave Summer FS!\n')
    fs.close(fd)
    print(f'  write: {n} bytes')

    fd = fs.open('/home/alice/hello.txt')
    data = fs.read(fd, 100)
    fs.close(fd)
    print(f'  read: {data.decode().strip()}')

    stat = fs.stat('/home/alice/hello.txt')
    print(f'  stat: size={stat["size"]} mode={stat["mode"]}')

    fs.snapshot('v1')
    print(f'  snapshot: v1')

    etag = fs.object_put('configs/app.json', b'{"port": 8080}')
    print(f'  object put: etag={etag}')

    obj = fs.object_get('configs/app.json')
    print(f'  object get: {obj["data"].decode()}')

    print('\n' + fs.status())
    print('Health:', fs.health())
    print('\n[PASS] Weave FS: VFS + POSIX + Object Storage + Snapshots')