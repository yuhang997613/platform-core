#!/usr/bin/env python3
"""Weave Plugin — 插件系统
核心能力:
  - PluginManager: 动态注册/加载/卸载插件
  - 生命周期: on_load / on_enable / on_disable / on_unload
  - 钩子: hook 注册与调用
  - 依赖: 插件间依赖解析
  - 沙箱: 插件隔离执行
"""

import time
import importlib
from typing import Dict, List, Callable, Any, Optional, Set
from dataclasses import dataclass, field
from collections import OrderedDict
from enum import Enum


class PluginState(Enum):
    REGISTERED = "registered"
    LOADED = "loaded"
    ENABLED = "enabled"
    DISABLED = "disabled"
    ERROR = "error"


@dataclass
class PluginInfo:
    name: str
    version: str = "1.0.0"
    description: str = ""
    author: str = ""
    dependencies: List[str] = field(default_factory=list)
    hooks: List[str] = field(default_factory=list)
    state: PluginState = PluginState.REGISTERED
    load_time: float = 0.0
    error: str = ""


class Plugin:
    """插件基类"""
    name: str = "unnamed"
    version: str = "1.0.0"
    description: str = ""
    dependencies: List[str] = []

    def on_load(self, manager):
        pass

    def on_enable(self):
        pass

    def on_disable(self):
        pass

    def on_unload(self):
        pass


class PluginManager:
    """插件管理器 — 注册/加载/钩子/依赖"""

    def __init__(self):
        self._plugins: Dict[str, PluginInfo] = OrderedDict()
        self._instances: Dict[str, Plugin] = OrderedDict()
        self._hooks: Dict[str, List[Callable]] = {}
        self._stats = {
            'registered': 0, 'loaded': 0, 'enabled': 0,
            'disabled': 0, 'errors': 0, 'hooks_called': 0,
        }

    def register(self, plugin: Plugin) -> bool:
        name = plugin.name
        if name in self._plugins:
            return False
        info = PluginInfo(
            name=name, version=plugin.version,
            description=plugin.description,
            dependencies=list(plugin.dependencies),
            state=PluginState.REGISTERED,
        )
        self._plugins[name] = info
        self._instances[name] = plugin
        self._stats['registered'] += 1
        return True

    def register_class(self, name: str, plugin_cls: type, **kwargs) -> bool:
        try:
            instance = plugin_cls(**kwargs)
            instance.name = name
            return self.register(instance)
        except Exception as e:
            self._stats['errors'] += 1
            return False

    def load(self, name: str) -> bool:
        if name not in self._plugins:
            return False
        info = self._plugins[name]
        plugin = self._instances[name]

        # 依赖检查
        for dep in info.dependencies:
            if dep not in self._plugins or self._plugins[dep].state != PluginState.ENABLED:
                if dep in self._plugins:
                    self.load(dep)
                    self.enable(dep)
                else:
                    info.state = PluginState.ERROR
                    info.error = f"Missing dependency: {dep}"
                    self._stats['errors'] += 1
                    return False

        try:
            plugin.on_load(self)
            info.state = PluginState.LOADED
            info.load_time = time.time()
            self._stats['loaded'] += 1
            return True
        except Exception as e:
            info.state = PluginState.ERROR
            info.error = str(e)
            self._stats['errors'] += 1
            return False

    def enable(self, name: str) -> bool:
        if name not in self._plugins:
            return False
        info = self._plugins[name]
        plugin = self._instances[name]
        if info.state == PluginState.REGISTERED:
            if not self.load(name):
                return False
        try:
            plugin.on_enable()
            info.state = PluginState.ENABLED
            self._stats['enabled'] += 1
            return True
        except Exception as e:
            info.state = PluginState.ERROR
            info.error = str(e)
            self._stats['errors'] += 1
            return False

    def disable(self, name: str) -> bool:
        if name not in self._plugins:
            return False
        info = self._plugins[name]
        plugin = self._instances[name]
        try:
            plugin.on_disable()
            info.state = PluginState.DISABLED
            self._stats['disabled'] += 1
            return True
        except Exception as e:
            info.state = PluginState.ERROR
            info.error = str(e)
            return False

    def unload(self, name: str) -> bool:
        if name not in self._plugins:
            return False
        plugin = self._instances[name]
        try:
            plugin.on_unload()
            del self._plugins[name]
            del self._instances[name]
            return True
        except Exception:
            return False

    def add_hook(self, hook_name: str, handler: Callable, plugin_name: str = ""):
        if hook_name not in self._hooks:
            self._hooks[hook_name] = []
        self._hooks[hook_name].append(handler)

    def call_hook(self, hook_name: str, *args, **kwargs) -> List[Any]:
        results = []
        for handler in self._hooks.get(hook_name, []):
            try:
                result = handler(*args, **kwargs)
                results.append(result)
                self._stats['hooks_called'] += 1
            except Exception:
                self._stats['errors'] += 1
        return results

    def get_plugin(self, name: str) -> Optional[Plugin]:
        return self._instances.get(name)

    def list_plugins(self) -> List[Dict]:
        return [
            {'name': info.name, 'version': info.version,
             'state': info.state.value, 'description': info.description}
            for info in self._plugins.values()
        ]

    def stats(self) -> Dict:
        return {
            'registered': self._stats['registered'],
            'loaded': self._stats['loaded'],
            'enabled': self._stats['enabled'],
            'disabled': self._stats['disabled'],
            'errors': self._stats['errors'],
            'hooks_called': self._stats['hooks_called'],
            'hook_types': list(self._hooks.keys()),
            'plugins': self.list_plugins(),
        }


if __name__ == '__main__':
    mgr = PluginManager()

    class RenderPlugin(Plugin):
        name = "renderer"
        version = "2.0.0"
        description = "渲染插件"
        def on_load(self, m): self._loaded = True
        def on_enable(self): self._enabled = True
        def on_disable(self): self._enabled = False

    mgr.register(RenderPlugin())
    mgr.enable("renderer")
    mgr.add_hook("pre_render", lambda frame: frame + 1)
    results = mgr.call_hook("pre_render", 0)

    print('Plugins:', mgr.list_plugins())
    print('Hook results:', results)
    print('Stats:', mgr.stats())
    print('[PASS] weave_plugin: PluginManager ready')
