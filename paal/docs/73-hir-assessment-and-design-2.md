Note: this is a response to `73-the-two-jits-and-the-optimizing-tier.md` by the author of `73-hir-assessment-and-design.md`.

That is a remarkably complementary review—and the fact that two independent reviews converged on the same structural diagnosis
from completely different probes is strong confirmation of the direction.

## 1. Where Both Assessments Converged Independently

• rote's role and ceiling: Great single-instruction specialization reference and inline-cache reader (rote/snapshot,
  rote/dsl), poor wide-program execution tier due to inter-site boxing, repeated checks, and I-cache/BTB footprint.
• Values dying at CFG boundaries: Their edge vs. duplicated probe ((x + y if flag else x - y) * z ... paying an extra
  PyFloat_FromDouble + Py_DecRef + 38 instructions at a simple join) is the exact control-flow twin of our sum_totals trace (s
  and Item.total() boxing/re-unboxing across stack and call seams).
• Call-window ceremony surviving inlining: Their same_caller (return o.same(v) still executing 85 instructions and
  writing/clearing 3 localsplus call-window slots despite 0 C calls) is the exact same localsplus-bound artifact.
• The purity wall & multi-frame deopt: Their store_caller (self.val = x; return x refused because replay-from-start would run
  the store twice) points to the exact same HotSpot solution: logical FrameStates that resume after completed effects rather
  than re-running the whole call.
• Core middle-end stack: Maglev-style block-arg/phi typed SSA, CinderX-style ownership/borrow lifetime optimization, preheader
  LICM on FOR_ITER, and alias-preserving scalar replacement (PEA).

## 2. Three Gems in Their Doc We Should Fold Straight Into paal/hir

1. Context-Sensitive Specialization After Inlining (§3: twice(x) called with float and str):
  ◦ Their finding: When twice(x): return x + x is called by both num(2.5, 1.25) and textcaller('a'), twice's own profile is
    polymorphic, so baseline refuses to specialize/inline twice inside num—even though at num's call site, the argument a * b
    is already proven to be an exact float!
  ◦ Design consequence for paal/hir: Bytecode lifting must not prematurely lower polymorphic sites into opaque C helper calls
    before inlining. Instead, lifting emits high-level Python HIR ops (BinaryAdd(lhs, rhs), GetAttr(obj, 'x')), inlining
    splices twice's unspecialized HIR with formal param x bound to num's Float64 SSA value, and then propagating +
    type-directed lowering turns BinaryAdd(Float64, Float64) into FloatAdd—ignoring twice's polluted global profile whenever
    caller types are narrower! (That is exactly how Self, HotSpot C2 IterGVN, and V8 TurboFan's JSOperator ->
    SimplifiedLowering work.)
2. The Live View.label.__code__ = second.__code__ Bug on Master (§5) & Active-Caller Invalidation:
  ◦ Their finding: Mutating View.label.__code__ in-place neither bumps View->tp_version_tag nor changes id(View.label), so
    baseline's inlined render(v) silently returns 'first' instead of 'second'! And they rightly warn about active callers
    already mid-execution when an invalidation happens.
  ◦ How this sharpens paal/hir's watcher design: PyFunction_AddWatcher catches PY_FUNCTION_EVENT_MODIFY_CODE directly and sets
    unit->invalidated = 1. Checking unit->invalidated at (a) function entry, (b) immediately after every un-inlined call, and
    (c) on loop backedges guarantees that even an active caller (def f(v): swap_code(); return v.label(), or a long-running
    loop across threads) immediately sees the mutation and deopts before reaching the stale spliced body.
3. Frame Visibility When an Effectful Inlined Body Re-enters Python on a Cold Path (§4 & §6.2):
  ◦ Their point: In store(self, x): self.val = x; return x, releasing the old value of self.val can run a __del__ finalizer
    (or weakref callback) that inspects sys._getframe() or mutates f_locals. They suggest starting with a real linked frame
    whenever a callee can re-enter Python.
  ◦ Better synthesis for paal/hir: We don't have to pay for a real frame on the 99.99% fast path to satisfy that! On the
    inline DecRef fast path (ob_ref_local >= 2 or immortal), no C or Python can possibly run, so Box.store needs zero frame
    setup. Only on the cold slow path (ob_ref_local == 1 / shared merge, where tp_dealloc / __del__ might actually run) or an
    un-inlined Python call do we materialize Box.store's frame from its FrameState (with action = ResumeAfterEffect)! That
    gives 0 fast-path frame instructions and 100% stack-introspection fidelity even inside __del__.
4. Their §7 Verification Microprobes:
  ◦ All six of their microprobes (edge vs. duplicated join unboxing, twice/num/textcaller caller-specific cloning, same_caller
    zero-window return, store_caller resumable effectful inline, View.label.__code__ + setvectorcall invalidation, and aliased
    v.scale(k).dot(n) deopt identity) are crisp, surgical regression tests we should bake directly into paal/hir/tests/.

## 3. Where Our Plan Intentionally Diverges From Theirs

• Greenfield paal/hir (engine='hir') vs. retrofitting paal/baseline in place: Retrofitting block-argument SSA, multi-frame
  deopt, and PEA into baseline/lowering.py's 6,017 lines of intertwined _vstack / _cur_region / _fl / _inline_ctx state would
  turn it into a 10,000-line hazard and risk destabilizing the working JIT. Keeping baseline and rote untouched as live
  baselines/oracles while building paal/hir cleanly under CODESTYLE.md gives us clean separation and instant 3-way A/B
  comparisons.
• Hookless vectorcall from M0: Rather than treating hookless vectorcall + cache-fed profiling as a distant maybe, building
  paal/hir hookless from M0 eliminates the 15–17% PEP 523 tax and lets hir skip compiling a baseline tier altogether.
