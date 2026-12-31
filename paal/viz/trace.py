"""
Black-box JIT event recorder: captures compile, tier-up, vault-load, failure, and deopt-snapshot events into a
JSON-serializable `JitTrace` that can be saved to disk, reloaded offline, rendered into static HTML (`paal.viz.html`),
or streamed by future live-inspection tooling.
"""
import datetime
import json
import os
import pathlib
import sys
import threading
import time
import types
import typing as ta
import weakref

from .. import _rt
from ..runtime import RuntimeTraceEvent
from ..runtime import add_runtime_trace_listener
from ..runtime import get_runtime_compiled_codes
from ..runtime import remove_runtime_trace_listener
from ..utils import dataclasses as dc


if ta.TYPE_CHECKING:
    from .capture import FunctionView


##


TRACE_FORMAT_VERSION = 1


def _infer_module(code: types.CodeType, metadata: ta.Mapping[str, ta.Any] | None = None) -> str:
    if metadata is not None:
        mod = metadata.get('module')
        if isinstance(mod, str) and mod:
            return mod
    fn = code.co_filename
    if not fn or fn.startswith('<'):
        return '<dynamic>'
    stem = os.path.splitext(os.path.basename(fn))[0]
    parent = os.path.basename(os.path.dirname(fn))
    if stem == '__init__' and parent:
        return parent
    return f'{parent}.{stem}' if parent and parent not in ('.', '/', '') else stem


@dc.dataclass(frozen=True, slots=True)
class JitEvent:
    """One recorded JIT lifecycle event on a monotonic timeline."""

    seq: int
    t_rel_ms: float
    kind: str  # 'compiled' | 'failed' | 'deopt_snapshot'
    qualname: str
    module: str
    filename: str
    lineno: int
    tier: str = ''
    engine_kind: str = ''
    code_bytes: int = 0
    frameless: bool = False
    typed: int = 0
    generic: int = 0
    leaves: int = 0
    sides: int = 0
    compile_ms: float = 0.0
    from_vault: bool = False
    deopts: int = 0
    native_calls: int = 0
    reason: str = ''
    detail: str = ''

    def to_dict(self) -> dict[str, ta.Any]:
        return dc.asdict(self)

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> JitEvent:
        return cls(
            seq=int(data['seq']),
            t_rel_ms=float(data['t_rel_ms']),
            kind=str(data['kind']),
            qualname=str(data['qualname']),
            module=str(data.get('module', '<unknown>')),
            filename=str(data.get('filename', '')),
            lineno=int(data.get('lineno', 0)),
            tier=str(data.get('tier', '')),
            engine_kind=str(data.get('engine_kind', '')),
            code_bytes=int(data.get('code_bytes', 0)),
            frameless=bool(data.get('frameless', False)),
            typed=int(data.get('typed', 0)),
            generic=int(data.get('generic', 0)),
            leaves=int(data.get('leaves', 0)),
            sides=int(data.get('sides', 0)),
            compile_ms=float(data.get('compile_ms', 0.0)),
            from_vault=bool(data.get('from_vault', False)),
            deopts=int(data.get('deopts', 0)),
            native_calls=int(data.get('native_calls', 0)),
            reason=str(data.get('reason', '')),
            detail=str(data.get('detail', '')),
        )


