"""
EXPERIMENT (docs/70): the optimizing tier compiled straight from the interpreter's inline caches.

The built-in engine's optimizing tier plans from type feedback its own baseline tier recorded (paal.feedback): per
instrumented site, the type each operand was; per call site, the callee. The interpreter keeps the same knowledge -
when no eval-frame hook is installed, which stops it specializing every call of a Python function - in the bytecode
itself: the specialized opcode at a site, and in the site's cache the version of the type or function it guards.

`CacheFeedback` is that knowledge in the shape the optimizing tier already reads: an object with FeedbackBuffer's
`readout()`. Nothing else of the tier changes. With it a function can go from the interpreter to optimized code with
no baseline tier in between, and no hook: `compile_function` compiles it, attaches the code and has the function
entered through its vectorcall slot (_rt.set_function_entry).

What the caches do not hold is objects: a cache has a type's version, a function's version, and in the free-threaded
build CPython keeps no table from either back to the type or the function (Objects/typeobject.c
_PyType_LookupByVersion returns NULL there; Objects/funcobject.c _PyFunction_SetVersion skips its cache). `Tables`
is that table, and here it is FOUND BY WALKING THE HEAP (gc.get_objects) - which nothing of paal may do outside an
experiment (docs/63). What would fill it in earnest is the open question this experiment is for: types and functions
noted by running code, as the baseline tier's recording notes them now.

    CacheFeedback       a code object's caches, read as feedback (INFER: a receiver type guessed where there is none)
    MergedFeedback      ... and a recording where the interpreter ran an instruction unspecialized - rote's code
                        compiled with paal.rote.compiler.RECORD (docs/70, experiment C)
    snapshot            the caches read now, for compiles made later: once a function has an entry of its own the
                        sites that call it stop naming it
    compile_function    the optimizing compile from these, attached, the function entered by vectorcall
    withdraw_stormed    what the runtime's deopt-storm recompile does, for a driver that has no runtime

The drivers are paal/explore/cf.py (caches alone) and ladder.py (a rote recording stage first).
"""
import dis
import gc
import opcode
import time
import types
import typing as ta
import weakref

from .. import _rt
from ..baseline import inline
from ..baseline.opto import OptoCompiler
from ..compiler import CompileFailure
from ..feedback import SiteFeedback
from ..feedback import TypeFeedback
from ..runtime import _RUNTIME
from ..runtime import _globals_of


##


_GENERATOR_FLAGS = 0x20 | 0x80 | 0x200

# whether a site the interpreter did not specialize is given a receiver type by inference (CacheFeedback._build)
INFER = True

# how a recording is merged (MergedFeedback): 'all' sites the caches have no answer for, or the 'unspecialized' only;
# and whether a callee's recording is used for its spliced body (one record, whoever called) or only a function's own
MERGE = 'unspecialized'
MERGE_CALLEES = False

UNOBSERVED = TypeFeedback('unobserved')
POLYMORPHIC = TypeFeedback('polymorphic')

_HEADS: ta.Mapping[str, str] = {s: head for head, specs in opcode._specializations.items() for s in specs}  # type: ignore[attr-defined]  # noqa: SLF001


def _fresh_counter() -> int:
    # an adaptive instruction's counter as the compiler leaves it: what a site never executed still has
    def probe(x: ta.Any) -> ta.Any:
        return x.a

    raw = probe.__code__._co_code_adaptive  # type: ignore[attr-defined]  # noqa: SLF001
    for ins in dis.get_instructions(probe):
        if ins.opname == 'LOAD_ATTR':
            return int.from_bytes(raw[ins.offset + 2:ins.offset + 4], 'little')
    raise RuntimeError


_FRESH = _fresh_counter()


def mono(tp: type | None) -> TypeFeedback:
    return TypeFeedback('monomorphic', tp) if tp is not None else POLYMORPHIC


