"""
Blank-line-only style pass. Inserts single blank lines at statement boundaries (never anywhere else), then verifies the
AST is unchanged.

Rules (all within function bodies, at any depth, unless noted):
  R1  if/elif chains (any chain with an `elif`) and match/case: a blank line before each `elif` / `else` / later `case`.
  R2  after a compound statement (if/for/while/with/try/def/class/match) spanning >= 3 lines, when a sibling follows.
  R3  before a nested def/class (or its decorators / leading comments) that is not first in its body.
  R4  before a comment block between two siblings when it is >= 2 lines, or heads a compound statement spanning >= 3.
  R5  (everywhere) after a function/class docstring followed by more statements.
  R6  after a leading `super().__init__(...)` followed by more statements.
"""
import ast
import sys


COMPOUND = (
    ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.TryStar,
    ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Match,
)
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
BODY_FIELDS = ('body', 'orelse', 'finalbody')


class Spacer:
    def __init__(self, src: str) -> None:
        super().__init__()

        self.src = src
        self.lines = src.split('\n')  # 0-based; line n is self.lines[n - 1]
        self.tree = ast.parse(src)
        self.ins: set[int] = set()  # 1-based line numbers to insert a blank line *before*

    def line(self, n: int) -> str:
        return self.lines[n - 1]

    def is_blank(self, n: int) -> bool:
        return not self.line(n).strip()

    def is_comment(self, n: int) -> bool:
        return self.line(n).lstrip().startswith('#')

    @staticmethod
    def indent(s: str) -> int:
        return len(s) - len(s.lstrip())

    def first_line(self, st: ast.stmt) -> int:
        """First source line of the statement, including decorators."""

        if isinstance(st, DEFS) and st.decorator_list:
            return min(d.lineno for d in st.decorator_list)  # the '@' line
        return st.lineno

    def head(self, n: int, col: int) -> int:
        """Move up from line n over comment lines at exactly indentation col; returns the first line of the group."""

        while n > 1 and self.is_comment(n - 1) and self.indent(self.line(n - 1)) == col:
            n -= 1
        return n

    def want_before(self, n: int) -> None:
        """Request a blank line before line n, unless one is already there or line n opens a body."""

        if n <= 1 or self.is_blank(n - 1):
            return
        prev = self.line(n - 1).rstrip()
        if prev.endswith(':') and not self.is_comment(n - 1):
            return  # a block header (or a dict/lambda colon, which can't precede a statement line anyway)
        self.ins.add(n)

    ##

    def span(self, st: ast.stmt) -> int:
        return st.end_lineno - self.first_line(st) + 1

    def visit_body(self, body: list[ast.stmt], in_func: bool) -> None:
        for i, st in enumerate(body):
            nxt = body[i + 1] if i + 1 < len(body) else None

            nf = self.first_line(nxt) if nxt is not None else 0
            if in_func and nxt is not None and nf > st.end_lineno:  # (not `a; b` on one line)
                col = self.indent(self.line(nf))
                gh = self.head(nf, col)  # comments heading the next statement
                ncom = nf - gh

                # R2
                if isinstance(st, COMPOUND) and self.span(st) >= 3:
                    self.want_before(gh)

                # R2b: between adjacent compound siblings when either is big (keeps parallel series even)
                if isinstance(st, COMPOUND) and isinstance(nxt, COMPOUND) and self.span(st) >= 2 and self.span(nxt) >= 3:
                    self.want_before(gh)

                # R3
                if isinstance(nxt, DEFS):
                    self.want_before(gh)

                # R4
                if ncom >= 2 or (ncom >= 1 and isinstance(nxt, COMPOUND) and self.span(nxt) >= 3):
                    self.want_before(gh)

                # R7 (disabled: too mechanical)
                if False and isinstance(nxt, COMPOUND) and self.span(nxt) >= 5 and i >= 2:
                    j = i
                    while j >= 0 and not isinstance(body[j], COMPOUND):
                        if j < i and self.is_blank(self.first_line(body[j + 1]) - 1):
                            break
                        j -= 1
                    if i - j >= 3:
                        self.want_before(gh)

            # R5 / R6
            if isinstance(st, DEFS) and len(st.body) > 1:
                b0 = st.body[0]
                is_doc = isinstance(b0, ast.Expr) and isinstance(b0.value, ast.Constant) and isinstance(b0.value.value, str)
                is_super = (
                    isinstance(st, ast.FunctionDef) and
                    isinstance(b0, ast.Expr) and isinstance(b0.value, ast.Call) and
                    isinstance(b0.value.func, ast.Attribute) and
                    isinstance(b0.value.func.value, ast.Call) and
                    isinstance(b0.value.func.value.func, ast.Name) and b0.value.func.value.func.id == 'super'
                )
                if is_doc or is_super:
                    b1 = st.body[1]
                    f1 = self.first_line(b1)
                    self.want_before(self.head(f1, self.indent(self.line(f1))))
                if is_doc and len(st.body) > 2:
                    b1 = st.body[1]
                    if (
                        isinstance(b1, ast.Expr) and isinstance(b1.value, ast.Call) and
                        isinstance(b1.value.func, ast.Attribute) and
                        isinstance(b1.value.func.value, ast.Call) and
                        isinstance(b1.value.func.value.func, ast.Name) and b1.value.func.value.func.id == 'super'
                    ):
                        b2 = st.body[2]
                        f2 = self.first_line(b2)
                        self.want_before(self.head(f2, self.indent(self.line(f2))))

            # R1
            if in_func and isinstance(st, ast.If):
                self.visit_chain(st)
            if in_func and isinstance(st, ast.Match):
                for c in st.cases[1:]:
                    n = c.pattern.lineno
                    self.want_before(self.head(n, self.indent(self.line(n))))

            # recurse
            child_func = in_func or isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef))
            if isinstance(st, ast.If):
                self.visit_if(st, child_func)
            else:
                for f in BODY_FIELDS:
                    if (sub := getattr(st, f, None)):
                        self.visit_body(sub, child_func)
                for h in getattr(st, 'handlers', ()):
                    self.visit_body(h.body, child_func)
                for c in getattr(st, 'cases', ()):
                    self.visit_body(c.body, child_func)

    def is_elif(self, node: ast.If) -> bool:
        return self.line(node.lineno).lstrip().startswith('elif')

    def visit_if(self, st: ast.If, in_func: bool) -> None:
        self.visit_body(st.body, in_func)
        if len(st.orelse) == 1 and isinstance(st.orelse[0], ast.If) and self.is_elif(st.orelse[0]):
            self.visit_if(st.orelse[0], in_func)
        elif st.orelse:
            self.visit_body(st.orelse, in_func)

    def visit_chain(self, st: ast.If) -> None:
        col = self.indent(self.line(st.lineno))
        has_elif = len(st.orelse) == 1 and isinstance(st.orelse[0], ast.If) and self.is_elif(st.orelse[0])
        if not has_elif:
            return
        node = st
        while True:
            if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If) and self.is_elif(node.orelse[0]):
                node = node.orelse[0]
                self.want_before(self.head(node.lineno, col))
                continue
            if node.orelse:
                n = self.first_line(node.orelse[0]) - 1
                while not (self.line(n).lstrip().startswith('else') and self.indent(self.line(n)) == col):
                    n -= 1
                self.want_before(self.head(n, col))
            break

    def run(self) -> str:
        self.visit_body(self.tree.body, False)
        out = []
        for i, l in enumerate(self.lines, 1):
            if i in self.ins:
                out.append('')
            out.append(l)
        new = '\n'.join(out)
        if ast.dump(ast.parse(new)) != ast.dump(self.tree):
            raise RuntimeError('AST changed')
        return new


def _main() -> None:
    check_only = sys.argv[1] == '-n'
    total = 0
    for path in sys.argv[2 if check_only else 1:]:
        src = open(path).read()
        sp = Spacer(src)
        new = sp.run()
        total += len(sp.ins)
        if not check_only and new != src:
            open(path, 'w').write(new)
    print(f'inserted {total} blank lines')


if __name__ == '__main__':
    _main()
