"""
Lexical owned-`PyObj` reference tracker and deterministic exception-unwinding code generator for `x.llpy2.cpy.middle`.

Invariant:
Every owned `PyObj` local and temporary in a lowered `@middle` function is pre-declared at function entry as
`name: PyObj = cast(PyObj, 0)` and zeroed immediately upon `Py_DecRef` or ownership transfer (`return`). Consequently,
any error return, `raise`, reassignment, loop iteration, or early `return` can cleanly decref all live owned slots with
zero refcount leaks and zero double-decrefs.
"""
import ast

from .types import MT_VOID
from .types import MiddleType
from .types import NativeScalarMT


##
# Small AST helper constructors (keep generated `llpy2` ASTs crisp & readable).


def ast_name(ident: str, *, store: bool = False) -> ast.Name:
    return ast.Name(id=ident, ctx=ast.Store() if store else ast.Load())


def ast_call(fn_name: str, *args: ast.expr) -> ast.Call:
    return ast.Call(func=ast_name(fn_name), args=list(args), keywords=[])


def ast_null_pyobj() -> ast.Call:
    return ast_call('cast', ast_name('PyObj'), ast.Constant(0))


def ast_as_u64(expr: ast.expr) -> ast.Call:
    return ast_call('cast', ast_name('u64'), expr)


def ast_is_null(expr: ast.expr) -> ast.Compare:
    return ast.Compare(
        left=ast_as_u64(expr),
        ops=[ast.Eq()],
        comparators=[ast.Constant(0)],
    )


def ast_is_nonnull(expr: ast.expr) -> ast.Compare:
    return ast.Compare(
        left=ast_as_u64(expr),
        ops=[ast.NotEq()],
        comparators=[ast.Constant(0)],
    )


def ast_cstr(text: str) -> ast.Call:
    return ast_call('cstr', ast.Constant(text))


##
# Per-function owned-reference scope & unwind tracker.