class Tables:
    """version -> type, version -> function: see the module's docstring for where this must not come from."""

    def __init__(self) -> None:
        super().__init__()

        self.types: dict[int, type] = {}
        self.functions: dict[int, types.FunctionType] = {}
        self.by_code: dict[types.CodeType, list[types.FunctionType]] = {}

    def scan(self) -> 'Tables':
        for o in gc.get_objects():
            if isinstance(o, type):
                v = _rt.peek_version(o)
                if v:
                    self.types[v] = o
            elif type(o) is types.FunctionType:
                v = _rt.peek_version(o)
                if v:
                    self.functions[v] = o
                self.by_code.setdefault(o.__code__, []).append(o)
        for tp in (int, float, str, bool, list, tuple, dict, set, frozenset, type(None), types.ModuleType, type):
            v = _rt.peek_version(tp)
            if v:
                self.types[v] = tp
        return self


class CacheFeedback:
    """A code object's inline caches, as they stand in the calling thread's copy of its bytecode, read as feedback."""

    def __init__(self, code: types.CodeType, tables: Tables) -> None:
        super().__init__()

        self._code = code
        self._tables = tables
        self._out: dict[int, SiteFeedback] | None = None
        self.inferred = 0  # sites the interpreter left unspecialized that got a receiver type by inference (INFER)
        self.unspecialized: set[int] = set()  # the sites that ran and that the interpreter left on their head opcode
        self.sites: dict[int, ta.Any] = {}  # (FeedbackBuffer's: nothing is recorded into this one)

    def readout(
            self,
            resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
    ) -> dict[int, SiteFeedback]:
        if self._out is None:
            self._out = self._build()
        return self._out

    def _build(self) -> dict[int, SiteFeedback]:
        code = self._code
        raw: bytes = code._co_code_adaptive  # type: ignore[attr-defined]  # noqa: SLF001
        tables = self._tables

        def u16(offset: int, unit: int) -> int:
            return int.from_bytes(raw[offset + 2 * unit:offset + 2 * unit + 2], 'little')

        def u32(offset: int, unit: int) -> int:
            return u16(offset, unit) | (u16(offset, unit + 1) << 16)

        # What put the receiver of an attribute site on the stack, when it is the instruction before and nothing
        # jumps in between: a local (its name) or a global (its value now, in the first known function's dicts).
        # A site the interpreter left unspecialized has no type in its cache; INFER gives it one where there is one
        # to be had without running anything: a global's own, or the one type the same local has at every site of
        # the function where the interpreter did specialize. A guess, as feedback is: what is planned on it guards.
        producers: dict[int, tuple[str, ta.Any]] = {}
        if INFER:
            fns = tables.by_code.get(code)
            g = fns[0].__globals__ if fns else {}
            bi = fns[0].__builtins__ if fns else {}
            prev: ta.Any = None
            for ins in dis.get_instructions(code):
                if prev is not None and not ins.is_jump_target and ins.opname in ('LOAD_ATTR', 'STORE_ATTR'):
                    if prev.opname in ('LOAD_FAST', 'LOAD_FAST_BORROW', 'LOAD_FAST_CHECK'):
                        producers[ins.offset] = ('local', prev.argval)
                    elif prev.opname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
                        producers[ins.offset] = ('local', prev.argval[1])
                    elif prev.opname == 'LOAD_GLOBAL' and isinstance(prev.argval, str):
                        name = prev.argval
                        if name in g:
                            producers[ins.offset] = ('global', g[name])
                        elif isinstance(bi, dict) and name in bi:
                            producers[ins.offset] = ('global', bi[name])
                prev = ins
        local_types: dict[str, set[type]] = {}
        if producers:
            for ins in dis.get_instructions(code, adaptive=True):
                form = ins.opname
                head = _HEADS.get(form, form)
                if form != head and head in ('LOAD_ATTR', 'STORE_ATTR') and ins.offset in producers:
                    kind, what = producers[ins.offset]
                    if kind == 'local' and form not in (
                            'LOAD_ATTR_MODULE', 'LOAD_ATTR_CLASS', 'LOAD_ATTR_CLASS_WITH_METACLASS_CHECK'):
                        tp = tables.types.get(u32(ins.offset, 2))
                        if tp is not None:
                            local_types.setdefault(what, set()).add(tp)

        def infer(off: int) -> TypeFeedback | None:
            found = producers.get(off)
            if found is None:
                return None
            kind, what = found
            if kind == 'global':
                self.inferred += 1
                if isinstance(what, type):
                    return TypeFeedback('monomorphic', type(what), receiver=what)
                return mono(type(what))
            tps = local_types.get(what)
            if tps is not None and len(tps) == 1:
                self.inferred += 1
                return mono(next(iter(tps)))
            return None

        out: dict[int, SiteFeedback] = {}
        for ins in dis.get_instructions(code, adaptive=True):
            form = ins.opname
            head = _HEADS.get(form, form)
            off = ins.offset
            if head not in _SITES:
                continue
            specialized = form != head
            ran = specialized or (head in opcode._specializations and u16(off, 1) != _FRESH)  # type: ignore[attr-defined]  # noqa: SLF001
            other = POLYMORPHIC if ran else UNOBSERVED
            if ran and not specialized:
                self.unspecialized.add(off)
            ops: tuple[TypeFeedback, ...]

            if head == 'BINARY_OP':
                pair = _BINARY.get(form)
                ops = (mono(pair[0]), mono(pair[1]) if pair[1] is not None else other) if pair else (other, other)
            elif head == 'COMPARE_OP':
                tp = _COMPARE.get(form)
                ops = (mono(tp), mono(tp)) if tp else (other, other)
            elif head == 'TO_BOOL':
                tp = _TO_BOOL.get(form)
                if form == 'TO_BOOL_ALWAYS_TRUE':
                    tp = tables.types.get(u32(off, 2))
                ops = (mono(tp) if specialized else other,)
            elif head == 'CONTAINS_OP':
                ops = (other, mono(dict)) if form == 'CONTAINS_OP_DICT' else (other, other)
            elif head == 'LOAD_ATTR':
                ops = (self._receiver(form, u32(off, 2)) if specialized else (ran and infer(off)) or other,)
            elif head == 'STORE_ATTR':
                ops = (other, mono(tables.types.get(u32(off, 2))) if specialized else (ran and infer(off)) or other)
            elif head == 'STORE_SUBSCR':
                if form == 'STORE_SUBSCR_LIST_INT':
                    ops = (other, mono(list), mono(int))
                elif form == 'STORE_SUBSCR_DICT':
                    ops = (other, mono(dict), other)
                else:
                    ops = (other, other, other)
            elif head in ('CALL', 'CALL_KW'):
                ops = (self._callee(form, u32(off, 2)) if specialized else other,)
            elif head == 'LOAD_SUPER_ATTR':
                ops = (other, other, other)
            elif head == 'IS_OP':
                ops = (UNOBSERVED, UNOBSERVED)
            else:  # UNARY_*, DELETE_ATTR: not the interpreter's to specialize
                ops = (UNOBSERVED,)
            out[off] = SiteFeedback(off, head, ops)
        return out

    def _receiver(self, form: str, version: int) -> TypeFeedback:
        if form == 'LOAD_ATTR_MODULE':
            return mono(types.ModuleType)
        tp = self._tables.types.get(version)
        if tp is None:
            return POLYMORPHIC
        if form in ('LOAD_ATTR_CLASS', 'LOAD_ATTR_CLASS_WITH_METACLASS_CHECK'):
            return TypeFeedback('monomorphic', type(tp), receiver=tp)  # the version is the class's own
        return mono(tp)

    def _callee(self, form: str, version: int) -> TypeFeedback:
        tables = self._tables
        if form in ('CALL_PY_EXACT_ARGS', 'CALL_PY_GENERAL', 'CALL_KW_PY'):
            fn = tables.functions.get(version)
            return TypeFeedback('monomorphic', None, code=fn.__code__) if fn is not None else POLYMORPHIC
        if form in ('CALL_BOUND_METHOD_EXACT_ARGS', 'CALL_BOUND_METHOD_GENERAL', 'CALL_KW_BOUND_METHOD'):
            fn = tables.functions.get(version)
            return TypeFeedback('monomorphic', None, code=fn.__code__, bound=True) if fn is not None else POLYMORPHIC
        if form == 'CALL_ALLOC_AND_ENTER_INIT':
            return mono(tables.types.get(version))
        if form == 'CALL_TYPE_1':
            return mono(type)
        if form == 'CALL_STR_1':
            return mono(str)
        if form == 'CALL_TUPLE_1':
            return mono(tuple)
        if form == 'CALL_ISINSTANCE':
            return TypeFeedback('monomorphic', None, builtin=isinstance, c_function=True)
        if form == 'CALL_LEN':
            return TypeFeedback('monomorphic', None, builtin=len, c_function=True)
        if form.startswith(('CALL_BUILTIN_O', 'CALL_BUILTIN_FAST', 'CALL_METHOD_DESCRIPTOR')):
            return TypeFeedback('monomorphic', None, c_function=True)
        return POLYMORPHIC


