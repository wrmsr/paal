"""
What the hir engine's graph has for each bytecode instruction a request of a real-program workload executes: the
instructions of the graph the lifter made while lifting it, by name - weighed by how often the request runs it.

    ./python x/hirforms.py sql_render                # every opcode, by what was made of it
    ./python x/hirforms.py sql_render CALL           # one opcode's sites: where, how often, what form, what profile
    ./python x/hirforms.py sql_render CALL Call      # ... only the sites whose form has an instruction of this name
    ./python x/hirforms.py sql_render --top 60 BINARY_OP
    ./python x/hirforms.py sql_render --unspliced    # the bodies tried and not spliced: why, and whose

x/hirweights.py says what was left as it is (`Generic`); this says what the rest became. An instruction can be
"typed" and still be the slow form of itself - a call through the general call (`Call`), a truth test that asks the
object (`IsTrue` of a reference), a subscript left to the interpreter's (`Leaf`) - and x/hirdiff.py shows those only
as C functions the built-in tier does not call. This is the list of sites to hold beside it.

The engine compiles what it compiles; each compiled function's graph is then built again with the lifter watched
(what it emits while it lifts each instruction of the function itself; a body spliced in at a call is the call's
`spliced: <callee>`, and its instructions are counted where the interpreter runs them, in the callee, by the callee's
own compile). The bookkeeping every instruction has - constants, references let go of, guards - is left out of a
form's name unless that is all there is.

A site's line also says, where a body was tried and not spliced, what stopped it (`not spliced: <callee>: <why>`),
and for a call what the profile saw called (`called: <kind>`). `--unspliced` adds those up over every site, by
executions a request: by the kind of reason (of "no way through it returns", the first instruction of the body
that had no form there), then by callee. A site is only in it where the graph knew the callee - so typing a way
to know one (docs/87: an instance called, what `super()` found) makes the tally grow, by bodies now tried.
"""
import collections
import gc
import linecache
import sys
import types

import paal
from paal import _rt
from paal.bytecode.decoding import decode
from paal.hir.lifting import errors as errors_module
from paal.hir.lifting import inlining as inlining_module
from paal.hir.lifting import lifter as lifter_module
from paal.hir.lifting import tracking as tracking_module
from paal.hir.lifting.capabilities import graphemit as graphemit_module
from paal.hir.profiling.kinds.callees import Callees
from paal.hir.runtime.compiling import build_graph
from paal.hir.runtime.compiling import made_from
from paal.testing import wait_jit_idle
from paal.tools.bench import bench


# what any instruction may have beside what it is
BOOKKEEPING = frozenset({
    'Const', 'Null', 'Release', 'Dup', 'LoadLocal', 'StoreLocal', 'LoadStack', 'Phi', 'GuardType', 'GuardGlobal',
    'CheckBreaker', 'Record', 'Box', 'Unbox', 'Own', 'Borrow', 'GuardNotNull', 'GuardBound',
})