class OwnedRefScopeTracker:
    """
    Tracks all owned `PyObj` locals and temporaries for a single `@middle` function being lowered, and emits
    deterministic cleanup, safe-swap reassignment, and error-propagation AST sequences.
    """

    def __init__(
            self,
            *,
            ret_mt: MiddleType,
            used_capi_fns: set[str],
    ) -> None:
        super().__init__()

        self._ret_mt = ret_mt
        self._used_fns = used_capi_fns
        self._owned_slots: list[str] = []
        self._owned_set: set[str] = set()
        self._temp_counter: int = 0

    @property
    def ret_mt(self) -> MiddleType:
        return self._ret_mt

    @property
    def owned_slots(self) -> tuple[str, ...]:
        return tuple(self._owned_slots)

    def register_owned(self, name: str) -> None:
        if name not in self._owned_set:
            self._owned_set.add(name)
            self._owned_slots.append(name)

    def is_owned(self, name: str) -> bool:
        return name in self._owned_set

    def alloc_temp(self, prefix: str = '_mtmp') -> str:
        name = f'{prefix}_{self._temp_counter}'
        self._temp_counter += 1
        self.register_owned(name)
        return name

    def alloc_scalar_temp(self, prefix: str = '_msc') -> str:
        name = f'{prefix}_{self._temp_counter}'
        self._temp_counter += 1
        return name

    def emit_entry_decls(self) -> list[ast.stmt]:
        """Emit `slot: PyObj = cast(PyObj, 0)` at function entry for every owned local and temp."""

        return [
            ast.AnnAssign(
                target=ast_name(slot, store=True),
                annotation=ast_name('PyObj'),
                value=ast_null_pyobj(),
                simple=1,
            )
            for slot in self._owned_slots
        ]

    def emit_clear_slot(self, name: str) -> ast.stmt:
        """Emit `if cast(u64, name) != 0: Py_DecRef(name); name = cast(PyObj, 0)`."""

        self._used_fns.add('Py_DecRef')
        return ast.If(
            test=ast_is_nonnull(ast_name(name)),
            body=[
                ast.Expr(value=ast_call('Py_DecRef', ast_name(name))),
                ast.Assign(targets=[ast_name(name, store=True)], value=ast_null_pyobj()),
            ],
            orelse=[],
        )

    def emit_cleanup_marker(self, *, keep: str | None = None) -> ast.stmt:
        """Emit a deferred cleanup marker expanded once ALL owned slots in the function are known."""

        marker = f'__MIDDLE_CLEANUP__:{keep or ""}'
        return ast.Expr(value=ast.Constant(marker))

    def emit_cleanup_all(self, *, keep: str | None = None) -> list[ast.stmt]:
        """Decref every live owned slot in LIFO order except `keep`."""

        stmts: list[ast.stmt] = []
        for slot in reversed(self._owned_slots):
            if slot == keep:
                continue
            stmts.append(self.emit_clear_slot(slot))

        return stmts

    def expand_cleanups(self, stmts: list[ast.stmt]) -> list[ast.stmt]:
        """Recursively replace all deferred cleanup markers using the final complete `owned_slots` list."""

        out: list[ast.stmt] = []
        for st in stmts:
            if (
                isinstance(st, ast.Expr) and
                isinstance(st.value, ast.Constant) and
                isinstance(st.value.value, str) and
                st.value.value.startswith('__MIDDLE_CLEANUP__:')
            ):
                keep_name = st.value.value.split(':', 1)[1] or None
                out.extend(self.emit_cleanup_all(keep=keep_name))
                continue

            if isinstance(st, ast.If):
                st.body = self.expand_cleanups(st.body)
                st.orelse = self.expand_cleanups(st.orelse)

            elif isinstance(st, ast.While):
                st.body = self.expand_cleanups(st.body)
                st.orelse = self.expand_cleanups(st.orelse)

            elif isinstance(st, ast.For):
                st.body = self.expand_cleanups(st.body)
                st.orelse = self.expand_cleanups(st.orelse)

            elif isinstance(st, ast.With):
                st.body = self.expand_cleanups(st.body)

            out.append(st)

        return out

    def emit_error_return_stmts(self) -> list[ast.stmt]:
        """Emit full cleanup of all live owned slots followed by an error sentinel return."""

        return [
            self.emit_cleanup_marker(),
            ast.Return(value=self._error_return_value()),
        ]

    def emit_null_check(self, var_name: str) -> ast.stmt:
        """Emit `if cast(u64, var_name) == 0: <cleanup_all>; return <err>`."""

        return ast.If(
            test=ast_is_null(ast_name(var_name)),
            body=self.emit_error_return_stmts(),
            orelse=[],
        )

    def emit_negative_check(self, rc_var: str) -> ast.stmt:
        """Emit `if rc_var < 0: <cleanup_all>; return <err>` for C-API calls returning `-1` on error."""

        return ast.If(
            test=ast.Compare(left=ast_name(rc_var), ops=[ast.Lt()], comparators=[ast.Constant(0)]),
            body=self.emit_error_return_stmts(),
            orelse=[],
        )

    def emit_err_occurred_check(self) -> ast.stmt:
        """Emit `if cast(u64, PyErr_Occurred()) != 0: <cleanup_all>; return <err>`."""

        self._used_fns.add('PyErr_Occurred')
        return ast.If(
            test=ast_is_nonnull(ast_call('PyErr_Occurred')),
            body=self.emit_error_return_stmts(),
            orelse=[],
        )

    def emit_swap_owned(self, target_name: str, new_val: ast.expr, *, new_is_owned: bool) -> list[ast.stmt]:
        """
        Safely replace an owned `PyObj` slot without leaking or double-decrefing even when `target_name`
        participated in computing `new_val` (e.g. `acc = acc + prod`) or equals `new_val`!
        """

        self.register_owned(target_name)
        stmts: list[ast.stmt] = []

        if not new_is_owned:
            self._used_fns.add('Py_IncRef')
            stmts.append(ast.If(
                test=ast_is_nonnull(new_val),
                body=[ast.Expr(value=ast_call('Py_IncRef', new_val))],
                orelse=[],
            ))

        old_tmp = self.alloc_scalar_temp('_mold')
        stmts.append(ast.AnnAssign(
            target=ast_name(old_tmp, store=True),
            annotation=ast_name('PyObj'),
            value=ast_name(target_name),
            simple=1,
        ))
        stmts.append(ast.Assign(
            targets=[ast_name(target_name, store=True)],
            value=new_val,
        ))

        self._used_fns.add('Py_DecRef')
        stmts.append(ast.If(
            test=ast_is_nonnull(ast_name(old_tmp)),
            body=[ast.Expr(value=ast_call('Py_DecRef', ast_name(old_tmp)))],
            orelse=[],
        ))
        return stmts

    def _error_return_value(self) -> ast.expr | None:
        if self._ret_mt == MT_VOID:
            return None

        if isinstance(self._ret_mt, NativeScalarMT):
            if self._ret_mt.kind == 'float':
                return ast.Constant(-1.0)

            if self._ret_mt.kind == 'bool':
                return ast.Constant(False)

            return ast.Constant(-1)

        return ast_null_pyobj()