class MergedFeedback:
    """
    The caches where the interpreter specialized, and where it did not - or the cache names something `Tables`
    cannot find - what a recording stage observed there (a FeedbackBuffer of rote's code compiled with RECORD: the
    baseline tier's recording, on the paths the interpreter's forms did not take).
    """

    def __init__(
            self,
            cache: CacheFeedback,
            recorded: ta.Any,
            resolve_code: ta.Callable[[int], types.CodeType | None],
    ) -> None:
        super().__init__()

        self._cache = cache
        self._recorded = recorded
        self._resolve_code = resolve_code
        self._out: dict[int, SiteFeedback] | None = None
        self.sites: dict[int, ta.Any] = {}
        self.from_recording = 0  # operands whose answer is the recording's

    def readout(
            self,
            resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
    ) -> dict[int, SiteFeedback]:
        if self._out is not None:
            return self._out
        out = dict(self._cache.readout())
        rec = self._recorded.readout(resolve_code=self._resolve_code) if self._recorded is not None else {}
        for off, site in rec.items():
            have = out.get(off)
            if have is None or len(have.operands) != len(site.operands):
                out[off] = site
                continue
            # MERGE == 'unspecialized': the recording speaks only where the interpreter ran the instruction on its
            # head opcode. Rote's code records on the paths its fast paths did not take - at a site the interpreter
            # did specialize those are the misses, and a recording of the misses alone is the wrong type.
            if MERGE == 'unspecialized' and off not in self._cache.unspecialized:
                continue
            ops = []
            for mine, theirs in zip(have.operands, site.operands):
                known = mine.state == 'monomorphic' and (
                    mine.type is not None or mine.code is not None or mine.builtin is not None or mine.c_function)
                if not known and theirs.state != 'unobserved':
                    ops.append(theirs)
                    self.from_recording += 1
                else:
                    ops.append(mine)
            out[off] = SiteFeedback(off, have.op, tuple(ops))
        self._out = out
        return out