class Watch:
    """The lifter, watched: what it emits while it lifts each instruction of the function it was asked for."""

    def __init__(self) -> None:
        self.forms: dict[tuple[types.CodeType, int], list[str]] = {}
        # why a body tried at the site was not spliced
        self.notes: dict[tuple[types.CodeType, int], str] = {}
        self._stack: list[tuple[types.CodeType, int]] = []
        self._said: list[str] = []
        self._instr = lifter_module.Lifter.lift_instr
        self._emit = graphemit_module.StandardGraphEmitter.emit_at
        self._splice = inlining_module.Splicer.splice_function
        self._not_inlined = tracking_module.NotInlinedError.__init__
        self._unsupported = errors_module.HirUnsupportedError.__init__

    def __enter__(self) -> 'Watch':
        watch = self

        def instr(self, instr) -> None:  # noqa: ANN001
            code = self.scopes.code
            key = (code, instr.offset)
            if watch._stack and watch._stack[0][0] is not code and len(watch._stack) == 1:
                # (a body spliced in: said of the call, once)
                names = watch.forms.setdefault(watch._stack[0], [])
                said = f'spliced: {code.co_qualname}'
                if said not in names:
                    names.append(said)
            watch._stack.append(key)
            try:
                watch._instr(self, instr)
            finally:
                watch._stack.pop()

        def emit(self, op, *, block=None):  # noqa: ANN001, ANN202
            if watch._stack and watch._stack[-1][0] is watch._stack[0][0]:
                name = type(op).__name__
                if name in ('Generic', 'Leaf'):
                    name = f'{name} {op.instr.opinfo.name}'
                watch.forms.setdefault(watch._stack[0], []).append(name)
            return watch._emit(self, op, block=block)

        def splice(self, instr, func, nparams, window, **kwargs):  # noqa: ANN001, ANN003, ANN202
            top = len(watch._stack) == 1 and self._scopes.inline is None
            if top:
                del watch._said[:]
            done = watch._splice(self, instr, func, nparams, window, **kwargs)
            if top and not done:
                code = func.__code__
                why = ' <- '.join(reversed(watch._said)) if watch._said else (
                    'makes cells' if code.co_cellvars else
                    'not plain (*args, **kwargs, a generator, keyword-only)' if not inlining_module.is_plain_code(code) else
                    'too long, a loop, or a handler')
                watch.notes[watch._stack[0]] = f'not spliced: {code.co_qualname}: {why}'
            return done

        def not_inlined(self, *args) -> None:  # noqa: ANN001, ANN002
            watch._said.append(' '.join(str(a) for a in args))
            watch._not_inlined(self, *args)

        def unsupported(self, *args, **kwargs) -> None:  # noqa: ANN001, ANN002, ANN003
            watch._said.append('unsupported: ' + ' '.join(str(a) for a in args[:2]))
            watch._unsupported(self, *args, **kwargs)

        lifter_module.Lifter.lift_instr = instr  # type: ignore[method-assign]
        graphemit_module.StandardGraphEmitter.emit_at = emit  # type: ignore[method-assign]
        inlining_module.Splicer.splice_function = splice  # type: ignore[method-assign]
        tracking_module.NotInlinedError.__init__ = not_inlined  # type: ignore[method-assign]
        errors_module.HirUnsupportedError.__init__ = unsupported  # type: ignore[method-assign]
        return self

    def __exit__(self, *exc: object) -> None:
        lifter_module.Lifter.lift_instr = self._instr  # type: ignore[method-assign]
        graphemit_module.StandardGraphEmitter.emit_at = self._emit  # type: ignore[method-assign]
        inlining_module.Splicer.splice_function = self._splice  # type: ignore[method-assign]
        tracking_module.NotInlinedError.__init__ = self._not_inlined  # type: ignore[method-assign]
        errors_module.HirUnsupportedError.__init__ = self._unsupported  # type: ignore[method-assign]


def form_of(names: list[str] | None) -> str:
    if not names:
        return '-'
    said: list[str] = []
    for name in names:
        if name not in BOOKKEEPING and name not in said:
            said.append(name)
    if not said:
        for name in names:
            if name not in said:
                said.append(name)
        return '(' + ' '.join(said) + ')'
    return ' '.join(said)


_NO_WAY = 'no way through it returns'
_NO_WAY_AT = {
    'CALL': 'a call', 'CALL_KW': 'a call',
    'LOAD_ATTR': 'an attribute read',
    'COMPARE_OP': 'a compare, a containment test, a binary operation',
    'CONTAINS_OP': 'a compare, a containment test, a binary operation',
    'BINARY_OP': 'a compare, a containment test, a binary operation',
}


def _kind_of(why: str) -> str:
    # the kind of a reason a body was not spliced: of a chain of them, the first instruction that had no form
    if not why.startswith(_NO_WAY):
        return why
    chain = why.split(' <- ')
    at = chain[1].split()[0] if len(chain) > 1 else 'something'
    return f'{_NO_WAY}: {_NO_WAY_AT.get(at, at)}'


