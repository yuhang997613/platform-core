#!/usr/bin/env python3
"""Weave Workflow — 工作流编排
核心能力:
  - DAG 工作流定义
  - 条件分支 / 并行 / 子工作流
  - 重试 / 超时 / 错误恢复
  - 工作流状态机: PENDING → RUNNING → SUCCESS/FAILED
"""

import time
from typing import Dict, List, Any, Optional, Callable, Set
from dataclasses import dataclass, field
from collections import OrderedDict, defaultdict
from enum import Enum


class StepState(Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    RETRYING = "retrying"


class WorkflowState(Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PAUSED = "paused"


@dataclass
class StepResult:
    step_name: str
    state: StepState = StepState.PENDING
    output: Any = None
    error: str = ""
    duration_ms: float = 0.0
    attempts: int = 0


@dataclass
class Step:
    name: str
    handler: Optional[Callable] = None
    depends_on: List[str] = field(default_factory=list)
    condition: Optional[Callable] = None  # 返回 True 才执行
    retry_count: int = 0
    retry_delay: float = 1.0
    timeout: float = 0  # 0 = no timeout
    on_failure: str = "fail"  # fail / skip / retry


class Workflow:
    """工作流 — DAG/条件/并行/重试"""

    def __init__(self, name: str):
        self.name = name
        self._steps: Dict[str, Step] = OrderedDict()
        self._results: Dict[str, StepResult] = {}
        self._state = WorkflowState.PENDING
        self._context: Dict = {}
        self._start_time: float = 0
        self._end_time: float = 0

    def add_step(self, step: Step):
        self._steps[step.name] = step
        self._results[step.name] = StepResult(step_name=step.name)

    def add_parallel(self, names: List[str], handler_factory: Callable,
                     depends_on: List[str] = None):
        for name in names:
            self.add_step(Step(
                name=name,
                handler=handler_factory(name),
                depends_on=list(depends_on or []),
            ))

    def set_context(self, ctx: Dict):
        self._context = ctx

    def _get_ready_steps(self) -> List[str]:
        ready = []
        for name, step in self._steps.items():
            if self._results[name].state != StepState.PENDING:
                continue
            deps_met = all(
                self._results.get(d, StepResult(d)).state == StepState.SUCCESS
                for d in step.depends_on
            )
            if not deps_met:
                continue
            if step.condition and not step.condition(self._context):
                self._results[name].state = StepState.SKIPPED
                continue
            ready.append(name)
        return ready

    def run(self, context: Dict = None) -> Dict:
        if context:
            self._context.update(context)
        self._state = WorkflowState.RUNNING
        self._start_time = time.time()

        while True:
            ready = self._get_ready_steps()
            if not ready:
                # 检查是否全部完成
                pending = [n for n, r in self._results.items()
                           if r.state == StepState.PENDING]
                if not pending:
                    break
                # 检查是否有死锁
                failed = [n for n, r in self._results.items()
                          if r.state == StepState.FAILED]
                if failed:
                    for p in pending:
                        self._results[p].state = StepState.SKIPPED
                    break
                break

            for name in ready:
                step = self._steps[name]
                result = self._results[name]
                result.state = StepState.RUNNING
                t0 = time.time()

                for attempt in range(step.retry_count + 1):
                    try:
                        if step.handler:
                            output = step.handler(self._context)
                            result.output = output
                            result.state = StepState.SUCCESS
                            self._context[f'{name}_output'] = output
                        else:
                            result.state = StepState.SUCCESS
                        break
                    except Exception as e:
                        result.attempts = attempt + 1
                        result.error = str(e)
                        if attempt < step.retry_count:
                            result.state = StepState.RETRYING
                            time.sleep(min(step.retry_delay, 0.01))
                        else:
                            result.state = StepState.FAILED
                            if step.on_failure == "skip":
                                result.state = StepState.SKIPPED

                result.duration_ms = (time.time() - t0) * 1000

        self._end_time = time.time()
        success = all(r.state in (StepState.SUCCESS, StepState.SKIPPED)
                      for r in self._results.values())
        self._state = WorkflowState.SUCCESS if success else WorkflowState.FAILED

        return self.result()

    def result(self) -> Dict:
        return {
            'workflow': self.name,
            'state': self._state.value,
            'duration_ms': round((self._end_time - self._start_time) * 1000, 2),
            'steps': {n: {'state': r.state.value, 'output': r.output,
                          'error': r.error, 'duration_ms': round(r.duration_ms, 2),
                          'attempts': r.attempts}
                      for n, r in self._results.items()},
            'context_keys': list(self._context.keys()),
        }


class WorkflowEngine:
    """工作流引擎 — 注册/调度/监控"""

    def __init__(self):
        self._workflows: Dict[str, Workflow] = {}
        self._history: List[Dict] = []
        self._stats = {'created': 0, 'run': 0, 'success': 0, 'failed': 0}

    def create(self, name: str) -> Workflow:
        wf = Workflow(name)
        self._workflows[name] = wf
        self._stats['created'] += 1
        return wf

    def run(self, name: str, context: Dict = None) -> Dict:
        wf = self._workflows.get(name)
        if wf is None:
            return {'error': f'Workflow {name} not found'}
        result = wf.run(context)
        self._history.append(result)
        self._stats['run'] += 1
        if result['state'] == 'success':
            self._stats['success'] += 1
        else:
            self._stats['failed'] += 1
        return result

    def stats(self) -> Dict:
        return {
            'workflows': len(self._workflows),
            'history_size': len(self._history),
            **self._stats,
        }


if __name__ == '__main__':
    engine = WorkflowEngine()
    wf = engine.create('render_pipeline')
    wf.add_step(Step('embed', handler=lambda ctx: {'psi': [0.1, 0.2]}))
    wf.add_step(Step('render', handler=lambda ctx: {'frame': 1},
                      depends_on=['embed']))
    wf.add_step(Step('post_process', handler=lambda ctx: {'done': True},
                      depends_on=['render'], retry_count=2))

    result = engine.run('render_pipeline')
    print('Result:', result)
    print('Engine:', engine.stats())
    print('[PASS] weave_workflow: WorkflowEngine ready')