_SITES = frozenset({
    'BINARY_OP', 'COMPARE_OP', 'TO_BOOL', 'CONTAINS_OP', 'LOAD_ATTR', 'STORE_ATTR', 'STORE_SUBSCR', 'CALL', 'CALL_KW',
    'LOAD_SUPER_ATTR', 'IS_OP', 'UNARY_NEGATIVE', 'UNARY_INVERT', 'UNARY_NOT', 'DELETE_ATTR',
})

_BINARY: ta.Mapping[str, tuple[type, type | None]] = {
    'BINARY_OP_ADD_INT': (int, int),
    'BINARY_OP_SUBTRACT_INT': (int, int),
    'BINARY_OP_MULTIPLY_INT': (int, int),
    'BINARY_OP_ADD_FLOAT': (float, float),
    'BINARY_OP_SUBTRACT_FLOAT': (float, float),
    'BINARY_OP_MULTIPLY_FLOAT': (float, float),
    'BINARY_OP_ADD_UNICODE': (str, str),
    'BINARY_OP_INPLACE_ADD_UNICODE': (str, str),
    'BINARY_OP_SUBSCR_LIST_INT': (list, int),
    'BINARY_OP_SUBSCR_TUPLE_INT': (tuple, int),
    'BINARY_OP_SUBSCR_STR_INT': (str, int),
    'BINARY_OP_SUBSCR_DICT': (dict, None),
}

_COMPARE: ta.Mapping[str, type] = {
    'COMPARE_OP_INT': int,
    'COMPARE_OP_FLOAT': float,
    'COMPARE_OP_STR': str,
}

_TO_BOOL: ta.Mapping[str, type] = {
    'TO_BOOL_BOOL': bool,
    'TO_BOOL_INT': int,
    'TO_BOOL_LIST': list,
    'TO_BOOL_NONE': type(None),
    'TO_BOOL_STR': str,
}


##


class Compiled(ta.NamedTuple):
    code: types.CodeType
    seconds: float
    failure: str | None
    entries: int  # functions given the entry