def main() -> None:
    args = sys.argv[1:]
    top = 40
    unspliced = '--unspliced' in args
    if unspliced:
        args.remove('--unspliced')
    if '--top' in args:
        i = args.index('--top')
        top = int(args[i + 1])
        del args[i:i + 2]
    name = args[0]
    only = args[1] if len(args) > 1 else None
    having = args[2] if len(args) > 2 else None
    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)  # noqa: SLF001
    paal.install(threshold=20, engine='hir')
    for _ in range(30):
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)
    paal.shutdown()

    compiled: dict[types.CodeType, object] = {}
    with Watch() as watch:
        for code in [o for o in gc.get_objects() if isinstance(o, types.CodeType)]:
            md = paal.get_compiled_metadata(code)
            if not md or md.get('kind') != 'hir':
                continue
            _rt.set_thread_disabled(True)
            try:
                made = made_from(md)
                build_graph(code, made)
            except Exception:  # noqa: BLE001, S112
                continue
            finally:
                _rt.set_thread_disabled(False)
            compiled[code] = made.profile

    counts: collections.Counter[tuple[types.CodeType, int]] = collections.Counter()
    mon = sys.monitoring
    tool = 3
    mon.use_tool_id(tool, 'hirforms')

    def on_instruction(code: types.CodeType, offset: int) -> None:
        counts[(code, offset)] += 1

    mon.register_callback(tool, mon.events.INSTRUCTION, on_instruction)
    for _ in range(3):
        fn(1)
    mon.set_events(tool, mon.events.INSTRUCTION)
    try:
        fn(1)
    finally:
        mon.set_events(tool, 0)
        mon.free_tool_id(tool)

    instrs: dict[types.CodeType, dict] = {}
    for code, _ in counts:
        if code not in instrs:
            try:
                instrs[code] = {i.offset: i for i in decode(code, refuse_instrumented=False).instrs}
            except Exception:  # noqa: BLE001
                instrs[code] = {}

    total = sum(counts.values())
    if unspliced:
        by_kind: collections.Counter[str] = collections.Counter()
        by_callee: collections.Counter[tuple[str, str]] = collections.Counter()
        for site, note in watch.notes.items():
            n = counts.get(site, 0)
            if n and note.startswith('not spliced: '):
                callee, _, why = note[len('not spliced: '):].partition(': ')
                by_kind[_kind_of(why)] += n
                by_callee[(callee, why)] += n
        print(f'{name}: one request; bodies tried and not spliced, by executions of the site')
        for kind, n in by_kind.most_common():
            print(f'  {n:7d}  {kind}')
        print(f'  by callee (top {top}):')
        for (callee, why), n in by_callee.most_common(top):
            print(f'  {n:7d}  {callee}: {why}')
        return
    by_form: collections.Counter[tuple[str, str]] = collections.Counter()
    sites: list[tuple[int, str, str, str, str]] = []
    for (code, off), n in counts.items():
        instr = instrs[code].get(off)
        if instr is None:
            continue
        opname = instr.opinfo.name
        if code not in compiled:
            form = 'not compiled by hir'
        else:
            form = form_of(watch.forms.get((code, off)))
        by_form[(opname, form)] += n
        if only == opname and (having is None or having in form.split() or having in form):
            profile = compiled.get(code)
            said = profile.operand_types(off) if profile is not None else None  # type: ignore[attr-defined]
            kinds = (
                '(' + ', '.join(getattr(t, '__name__', '?') if t is not None else 'several' for t in said) + ')'
                if said is not None else '')
            line = next((ln for start, end, ln in code.co_lines() if start <= off < end and ln is not None), 0)
            where = f'{code.co_qualname}:{off} oparg {instr.oparg}'
            text = linecache.getline(code.co_filename, line).strip() if line else ''
            more = [watch.notes[(code, off)]] if (code, off) in watch.notes else []
            if profile is not None and opname in ('CALL', 'CALL_KW'):
                called = profile.read(Callees, off)  # type: ignore[attr-defined]
                if called is not None:
                    what = called.code.co_qualname if called.code is not None else getattr(called.cls, '__name__', '')
                    more.append(f'called: {called.kind} {what}'.rstrip())
            sites.append((n, form, where, kinds, '\n'.join([f'{line}: {text[:150]}', *more])))

    if only is None:
        print(f'{name}: one request, {total} bytecode instructions executed; what the graph has for them (top {top})')
        for (opname, form), n in by_form.most_common(top):
            print(f'  {n:7d} {100 * n / total:5.1f}%  {opname:28} {form}')
        return
    print(f'{name}: {only}, by what the graph has for it')
    for (opname, form), n in by_form.most_common():
        if opname == only:
            print(f'  {n:7d} {100 * n / total:5.1f}%  {form}')
    print(f'  the sites{" with " + having if having else ""} (top {top}):')
    for n, form, where, kinds, text in sorted(sites, reverse=True)[:top]:
        print(f'  {n:7d}  {form:44.44}  {where}  {kinds}')
        for part in text.split('\n'):
            print(f'           {part.strip()[:220]}')


if __name__ == '__main__':
    main()
