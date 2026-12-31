"""
Targeted Python AST transformations designed to probe JIT compiler weaknesses.

Each transformation parses a generated/corpus Python module, applies a focused semantic or stress transformation to
non-harness functions (or adds targeted state perturbation hooks) targeting:
  - Type speculation & polymorphic value transitions (int/float/bool/subclass/bigint cliffs)
  - Narrow `big_ints` contagion & `IntMask` boundaries (`<< 30` & compact masks)
  - Parallel tuple-unpack loop rotations (`BUILD_TUPLE` + `UNPACK_SEQUENCE` + `STORE_FAST_STORE_FAST`)
  - Inline-cache & PIC receiver thrashing (mono -> bi -> poly -> megamorphic classes, slots, managed dicts, properties)
  - Callee PIC thrashing (functions, bound methods, closures, callable instances, `ClassMethodDescriptorType`)
  - Guard invalidation (watched globals churn, descriptor overrides, `fn.__code__` swaps)
  - Closure cells (`nonlocal` mutation, sibling closures, cell deletion/rebind)
  - Frame introspection & `observed` mode transitions (`sys._getframe`, `f_locals`, traceback frames)
  - Rare runtime triggers (periodic GC + weakref/finalizers, `sys.monitoring` pulses, exception landings, PEA splits)

All transformations preserve guaranteed termination, syntactic validity, and deterministic execution so differential
comparison against untainted `ceval` remains exact.
"""
import ast
import random
import typing as ta


##


_PROTECTED_FUNC_NAMES: frozenset[str] = frozenset({
    'run_typical',
    'run_adversarial',
    'mutate_state',
    'refcount_probe',
})

AST_TRANSFORM_NAMES: tuple[str, ...] = (
    'type_spec_polymorph',
    'big_int_mask_cliff',
    'loop_tuple_unpack_rotate',
    'pic_receiver_thrash',
    'pic_callee_thrash',
    'global_guard_churn',
    'descriptor_override_trap',
    'code_swap_trap',
    'closure_cell_mutation',
    'frame_introspection_probe',
    'traceback_deopt_probe',
    'rare_gc_weakref_trigger',
    'rare_monitoring_pulse',
    'exception_landing_stress',
    'pea_escape_split',
    'spliced_cold_resumed_range_trap',
    'cross_field_alias_loop',
    'side_arm_class_clobber',
    'three_path_guard_stitch',
    'nested_tuple_walrus_drop',
    'protocol_temp_lifetime_trap',
    'virtual_func_builtins_swap_trap',
    'compensated_float_sum_genexpr_trap',
    'getattr3_lazy_dict_and_super_trap',
    'dense_dispatch_table_trap',
    'post_leaf_frame_and_del_trap',
    'portable_immortal_const_vault_trap',
    'c11_watch_htab_reclaim_storm',
    'wide_int_hoist_cse_and_mod_trap',
    'divmod_and_unicode_viter_trap',
    'object_lock_alias_and_vars_trap',
    'zip_genexpr_pure_splice_trap',
    'raw_intlist_zip_boxelision_trap',
)


def _target_functions(tree: ast.Module) -> list[ast.FunctionDef]:
    return [
        node for node in tree.body
        if (
            isinstance(node, ast.FunctionDef) and
            node.name not in _PROTECTED_FUNC_NAMES and
            not node.name.startswith('_at_') and
            len(node.body) >= 1 and
            not any(isinstance(sub, (ast.Yield, ast.YieldFrom, ast.Await)) for sub in ast.walk(node))
        )
    ]


def _parse_stmts(src: str) -> list[ast.stmt]:
    return ast.parse(src).body


def _first_param(fn: ast.FunctionDef) -> str | None:
    if fn.args.posonlyargs:
        return fn.args.posonlyargs[0].arg
    if fn.args.args:
        return fn.args.args[0].arg
    return None


def _ensure_import(tree: ast.Module, mod_name: str) -> None:
    for node in tree.body:
        if isinstance(node, ast.Import):
            if any(alias.name == mod_name and alias.asname is None for alias in node.names):
                return
    tree.body.insert(0, ast.Import(names=[ast.alias(name=mod_name, asname=None)]))


def _unique_tag(rng: random.Random) -> int:
    return rng.randrange(10000, 99999)


def _insert_after_docstring(body: list[ast.stmt], stmts: list[ast.stmt], *, at_end: bool = False) -> None:
    if not stmts:
        return
    if at_end:
        # Insert right before final return if one exists, else append.
        if body and isinstance(body[-1], ast.Return):
            body[-1:-1] = stmts
        else:
            body.extend(stmts)
        return
    pos = 0
    if (
        body and
        isinstance(body[0], ast.Expr) and
        isinstance(body[0].value, ast.Constant) and
        isinstance(body[0].value.value, str)
    ):
        pos = 1
    body[pos:pos] = stmts


##
# Individual targeted AST transformations