class JitTrace:
    """
    Records live JIT compile and failure events as a thread-safe timeline.

    Use as a context manager (`with JitTrace() as trace: ...`) or call `.start()` / `.stop()` explicitly. Code objects
    are referenced weakly so tracing never pins dead code objects in memory.
    """

    def __init__(
            self,
            *,
            meta: ta.Mapping[str, ta.Any] | None = None,
            events: ta.Sequence[JitEvent] = (),
            max_events: int = 100_000,
    ) -> None:
        super().__init__()
        build = _rt.get_build_info()
        self.meta: dict[str, ta.Any] = {
            'format_version': TRACE_FORMAT_VERSION,
            'python_version': sys.version.split()[0],
            'platform': build.get('platform', sys.platform),
            'arch': build.get('machine', ''),
            'started_at_utc': datetime.datetime.now(datetime.UTC).isoformat(),
            **(dict(meta) if meta is not None else {}),
        }
        self._lock = threading.Lock()
        self._t0 = time.perf_counter()
        self._events: list[JitEvent] = list(events)
        self._max_events = max(1, int(max_events))
        self._codes: dict[int, weakref.ref[types.CodeType]] = {}
        self._active = False

    def start(self) -> ta.Self:
        with self._lock:
            if self._active:
                return self
            self._t0 = time.perf_counter()
            self._active = True
        add_runtime_trace_listener(self._on_event)
        return self

    def stop(self) -> None:
        with self._lock:
            if not self._active:
                return
            self._active = False
        remove_runtime_trace_listener(self._on_event)
        self.meta['code_arena'] = _rt.code_arena_stats()

    def __enter__(self) -> ta.Self:
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.stop()

    @property
    def events(self) -> list[JitEvent]:
        with self._lock:
            return list(self._events)

    def live_codes(self) -> list[types.CodeType]:
        """Still-alive code objects observed during this trace (in first-seen order)."""

        with self._lock:
            refs = list(self._codes.items())
        out: list[types.CodeType] = []
        dead: list[int] = []
        for cid, ref in refs:
            code = ref()
            if code is not None:
                out.append(code)
            else:
                dead.append(cid)
        if dead:
            with self._lock:
                for cid in dead:
                    if (cur := self._codes.get(cid)) is not None and cur() is None:
                        del self._codes[cid]
        return out

    def _remember_code(self, code: types.CodeType) -> None:
        cid = id(code)
        if cid not in self._codes:
            self._codes[cid] = weakref.ref(code)

    def _on_event(self, event: RuntimeTraceEvent) -> None:
        kind = event.kind
        code = event.code
        payload = event.payload
        t_rel = (time.perf_counter() - self._t0) * 1000.0
        state = _rt.get_code_state(code)
        if kind == 'compiled' and isinstance(payload, ta.Mapping):
            md = payload
            ev_kwargs: dict[str, ta.Any] = {
                'tier': str(md.get('tier', '')),
                'engine_kind': str(md.get('kind', '')),
                'code_bytes': int(md.get('code_bytes', 0)),
                'frameless': md.get('frameless_offset') is not None,
                'typed': int(md.get('typed', 0)),
                'generic': int(md.get('generic', 0)),
                'leaves': int(md.get('leaves', 0)),
                'sides': int(md.get('sides', 0)),
                'compile_ms': round(float(md.get('compile_seconds', 0.0)) * 1000.0, 3),
                'from_vault': bool(md.get('from_cache', False)),
                'deopts': int(state.get('deopts', 0)),
                'native_calls': int(state.get('native_calls', 0)),
            }
            mod = _infer_module(code, md)
        elif kind == 'evicted':
            ev_kwargs = {
                'deopts': int(state.get('deopts', 0)),
                'native_calls': int(state.get('native_calls', 0)),
                'reason': 'evicted',
            }
            mod = _infer_module(code)
        else:
            ev_kwargs = {
                'deopts': int(state.get('deopts', 0)),
                'native_calls': int(state.get('native_calls', 0)),
                'reason': str(getattr(payload, 'reason', '')),
                'detail': str(getattr(payload, 'detail', ''))[:2000],
            }
            mod = _infer_module(code)

        with self._lock:
            self._remember_code(code)
            if len(self._events) >= self._max_events:
                return
            seq = len(self._events)
            self._events.append(JitEvent(
                seq=seq,
                t_rel_ms=round(t_rel, 3),
                kind=kind,
                qualname=code.co_qualname,
                module=mod,
                filename=code.co_filename,
                lineno=code.co_firstlineno,
                **ev_kwargs,
            ))

    def snapshot_deopts(
            self,
            codes: ta.Sequence[types.CodeType] | None = None,
            *,
            include_zero: bool = False,
    ) -> list[JitEvent]:
        """Record current deopt and native-call counters for live compiled functions."""

        target_codes = list(codes) if codes is not None else (self.live_codes() or get_runtime_compiled_codes())
        added: list[JitEvent] = []
        t_rel = round((time.perf_counter() - self._t0) * 1000.0, 3)
        for code in target_codes:
            state = _rt.get_code_state(code)
            deopts = int(state.get('deopts', 0))
            calls = int(state.get('native_calls', 0))
            if not include_zero and deopts == 0 and calls == 0:
                continue
            with self._lock:
                self._remember_code(code)
                if len(self._events) >= self._max_events:
                    break
                ev = JitEvent(
                    seq=len(self._events),
                    t_rel_ms=t_rel,
                    kind='deopt_snapshot',
                    qualname=code.co_qualname,
                    module=_infer_module(code),
                    filename=code.co_filename,
                    lineno=code.co_firstlineno,
                    deopts=deopts,
                    native_calls=calls,
                )
                self._events.append(ev)
                added.append(ev)
        return added

    def capture_views(
            self,
            *,
            arch: str | None = None,
            limit: int = 64,
            include_frameless: bool = True,
    ) -> list[FunctionView]:
        """Snapshot IR / QBE IL / native ASM views for live functions seen in this trace."""

        from .capture import capture_session  # noqa: PLC0415

        codes = self.live_codes()
        return capture_session(
            codes=codes or None,
            arch=arch,
            limit=limit,
            include_frameless=include_frameless,
        )

    def summary(self) -> dict[str, ta.Any]:
        evs = self.events
        compiled = [e for e in evs if e.kind == 'compiled']
        failed = [e for e in evs if e.kind == 'failed']
        return {
            'total_events': len(evs),
            'compiled': len(compiled),
            'optimizing': sum(1 for e in compiled if e.tier == 'optimizing'),
            'first_tier': sum(1 for e in compiled if e.tier == 'first'),
            'from_vault': sum(1 for e in compiled if e.from_vault),
            'frameless': sum(1 for e in compiled if e.frameless),
            'failed': len(failed),
            'total_code_bytes': sum(e.code_bytes for e in compiled),
            'total_compile_ms': round(sum(e.compile_ms for e in compiled), 3),
        }

    def to_dict(self) -> dict[str, ta.Any]:
        return {
            'meta': dict(self.meta),
            'summary': self.summary(),
            'events': [e.to_dict() for e in self.events],
        }

    def to_json(self, *, indent: int | None = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def save(self, path: str | os.PathLike[str]) -> pathlib.Path:
        out = pathlib.Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(self.to_json(), encoding='utf-8')
        return out

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> JitTrace:
        raw_meta = data.get('meta')
        meta = dict(raw_meta) if isinstance(raw_meta, ta.Mapping) else {}
        raw_events = data.get('events', ())
        events = [JitEvent.from_dict(e) for e in raw_events if isinstance(e, ta.Mapping)]
        return cls(meta=meta, events=events)

    @classmethod
    def from_json(cls, text: str) -> JitTrace:
        return cls.from_dict(json.loads(text))

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> JitTrace:
        return cls.from_json(pathlib.Path(path).read_text(encoding='utf-8'))