def compile_function(
        code: types.CodeType,
        tables: Tables,
        opto: OptoCompiler | None = None,
        *,
        recorded: ta.Callable[[types.CodeType], ta.Any] | None = None,
        resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
        despecialize: frozenset[int] | None = None,
        caches: ta.Mapping[types.CodeType, CacheFeedback] | None = None,
) -> Compiled:
    """
    The optimizing compile of `code` from the caches of its bytecode - and, for what it inlines, of its callees' -
    attached, and every function over it that `tables` knows entered through its vectorcall slot from now.
    `recorded`: a code object's recording, if it has been through a recording stage (MergedFeedback); `resolve_code`:
    an address a recording holds -> the code object there, for the ones the caller can vouch for. `despecialize`:
    the offsets to plan nothing at (`withdraw_stormed`). `caches`: readings of the caches taken earlier (`snapshot`),
    used in place of the bytecode as it now stands - which, once a function has been given an entry, no longer names
    it at the sites that call it: a function with a vectorcall of its own has no version for a CALL to cache.
    """

    def feedback_for(c: types.CodeType) -> ta.Any:
        cache = (caches.get(c) if caches is not None else None) or CacheFeedback(c, tables)
        rec = recorded(c) if recorded is not None and (c is code or MERGE_CALLEES) else None
        if rec is None:
            return cache
        return MergedFeedback(cache, rec, resolve_code or (lambda addr: None))

    fns = tables.by_code.get(code, [])
    if code.co_flags & _GENERATOR_FLAGS or not fns:
        return Compiled(code, 0.0, 'a generator, or no function known', 0)
    for callee, callee_fns in tables.by_code.items():
        f = callee_fns[0]
        if type(f.__globals__) is dict and type(f.__builtins__) is dict:
            inline.note_function_dicts(callee, f.__globals__, f.__builtins__, weakref.ref(f))
    f0 = fns[0]
    forms, dicts = _globals_of(code, (f0.__globals__, f0.__builtins__))
    started = time.monotonic()
    res = (opto or OptoCompiler()).compile(
        code,
        feedback=feedback_for(code),
        callee_feedback=feedback_for,
        resolve_code=resolve_code or (lambda addr: None),
        despecialize=despecialize or None,
        global_forms=forms,
        global_dicts=dicts,
    )
    seconds = time.monotonic() - started
    if isinstance(res, CompileFailure):
        return Compiled(code, seconds, f'{res.reason}: {res.detail}'[:200], 0)
    with _RUNTIME._lock:  # noqa: SLF001
        _RUNTIME._compiled_metadata[code] = res.metadata  # noqa: SLF001
    _rt.attach_code(code, res.mem, 0, res.metadata, 0, False)
    n = 0
    for f in fns:
        _rt.set_function_entry(f, True)
        n += 1
    return Compiled(code, seconds, None, n)


def withdraw_stormed(
        codes: ta.Iterable[types.CodeType],
        tables: Tables,
        given_up: dict[types.CodeType, frozenset[int]],
        seen: dict[types.CodeType, dict[int, int]],
        *,
        storm: int = 16,
        **kwargs: ta.Any,
) -> int:
    """
    What the runtime's deopt-storm recompile does (docs/53, 62), by hand: each of `codes` whose code has deopted
    `storm` times or more at some instruction since `seen` was last filled in is compiled again with nothing planned
    at those instructions (`given_up`, which accumulates). Returns how many were.
    """

    n = 0
    for code in codes:
        sites = _rt.get_code_state(code)['deopt_sites']
        before = seen.get(code, {})
        stormed = frozenset(off for off, count in sites.items() if count - before.get(off, 0) >= storm)
        seen[code] = dict(sites)
        if stormed - given_up.get(code, frozenset()):
            given_up[code] = given_up.get(code, frozenset()) | stormed
            if compile_function(code, tables, despecialize=given_up[code], **kwargs).failure is None:
                n += 1
                seen[code] = dict(_rt.get_code_state(code)['deopt_sites'])
    return n


def snapshot(codes: ta.Iterable[types.CodeType], tables: Tables) -> dict[types.CodeType, CacheFeedback]:
    """The caches of `codes` read now, for compiles made later (compile_function's `caches`)."""

    out = {}
    for code in codes:
        fb = out[code] = CacheFeedback(code, tables)
        fb.readout()
    return out