def _tx_type_spec_polymorph(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Inject a deterministic polymorphic value probe cycling int/float/bool/int-subclass/s60-bigint."""

    tag = _unique_tag(rng)
    p0 = _first_param(fn)
    seed_expr = f'(hash({p0}) if isinstance({p0}, (int, str, float, bool)) else 3)' if p0 else '3'
    helper_src = f"""
class _AtIntSub_{tag}(int):
    pass

_AT_POLY_CTR_{tag} = 0

def _at_poly_probe_{tag}(seed_v):
    global _AT_POLY_CTR_{tag}
    _AT_POLY_CTR_{tag} = (_AT_POLY_CTR_{tag} + 1) & 15
    k = (_AT_POLY_CTR_{tag} + (seed_v & 7)) % 5
    if k == 0:
        v = 7
    elif k == 1:
        v = 1.5
    elif k == 2:
        v = True
    elif k == 3:
        v = _AtIntSub_{tag}(11)
    else:
        v = (1 << 60) + 3
    return (v + 1) if not isinstance(v, float) else int(v * 2.0)
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_pv_{tag} = _at_poly_probe_{tag}({seed_expr})\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_big_int_mask_cliff(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Inject s59/s60 overflow shifts followed by `IntMask` (`& 0xffffffff`) contagion breaks."""

    tag = _unique_tag(rng)
    shift = rng.choice((29, 30, 31, 32))
    mask = rng.choice(('0xffffffff', '0x7fffffff', '0x1fffffffffffff'))
    p0 = _first_param(fn)
    base_expr = f'(int({p0}) & 0xFFFFFFFF) if isinstance({p0}, int) else 0x12345678' if p0 else '0x12345678'
    inject = _parse_stmts(f"""
_at_bi_{tag} = {base_expr}
_at_wide_{tag} = (_at_bi_{tag} << {shift}) | (_at_bi_{tag} >> 2)
_at_narrow_{tag} = (_at_wide_{tag} & {mask}) ^ ((_at_bi_{tag} + 0x5A5A) & {mask})
_at_neg_narrow_{tag} = ((-_at_wide_{tag}) & {mask}) + (_at_narrow_{tag} & 255)
""")
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_loop_tuple_unpack_rotate(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Inject a bounded loop performing 4-tuple parallel state rotation (`STORE_FAST_STORE_FAST`)."""

    tag = _unique_tag(rng)
    iters = rng.randint(4, 9)
    p0 = _first_param(fn)
    init_expr = f'(int({p0}) & 0xFFFF) if isinstance({p0}, int) else 17' if p0 else '17'
    inject = _parse_stmts(f"""
_at_ra_{tag} = {init_expr}
_at_rb_{tag} = _at_ra_{tag} + 3
_at_rc_{tag} = _at_rb_{tag} ^ 0x55
_at_rd_{tag} = _at_rc_{tag} + 7
for _at_ri_{tag} in range({iters}):
    _at_rt_{tag} = ((_at_ra_{tag} << 30) | (_at_rb_{tag} & 0xFF)) & 0xFFFFFFFF
    _at_rd_{tag}, _at_rc_{tag}, _at_rb_{tag}, _at_ra_{tag} = (
        _at_rc_{tag},
        _at_rb_{tag},
        _at_ra_{tag},
        (_at_rt_{tag} + _at_rd_{tag} + _at_ri_{tag}) & 0xFFFFFFFF,
    )
""")
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_pic_receiver_thrash(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject a 5-shape receiver hierarchy (slots, managed dict, class default, property, __getattr__) to thrash PICs.
    """

    tag = _unique_tag(rng)
    helper_src = f"""
class _AtRSlot_{tag}:
    __slots__ = ('val',)
    def __init__(self, v):
        self.val = v
    def bump(self, d):
        return self.val + d

class _AtRDict_{tag}:
    def __init__(self, v):
        self.val = v
    def bump(self, d):
        return self.val + d * 2

class _AtRDef_{tag}:
    val = 19
    def bump(self, d):
        return self.val - d

class _AtRProp_{tag}:
    __slots__ = ('_v',)
    def __init__(self, v):
        self._v = v
    @property
    def val(self):
        return self._v + 1
    def bump(self, d):
        return self.val + d

class _AtRGetAttr_{tag}:
    def __getattr__(self, name):
        if name == 'val':
            return 23
        raise AttributeError(name)
    def bump(self, d):
        return self.val + d + 3

_AT_RECVS_{tag} = (
    _AtRSlot_{tag}(5),
    _AtRDict_{tag}(7),
    _AtRDef_{tag}(),
    _AtRProp_{tag}(11),
    _AtRGetAttr_{tag}(),
)
_AT_PIC_CTR_{tag} = 0

def _at_pic_step_{tag}(d):
    global _AT_PIC_CTR_{tag}
    _AT_PIC_CTR_{tag} = (_AT_PIC_CTR_{tag} + 1) % 32
    idx = 0 if _AT_PIC_CTR_{tag} < 8 else (_AT_PIC_CTR_{tag} % 5)
    r = _AT_RECVS_{tag}[idx]
    return r.val + r.bump(d)
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_picv_{tag} = _at_pic_step_{tag}(2)\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_pic_callee_thrash(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Thrash a single dynamic call site across plain fn, bound method, closure, __call__ object, and classmethod desc.
    """

    tag = _unique_tag(rng)
    helper_src = f"""
def _at_cfn_{tag}(x):
    return x + 1

class _AtCBox_{tag}:
    __slots__ = ('k',)
    def __init__(self, k):
        self.k = k
    def meth(self, x):
        return x + self.k
    def __call__(self, x):
        return x * 2 + self.k

def _at_mk_clos_{tag}(bias):
    def _inner(x):
        return x + bias
    return _inner

def _at_cmdesc_wrap_{tag}(x):
    b = bytes(((x & 0xFF), 1, 2, 3))
    return int.from_bytes(b, 'big') & 0xFFFF

_AT_CBOX_{tag} = _AtCBox_{tag}(5)
_AT_CALLEES_{tag} = (
    _at_cfn_{tag},
    _AT_CBOX_{tag}.meth,
    _at_mk_clos_{tag}(9),
    _AT_CBOX_{tag},
    _at_cmdesc_wrap_{tag},
)
_AT_CC_CTR_{tag} = 0

def _at_call_pic_{tag}(x):
    global _AT_CC_CTR_{tag}
    _AT_CC_CTR_{tag} = (_AT_CC_CTR_{tag} + 1) % 32
    f = _AT_CALLEES_{tag}[0 if _AT_CC_CTR_{tag} < 6 else (_AT_CC_CTR_{tag} % 5)]
    return f(x)
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_cpv_{tag} = _at_call_pic_{tag}(4)\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_global_guard_churn(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Read a watched module global in a hot function and periodically rebind/delete/restore it."""

    tag = _unique_tag(rng)
    helper_src = f"""
_AT_WGLOB_{tag} = 101
_AT_WGLOB_CTR_{tag} = 0

def _at_wglob_touch_{tag}():
    global _AT_WGLOB_{tag}, _AT_WGLOB_CTR_{tag}
    _AT_WGLOB_CTR_{tag} += 1
    c = _AT_WGLOB_CTR_{tag}
    if c == 12:
        _AT_WGLOB_{tag} = 202
    elif c == 16:
        del globals()['_AT_WGLOB_{tag}']
        try:
            _ = _AT_WGLOB_{tag}
        except NameError:
            _AT_WGLOB_{tag} = 303
    return _AT_WGLOB_{tag}
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_wg_{tag} = _at_wglob_touch_{tag}() + _AT_WGLOB_{tag}\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_descriptor_override_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Swap a data descriptor onto a watched class after warmup to test type-watcher & LoadField invalidation."""

    tag = _unique_tag(rng)
    helper_src = f"""
class _AtDesc_{tag}:
    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        return obj.__dict__.get('x', 0) + 100
    def __set__(self, obj, val):
        obj.__dict__['x'] = val + 1

class _AtDHost_{tag}:
    def __init__(self, x):
        self.x = x

_AT_DINST_{tag} = _AtDHost_{tag}(7)
_AT_DCTR_{tag} = 0

def _at_desc_read_{tag}(o):
    return o.x

def _at_desc_step_{tag}():
    global _AT_DCTR_{tag}
    _AT_DCTR_{tag} += 1
    if _AT_DCTR_{tag} == 14:
        _AtDHost_{tag}.x = _AtDesc_{tag}()
    elif _AT_DCTR_{tag} == 20 and isinstance(_AtDHost_{tag}.__dict__.get('x'), _AtDesc_{tag}):
        delattr(_AtDHost_{tag}, 'x')
        _AT_DINST_{tag}.x = 9
    return _at_desc_read_{tag}(_AT_DINST_{tag})
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_dv_{tag} = _at_desc_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_code_swap_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Swap `helper.__code__` after warmup to exercise `GuardFunction` code-identity checks."""

    tag = _unique_tag(rng)
    helper_src = f"""
def _at_sw_a_{tag}(x):
    return x + 1

def _at_sw_b_{tag}(x):
    return x * 3 + 2

_AT_SW_ORIG_{tag} = _at_sw_a_{tag}.__code__
_AT_SW_ALT_{tag} = _at_sw_b_{tag}.__code__
_AT_SW_CTR_{tag} = 0

def _at_sw_step_{tag}(x):
    global _AT_SW_CTR_{tag}
    _AT_SW_CTR_{tag} += 1
    if _AT_SW_CTR_{tag} == 13:
        _at_sw_a_{tag}.__code__ = _AT_SW_ALT_{tag}
    elif _AT_SW_CTR_{tag} == 19:
        _at_sw_a_{tag}.__code__ = _AT_SW_ORIG_{tag}
    return _at_sw_a_{tag}(x)
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_swv_{tag} = _at_sw_step_{tag}(3)\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_closure_cell_mutation(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Exercise mutable closure cells (`nonlocal`, sibling closures, cell delete/rebind) inside a target."""

    tag = _unique_tag(rng)
    p0 = _first_param(fn)
    seed_expr = f'(int({p0}) & 31) if isinstance({p0}, int) else 5' if p0 else '5'
    inject = _parse_stmts(f"""
_at_cell_{tag} = {seed_expr}
def _at_bump_{tag}(delta):
    nonlocal _at_cell_{tag}
    _at_cell_{tag} = _at_cell_{tag} + delta
    return _at_cell_{tag}
def _at_read_{tag}(flag):
    nonlocal _at_cell_{tag}
    if flag:
        old = _at_cell_{tag}
        del _at_cell_{tag}
        try:
            _ = _at_cell_{tag}
        except (NameError, UnboundLocalError):
            _at_cell_{tag} = old + 2
    return _at_cell_{tag}
_at_cv_{tag} = _at_bump_{tag}(3) + _at_read_{tag}((_at_cell_{tag} & 3) == 0)
""")
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_frame_introspection_probe(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Conditionally inspect `sys._getframe(0).f_locals` on a cold step to force `observed=True` transitions."""

    _ensure_import(tree, 'sys')
    tag = _unique_tag(rng)
    helper_src = f'_AT_FRM_CTR_{tag} = 0\n'
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f"""
global _AT_FRM_CTR_{tag}
_AT_FRM_CTR_{tag} += 1
_at_floc_{tag} = _AT_FRM_CTR_{tag} * 3 + 1
if (_AT_FRM_CTR_{tag} & 7) == 7:
    _at_fr_{tag} = sys._getframe(0)
    _at_floc_{tag} = _at_fr_{tag}.f_locals.get('_at_floc_{tag}', 0) + len(locals())
    del _at_fr_{tag}
""")
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_traceback_deopt_probe(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Raise & catch through a 2-level helper chain and inspect `__traceback__.tb_frame.f_locals`."""

    tag = _unique_tag(rng)
    helper_src = f"""
_AT_TB_CTR_{tag} = 0

def _at_tb_leaf_{tag}(v, do_raise):
    local_num = v * 2 + 5
    if do_raise:
        raise ValueError(local_num)
    return local_num

def _at_tb_mid_{tag}(v, do_raise):
    mid_num = v + 11
    try:
        return _at_tb_leaf_{tag}(mid_num, do_raise)
    except ValueError as e:
        tb = e.__traceback__
        seen = 0
        while tb is not None:
            seen += len(tb.tb_frame.f_locals)
            tb = tb.tb_next
        return seen + mid_num
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f"""
global _AT_TB_CTR_{tag}
_AT_TB_CTR_{tag} += 1
_at_tbv_{tag} = _at_tb_mid_{tag}(_AT_TB_CTR_{tag} & 15, (_AT_TB_CTR_{tag} % 9) == 8)
""")
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_rare_gc_weakref_trigger(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """On rare steps, create a tiny weakref-callback cycle and trigger `gc.collect(0)`."""

    _ensure_import(tree, 'gc')
    _ensure_import(tree, 'weakref')
    tag = _unique_tag(rng)
    helper_src = f"""
class _AtGcNode_{tag}:
    __slots__ = ('ref', '__weakref__')
    def __init__(self):
        self.ref = None

_AT_GC_CTR_{tag} = 0
_AT_GC_DEAD_{tag} = 0

def _at_gc_cb_{tag}(_wr):
    global _AT_GC_DEAD_{tag}
    _AT_GC_DEAD_{tag} += 1

def _at_gc_pulse_{tag}():
    global _AT_GC_CTR_{tag}
    _AT_GC_CTR_{tag} += 1
    if (_AT_GC_CTR_{tag} % 11) == 10:
        a = _AtGcNode_{tag}()
        b = _AtGcNode_{tag}()
        a.ref = b
        b.ref = a
        wr = weakref.ref(a, _at_gc_cb_{tag})
        del a, b
        gc.collect(0)
        return 1 if wr() is None else 0
    return 0
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_gcv_{tag} = _at_gc_pulse_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_rare_monitoring_pulse(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Pulse `sys.monitoring` tool 3 on a rare step (safely freed in `finally`) to trigger monitoring deopts."""

    _ensure_import(tree, 'sys')
    _ensure_import(tree, 'threading')
    tag = _unique_tag(rng)
    helper_src = f"""
_AT_MON_CTR_{tag} = 0
_AT_MON_LOCK_{tag} = threading.Lock()

def _at_mon_inner_{tag}(x):
    return x + 1

def _at_mon_pulse_{tag}(x):
    global _AT_MON_CTR_{tag}
    _AT_MON_CTR_{tag} += 1
    if (_AT_MON_CTR_{tag} % 13) == 12 and _AT_MON_LOCK_{tag}.acquire(blocking=False):
        mon = sys.monitoring
        tid = 3
        owned = False
        try:
            try:
                mon.use_tool_id(tid, 'paal-fuzz-ast-mon')
                owned = True
                mon.set_events(tid, mon.events.PY_START)
            except ValueError:
                pass
            return _at_mon_inner_{tag}(x)
        finally:
            if owned:
                try:
                    mon.set_events(tid, 0)
                    mon.free_tool_id(tid)
                except ValueError:
                    pass
            _AT_MON_LOCK_{tag}.release()
    return _at_mon_inner_{tag}(x)
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_mv_{tag} = _at_mon_pulse_{tag}(5)\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_exception_landing_stress(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Exercise both unseen-exception AttributeError/KeyError fast landings and real exception fallbacks."""

    tag = _unique_tag(rng)
    helper_src = f"""
class _AtLandObj_{tag}:
    def __init__(self, has_v):
        if has_v:
            self.cached = 42

_AT_LAND_CTR_{tag} = 0
_AT_LAND_DICT_{tag} = {{'k': 17}}

def _at_land_step_{tag}():
    global _AT_LAND_CTR_{tag}
    _AT_LAND_CTR_{tag} += 1
    has_v = (_AT_LAND_CTR_{tag} & 3) != 0
    o = _AtLandObj_{tag}(has_v)
    try:
        a = o.cached
    except AttributeError:
        a = 7
    key = 'k' if (_AT_LAND_CTR_{tag} & 3) != 1 else 'missing'
    try:
        b = _AT_LAND_DICT_{tag}[key]
    except KeyError:
        b = 9
    return a + b
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_lv_{tag} = _at_land_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_pea_escape_split(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Allocate virtual list/dict/tuple and conditionally escape one alias on a cold branch (PEA edge sinking)."""

    tag = _unique_tag(rng)
    helper_src = f"""
_AT_PEA_CTR_{tag} = 0
_AT_PEA_SINK_{tag} = None

def _at_pea_step_{tag}(n):
    global _AT_PEA_CTR_{tag}, _AT_PEA_SINK_{tag}
    _AT_PEA_CTR_{tag} += 1
    buf = [n, n + 1]
    d = {{'a': n, 'b': n + 2}}
    t = (n, buf[0] + d['b'])
    if (_AT_PEA_CTR_{tag} % 10) == 9:
        buf.append(t[1])
        d['c'] = len(buf)
        _AT_PEA_SINK_{tag} = (buf, d)
        res = buf[-1] + d['c']
        _AT_PEA_SINK_{tag} = None
        return res
    return t[0] + t[1] + d['a']
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_peav_{tag} = _at_pea_step_{tag}(4)\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_spliced_cold_resumed_range_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject a spliced callee whose out-of-range `-1` arm is pruned as a cold branch during warmup, then triggered via
    callee deopt (`Resumed`) into a caller `if fi != -1: xs[fi]` guard (probes `AnalyzeIntRanges` `Resumed` edges).
    """

    tag = _unique_tag(rng)
    helper_src = f"""
_AT_SR_CTR_{tag} = 0

def _at_sr_find_{tag}(xs, i):
    while i > 0:
        i -= 1
        if xs[i] != 0:
            return i
    return -1

def _at_sr_clamp_{tag}(n):
    if n > 0:
        return n - 1
    return -1

def _at_sr_probe_{tag}(xs, n):
    fi = _at_sr_find_{tag}(xs, len(xs))
    a = xs[fi] if fi != -1 else -99
    ci = _at_sr_clamp_{tag}(n)
    b = xs[ci] if ci != -1 and ci < len(xs) else -77
    return a + b

def _at_sr_drive_{tag}():
    global _AT_SR_CTR_{tag}
    _AT_SR_CTR_{tag} += 1
    hot = [3, 5, 7, 11]
    if _AT_SR_CTR_{tag} <= 24:
        acc = 0
        for _k in range(4):
            acc += _at_sr_probe_{tag}(hot, _k + 1)
        return acc
    res_empty = _at_sr_probe_{tag}([], 0)
    if res_empty != -176:
        raise RuntimeError(f'spliced_resumed_range_mismatch:{{res_empty}}')
    return res_empty
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_srv_{tag} = _at_sr_drive_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_cross_field_alias_loop(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject a 2-field slotted class loop copying `s.x = o.y` around a conditional update to `o.y`
    (stresses scalar-field unboxing reuse across distinct offsets, `HIR-B1` class).
    """

    tag = _unique_tag(rng)
    helper_src = f"""
class _AtAliasRec_{tag}:
    __slots__ = ('x', 'y')
    def __init__(self, x, y):
        self.x = x
        self.y = y

def _at_alias_loop_{tag}(s, o, n):
    acc = 0.0
    for i in range(n):
        acc += s.x + o.y
        if (i & 1) == 0:
            o.y = acc
        s.x = o.y
    return acc

def _at_alias_step_{tag}():
    s = _AtAliasRec_{tag}(1.0, 2.0)
    o = _AtAliasRec_{tag}(3.0, 4.0)
    return _at_alias_loop_{tag}(s, o, 10)
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_al_{tag} = _at_alias_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_side_arm_class_clobber(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject a pre-loop diamond whose non-dominating side arm mutates `o.__class__` after a dominating
    field load (stresses `entry_facts` dominator-chain clobber propagation, `HIR-B2` class).
    """

    tag = _unique_tag(rng)
    helper_src = f"""
_AT_SC_CTR_{tag} = 0

class _AtScBase_{tag}:
    def __init__(self, a):
        self.a = a

class _AtScSub_{tag}(_AtScBase_{tag}):
    @property
    def a(self):
        return self.__dict__.get('a', 0) * 10 + 3
    @a.setter
    def a(self, v):
        self.__dict__['a'] = v

def _at_sc_mut_{tag}(o, do_swap):
    if do_swap:
        o.__class__ = _AtScSub_{tag}

def _at_sc_loop_{tag}(o, mode):
    acc = o.a
    if mode != 0:
        _at_sc_mut_{tag}(o, mode == 2)
    for i in range(6):
        acc += o.a + i
    return acc

def _at_sc_step_{tag}():
    global _AT_SC_CTR_{tag}
    _AT_SC_CTR_{tag} += 1
    o = _AtScBase_{tag}(4)
    mode = (_AT_SC_CTR_{tag} & 1) if _AT_SC_CTR_{tag} <= 18 else 2
    return _at_sc_loop_{tag}(o, mode)
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_scv_{tag} = _at_sc_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_three_path_guard_stitch(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject a 3-path spliced `*args/**kw` wrapper that warms empty `kw` and an early-return mutator arm
    before stitching both paths together on later calls (stresses `GuardEmptyDict` invalidation, `HIR-B3`).
    """

    tag = _unique_tag(rng)
    helper_src = f"""
_AT_TP_CTR_{tag} = 0

def _at_tp_inner_{tag}(*args):
    return len(args) + 1

def _at_tp_outer_{tag}(mode, *args, **kw):
    r1 = _at_tp_inner_{tag}(*args, **kw)
    if mode >= 1:
        kw['k'] = mode
    if mode == 1:
        return (r1, -1)
    r2 = _at_tp_inner_{tag}(*args, **kw)
    return (r1, r2)

def _at_tp_step_{tag}():
    global _AT_TP_CTR_{tag}
    _AT_TP_CTR_{tag} += 1
    if _AT_TP_CTR_{tag} <= 20:
        return _at_tp_outer_{tag}(_AT_TP_CTR_{tag} & 1, 1, 2)
    try:
        _at_tp_outer_{tag}(2, 1, 2)
    except TypeError:
        return (3, -99)
    raise RuntimeError('three_path_guard_missed_typeerror')
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_tpv_{tag} = _at_tp_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_nested_tuple_walrus_drop(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject a spliced nested-tuple factory paired with chained indexing and mid-expression walrus container
    drop `(t[0][1], (t := None))[0]` plus churn allocations (stresses `HIR-B4` & PEA `VirtualTuple` lifetime).
    """

    tag = _unique_tag(rng)
    helper_src = f"""
class _AtWalBox_{tag}:
    def __init__(self, v):
        if v < -999999:
            v = 0
        self.v = v

def _at_wal_make_{tag}(n):
    b = _AtWalBox_{tag}(n)
    return ((1, b),)

def _at_wal_step_{tag}(n):
    t = _at_wal_make_{tag}(n)
    return (t[0][1], (t := None))[0]

def _at_wal_call_{tag}(n):
    return _at_wal_step_{tag}(n).v
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_walv_{tag} = _at_wal_call_{tag}(7)\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_protocol_temp_lifetime_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject temporary protocol-entry receivers (`in`, `not in`, `len`, `__setitem__`) whose return values check
    receiver liveness via weakref across `__bool__`/`__index__`/`__del__`, plus a custom `__getattribute__` that
    swaps `__getattr__` before raising `AttributeError`.
    """

    _ensure_import(tree, 'weakref')
    tag = _unique_tag(rng)
    helper_src = f"""
class _AtPlRes_{tag}:
    def __init__(self, owner):
        self.ref = weakref.ref(owner)
    def __bool__(self):
        return self.ref() is not None
    def __index__(self):
        return 7 if self.ref() is not None else 0

class _AtPlDrop_{tag}:
    def __init__(self, owner, log):
        self.ref = weakref.ref(owner)
        self.log = log
    def __del__(self):
        if hasattr(self, 'log'):
            self.log.append(self.ref() is not None)

class _AtPlCont_{tag}:
    def __init__(self, log):
        self.log = log
    def __contains__(self, k):
        for _ in range(1):
            r = _AtPlRes_{tag}(self)
        return r
    def __len__(self):
        for _ in range(1):
            r = _AtPlRes_{tag}(self)
        return r
    def __setitem__(self, k, v):
        for _ in range(1):
            r = _AtPlDrop_{tag}(self, self.log)
        return r

def _at_pl_make_{tag}(log):
    return _AtPlCont_{tag}(log)

def _at_pl_step_{tag}():
    log = []
    a = 'k' in _at_pl_make_{tag}(log)
    b = 'k' not in _at_pl_make_{tag}(log)
    c = len(_at_pl_make_{tag}(log))
    _at_pl_make_{tag}(log)['x'] = 1
    d = bool(log and log[-1])
    if log and not log[-1]:
        raise RuntimeError(f'protocol_lifetime_early_drop:{{a}},{{b}},{{c}},{{log}}')
    if not (a and (not b) and c == 7 and d):
        raise ValueError(f'protocol_lifetime_mismatch:{{a}},{{b}},{{c}},{{d}}')
    return c
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_plv_{tag} = _at_pl_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_virtual_func_builtins_swap_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject a `VirtualFunc` lambda paired with a sibling callback that temporarily replaces `globals()['__builtins__']`
    (main-thread guarded for thread safety), verifying the pre-existing lambda retains its original builtins mapping.
    """

    _ensure_import(tree, 'threading')
    tag = _unique_tag(rng)
    helper_src = f"""
def _at_vf_swap_{tag}():
    g = globals()
    orig = g['__builtins__']
    alt = dict(orig) if isinstance(orig, dict) else dict(vars(orig))
    alt['len'] = lambda x: 999
    g['__builtins__'] = alt
    return orig

def _at_vf_pair_{tag}(cb):
    return (lambda s: len(s)), cb()

def _at_vf_step_{tag}():
    if threading.current_thread() is not threading.main_thread():
        return 3
    g = globals()
    orig = g['__builtins__']
    try:
        fn_l, _ = _at_vf_pair_{tag}(_at_vf_swap_{tag})
        got = fn_l('abc')
    finally:
        g['__builtins__'] = orig
    if got != 3:
        raise RuntimeError(f'virtual_func_builtins_mismatch:{{got}}')
    return got
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_vfv_{tag} = _at_vf_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_compensated_float_sum_genexpr_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject dict-view and tuple `<genexpr>` float `sum` reductions with catastrophic cancellation (`1e16, 1.0, -1e16`)
    and signed zero (`-0.0`) to verify bit-exact Neumaier compensated summation.
    """

    _ensure_import(tree, 'math')
    tag = _unique_tag(rng)
    helper_src = f"""
_AT_FS_DICT_{tag} = {{'a': 1e16, 'b': 1.0, 'c': -1e16}}
_AT_FS_Z_{tag} = {{'a': -0.0, 'b': -0.0}}

def _at_fs_run_{tag}(d, dz):
    s1 = sum(v * 1.0 for v in d.values())
    s2 = sum(v for v in dz.values())
    if s1 != 1.0 or math.copysign(1.0, s2) != 1.0:
        raise RuntimeError(f'compensated_sum_mismatch:{{s1}},{{s2}}')
    return int(s1)
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_fsv_{tag} = _at_fs_run_{tag}(_AT_FS_DICT_{tag}, _AT_FS_Z_{tag})\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_getattr3_lazy_dict_and_super_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject `super().__getattribute__` on a custom-`__getattribute__` class plus 3-arg `getattr(fn, 'tag', -1)` on
    a fresh function whose `__dict__` is lazily materialized mid-run (stresses `ObjectGetAttr` and `GetAttrDefault`).
    """

    tag = _unique_tag(rng)
    helper_src = f"""
class _AtGa3Base_{tag}:
    def __init__(self, v):
        object.__setattr__(self, 'v', v)
    def __getattribute__(self, name):
        return super().__getattribute__(name)

class _AtGa3Sub_{tag}(_AtGa3Base_{tag}):
    pass

def _at_ga3_read_{tag}(o, f):
    return o.v + getattr(f, 'at_tag_{tag}', 10)

def _at_ga3_step_{tag}():
    o = _AtGa3Sub_{tag}(5)
    def f():
        return 1
    r0 = _at_ga3_read_{tag}(o, f)
    setattr(f, 'at_tag_{tag}', 20)
    r1 = _at_ga3_read_{tag}(o, f)
    delattr(f, 'at_tag_{tag}')
    r2 = _at_ga3_read_{tag}(o, f)
    return r0 + r1 + r2
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_ga3v_{tag} = _at_ga3_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_dense_dispatch_table_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Inject a 16-arm dense integer dispatch loop (stresses QBE jump tables and ARM64 `adr` lowering)."""

    tag = _unique_tag(rng)
    base = rng.randint(0, 5)
    arms = '\n'.join(
        f'        {"if" if i == 0 else "elif"} k == {base + i}:\n            acc = (acc + {i * 3 + 1}) ^ {i + 7}'
        for i in range(16)
    )
    helper_src = f"""
def _at_jt_run_{tag}(seq):
    acc = 0
    for k in seq:
{arms}
        else:
            acc = acc - 13
    return acc

def _at_jt_step_{tag}():
    return _at_jt_run_{tag}(tuple(range({base - 1}, {base + 18})))
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_jtv_{tag} = _at_jt_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_post_leaf_frame_and_del_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject temporary protocol calls whose return objects invoke `sys._getframe(0)` and check weakref liveness
    during `__bool__`/`__index__`/`__del__` (stresses `HIR_FINISH_POST_LEAF`).
    """

    _ensure_import(tree, 'sys')
    _ensure_import(tree, 'weakref')
    tag = _unique_tag(rng)
    helper_src = f"""
class _AtPlfRes_{tag}:
    def __init__(self, owner, log):
        self.ref = weakref.ref(owner)
        self.log = log
    def __bool__(self):
        _ = sys._getframe(0).f_code.co_name
        return self.ref() is not None
    def __index__(self):
        _ = sys._getframe(0).f_code.co_name
        return 5 if self.ref() is not None else 0
    def __del__(self):
        if hasattr(self, 'log'):
            self.log.append(self.ref() is not None)

class _AtPlfBox_{tag}:
    def __init__(self, log):
        self.log = log
    def __contains__(self, k):
        _ = sys._getframe(1).f_code.co_name
        return _AtPlfRes_{tag}(self, self.log)
    def __len__(self):
        _ = sys._getframe(1).f_code.co_name
        return _AtPlfRes_{tag}(self, self.log)

def _at_plf_make_{tag}(log):
    return _AtPlfBox_{tag}(log)

def _at_plf_step_{tag}():
    log = []
    ok1 = ('x' in _at_plf_make_{tag}(log))
    ok2 = (len(_at_plf_make_{tag}(log)) == 5)
    if not (ok1 and ok2) or any(not v for v in log):
        raise RuntimeError(f'post_leaf_trap_failed:{{ok1}},{{ok2}},{{log}}')
    return len(log)
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_plfv_{tag} = _at_plf_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_portable_immortal_const_vault_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject non-small ints, runtime-materialized tuples/frozensets/frozendicts, and closure defaults to stress
    `is_portably_immortal` and `graph.relocating` Vault relocatability.
    """

    tag = _unique_tag(rng)
    big = rng.randint(20_000_000, 90_000_000)
    helper_src = f"""
_AT_PI_INT_{tag} = {big}
_AT_PI_TUP_{tag} = tuple(range({big}, {big + 4}))
_AT_PI_FS_{tag} = frozenset((_AT_PI_INT_{tag}, 'pi_{tag}'))
_AT_PI_FD_{tag} = frozendict({{'a': _AT_PI_INT_{tag}, 'b': 'pi_{tag}'}})

def _at_pi_step_{tag}(d=_AT_PI_TUP_{tag}):
    hit = (_AT_PI_INT_{tag} in _AT_PI_FS_{tag})
    return (d[0] + _AT_PI_FD_{tag}['a']) if hit else -1
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_piv_{tag} = _at_pi_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_c11_watch_htab_reclaim_storm(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject dynamic class/default/weakref churn that stresses C11 `htab.h` tombstones/rehashes and `watches.c`
    without relying on non-deterministic addresses or global mutation races across threads.
    """

    _ensure_import(tree, 'gc')
    tag = _unique_tag(rng)
    helper_src = f"""
def _at_ht_read_{tag}(o):
    return o.v + 1

def _at_ht_step_{tag}():
    acc = 0
    for i in range(6):
        cls = type(f'_AtHt_{tag}_{{i}}', (), {{'v': i + 2}})
        acc += _at_ht_read_{tag}(cls())
        cls.v = i + 5
        acc += _at_ht_read_{tag}(cls())
        del cls
    return acc
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_htv_{tag} = _at_ht_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_wide_int_hoist_cse_and_mod_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject a loop pairing a `wrap_u64` side-op `(c * d)` with a checked `c * d` on 40-bit ints plus a `wide_i128`
    `(a * b - c) % m` check (stresses `IntBinary(wrapping=True)` CSE isolation and 2-word `i128` division).
    """

    tag = _unique_tag(rng)
    c_lo = rng.randint(1, 31)
    d_lo = rng.randint(1, 31)
    helper_src = f"""
class _AtWiBox_{tag}:
    def __init__(self, c, d):
        self.c = c
        self.d = d
        self.z = 0

def _at_wi_loop_{tag}(a, b, box, other):
    s = 0
    t = 0
    for i in range(4):
        c1 = box.c + 0
        d1 = box.d + 0
        s += (((a + i) * b + (c1 * d1)) & 0xFFFF)
        other.z = i
        c2 = box.c + 0
        d2 = box.d + 0
        t = c2 * d2
    w = ((box.c * box.d) - a) % ((1 << 50) + 13)
    return (s, t, w)

def _at_wi_step_{tag}():
    o = _AtWiBox_{tag}(0, 0)
    b1 = _AtWiBox_{tag}(3, 5)
    b2 = _AtWiBox_{tag}((1 << 40) + {c_lo}, (1 << 40) + {d_lo})
    r1 = _at_wi_loop_{tag}(7, 11, b1, o)
    r2 = _at_wi_loop_{tag}(7, 11, b2, o)
    return r1[0] + r2[1] + r2[2]
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_wiv_{tag} = _at_wi_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_divmod_and_unicode_viter_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject unboxed `divmod` (unpacked and escaped) + `VirtualStrIter`/`VirtualEnumIter(str)` over mixed ASCII,
    Latin-1, UCS-2, and UCS-4 strings.
    """

    tag = _unique_tag(rng)
    div_v = rng.choice((-7, 7, -13, 13))
    helper_src = f"""
def _at_dm_step_{tag}():
    q, r = divmod(12345, {div_v})
    esc = divmod(-9876, {div_v})
    acc = q + r + esc[0] + esc[1]
    for s in ('abc', 'caf\\xe9', 'hi\\u2603', 'go\\U0001f680'):
        for i, ch in enumerate(s):
            acc += (i + 1) * ord(ch)
    return acc
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_dmv_{tag} = _at_dm_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_object_lock_alias_and_vars_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject an `ObjectLock` two-object scalar-field loop called both unaliased and aliased (`o1 is o2`) plus
    mid-loop `vars(o1)` mutation to stress `StoreField(locked=True, trylock_only=True)` aliasing soundness.
    """

    tag = _unique_tag(rng)
    inc = rng.randint(2, 9)
    helper_src = f"""
class _AtOlObj_{tag}:
    def __init__(self, x, y):
        self.x = x
        self.y = y

def _at_ol_loop_{tag}(a, b, mut):
    acc = 0
    for i in range(5):
        a.x = a.x + b.y + {inc}
        b.y = b.y + 1
        if mut and i == 2:
            vars(a)['x'] = a.x + 17
        acc += a.x - b.y
    return acc

def _at_ol_step_{tag}():
    o1 = _AtOlObj_{tag}(1, 2)
    o2 = _AtOlObj_{tag}(3, 4)
    return _at_ol_loop_{tag}(o1, o2, False) + _at_ol_loop_{tag}(o1, o1, True)
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_olv_{tag} = _at_ol_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_zip_genexpr_pure_splice_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Inject `zip(...)` + pure `<genexpr>` callee splicing and `zip(..., strict=True)` `ValueError` handling."""

    tag = _unique_tag(rng)
    k = rng.randint(2, 7)
    helper_src = f"""
def _at_zg_pure_{tag}(x, y):
    return x * {k} + y

def _at_zg_step_{tag}():
    xs = (1, 2, 3, 4)
    ys = (5, 6, 7, 8)
    tot = sum(_at_zg_pure_{tag}(a, b) for a, b in zip(xs, ys))
    try:
        _ = list(zip(xs, (1, 2), strict=True))
    except ValueError:
        tot += 1
    return tot
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_zgv_{tag} = _at_zg_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


def _tx_raw_intlist_zip_boxelision_trap(tree: ast.Module, fn: ast.FunctionDef, rng: random.Random) -> bool:
    """
    Inject a compact spilled `RawIntList` + 2-arg `VirtualZipIter` + 32-bit rotate + same-block overwritten
    box-store helper into `fn` to torture `intlists.py`, `zips.py`, `wideints.py`, and `boxlocals.py`.
    """

    tag = _unique_tag(rng)
    rot = rng.randint(1, 31)
    n_sp = rng.randint(68, 78)
    helper_src = f"""
_AT_TBL_{tag} = tuple(((i * 0x9E3779B1) ^ 0xA5A5A5A5) & 0xFFFFFFFF for i in range(64))

def _at_ilz_step_{tag}():
    w = [0, 1]
    for i in range(2, {n_sp}):
        w.append((w[i - 1] + w[i - 2] + _AT_TBL_{tag}[i & 63]) & 0xFFFFFFFF)
    w[1] = (w[-1] ^ len(w)) & 0xFFFFFFFF
    a = w[-1]
    x = 1
    for u, v in zip(w[:6], (1, 2, 3, 4)):
        x = (u + v) & 0xFFFF
        a = (((a << {rot}) | (a >> {32 - rot})) + x) & 0xFFFFFFFF
        x = (a ^ v) & 0xFFFF
    return (a, x, w[1], len(w))
"""
    tree.body.extend(_parse_stmts(helper_src))
    inject = _parse_stmts(f'_at_ilzv_{tag} = _at_ilz_step_{tag}()\n')
    _insert_after_docstring(fn.body, inject)
    return True


_TRANSFORM_TABLE: ta.Mapping[str, ta.Callable[[ast.Module, ast.FunctionDef, random.Random], bool]] = frozendict({
    'type_spec_polymorph': _tx_type_spec_polymorph,
    'big_int_mask_cliff': _tx_big_int_mask_cliff,
    'loop_tuple_unpack_rotate': _tx_loop_tuple_unpack_rotate,
    'pic_receiver_thrash': _tx_pic_receiver_thrash,
    'pic_callee_thrash': _tx_pic_callee_thrash,
    'global_guard_churn': _tx_global_guard_churn,
    'descriptor_override_trap': _tx_descriptor_override_trap,
    'code_swap_trap': _tx_code_swap_trap,
    'closure_cell_mutation': _tx_closure_cell_mutation,
    'frame_introspection_probe': _tx_frame_introspection_probe,
    'traceback_deopt_probe': _tx_traceback_deopt_probe,
    'rare_gc_weakref_trigger': _tx_rare_gc_weakref_trigger,
    'rare_monitoring_pulse': _tx_rare_monitoring_pulse,
    'exception_landing_stress': _tx_exception_landing_stress,
    'pea_escape_split': _tx_pea_escape_split,
    'spliced_cold_resumed_range_trap': _tx_spliced_cold_resumed_range_trap,
    'cross_field_alias_loop': _tx_cross_field_alias_loop,
    'side_arm_class_clobber': _tx_side_arm_class_clobber,
    'three_path_guard_stitch': _tx_three_path_guard_stitch,
    'nested_tuple_walrus_drop': _tx_nested_tuple_walrus_drop,
    'protocol_temp_lifetime_trap': _tx_protocol_temp_lifetime_trap,
    'virtual_func_builtins_swap_trap': _tx_virtual_func_builtins_swap_trap,
    'compensated_float_sum_genexpr_trap': _tx_compensated_float_sum_genexpr_trap,
    'getattr3_lazy_dict_and_super_trap': _tx_getattr3_lazy_dict_and_super_trap,
    'dense_dispatch_table_trap': _tx_dense_dispatch_table_trap,
    'post_leaf_frame_and_del_trap': _tx_post_leaf_frame_and_del_trap,
    'portable_immortal_const_vault_trap': _tx_portable_immortal_const_vault_trap,
    'c11_watch_htab_reclaim_storm': _tx_c11_watch_htab_reclaim_storm,
    'wide_int_hoist_cse_and_mod_trap': _tx_wide_int_hoist_cse_and_mod_trap,
    'divmod_and_unicode_viter_trap': _tx_divmod_and_unicode_viter_trap,
    'object_lock_alias_and_vars_trap': _tx_object_lock_alias_and_vars_trap,
    'zip_genexpr_pure_splice_trap': _tx_zip_genexpr_pure_splice_trap,
    'raw_intlist_zip_boxelision_trap': _tx_raw_intlist_zip_boxelision_trap,
})


def apply_ast_transform(
        source: str,
        transform_name: str,
        rng: random.Random,
) -> tuple[str, str] | None:
    """
    Apply the named targeted AST transformation to `source`.
    Returns `(new_source, transform_name)` or `None` if not applicable or invalid.
    """

    fn_tx = _TRANSFORM_TABLE.get(transform_name)
    if fn_tx is None:
        return None
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None

    targets = _target_functions(tree)
    if not targets:
        return None

    chosen = rng.choice(targets)
    if not fn_tx(tree, chosen, rng):
        return None

    ast.fix_missing_locations(tree)
    try:
        new_src = ast.unparse(tree) + '\n'
        compile(new_src, '<fuzz-ast-tx>', 'exec')
    except (SyntaxError, ValueError, RecursionError):
        return None
    return new_src, transform_name
