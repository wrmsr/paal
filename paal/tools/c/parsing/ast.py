"""Native immutable C11 + GNU C AST node hierarchy for `paal.tools.c`."""
from ....utils import dataclasses as dc
from ....utils.abstract import Abstract
from .spans import EMPTY_SPAN
from .spans import SourceSpan


##
# Base AST categories.


class AstNode(Abstract):
    def node_span(self) -> SourceSpan:
        return getattr(self, 'span', EMPTY_SPAN)


class DeclNode(AstNode):
    pass


class TypeSpecNode(AstNode):
    pass


class DeclaratorNode(AstNode):
    pass


class DesignatorNode(AstNode):
    pass


class InitNode(AstNode):
    pass


class StmtNode(AstNode):
    pass


class ExprNode(AstNode):
    pass


##
# GNU attributes.


@dc.dataclass(frozen=True, slots=True)
class GnuAttr(AstNode):
    name: str
    args: tuple[ExprNode | str, ...] = ()
    span: SourceSpan = EMPTY_SPAN


##
# Type specifiers & declaration specifiers.


@dc.dataclass(frozen=True, slots=True)
class BuiltinTypeSpec(TypeSpecNode):
    name: str
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class TypedefNameSpec(TypeSpecNode):
    name: str
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class AtomicTypeSpec(TypeSpecNode):
    type_name: TypeNameNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class TypeofSpec(TypeSpecNode):
    target: TypeNameNode | ExprNode
    unqual: bool = False
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class AlignasSpec(AstNode):
    target: TypeNameNode | ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class DeclSpecs(AstNode):
    storage: tuple[str, ...] = ()
    quals: tuple[str, ...] = ()
    func_specs: tuple[str, ...] = ()
    type_specs: tuple[TypeSpecNode, ...] = ()
    alignas: tuple[AlignasSpec, ...] = ()
    attrs: tuple[GnuAttr, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class FieldDeclNode(AstNode):
    specs: DeclSpecs
    declarator: DeclaratorNode | None = None
    bit_width: ExprNode | None = None
    attrs: tuple[GnuAttr, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class StaticAssertNode(DeclNode):
    cond: ExprNode
    message: str | None = None
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class RecordSpec(TypeSpecNode):
    is_union: bool
    tag: str | None = None
    members: tuple[FieldDeclNode | StaticAssertNode, ...] | None = None
    attrs: tuple[GnuAttr, ...] = ()
    pack_align: int | None = None
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class EnumeratorNode(AstNode):
    name: str
    value: ExprNode | None = None
    attrs: tuple[GnuAttr, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class EnumSpec(TypeSpecNode):
    tag: str | None = None
    enumerators: tuple[EnumeratorNode, ...] | None = None
    attrs: tuple[GnuAttr, ...] = ()
    underlying: TypeNameNode | None = None
    span: SourceSpan = EMPTY_SPAN


##
# Declarators & type names.


@dc.dataclass(frozen=True, slots=True)
class IdentDeclarator(DeclaratorNode):
    name: str | None = None
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class PtrDeclarator(DeclaratorNode):
    inner: DeclaratorNode
    quals: tuple[str, ...] = ()
    attrs: tuple[GnuAttr, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class ArrayDeclarator(DeclaratorNode):
    inner: DeclaratorNode
    size: ExprNode | None = None
    is_static: bool = False
    is_vla_star: bool = False
    quals: tuple[str, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class ParamDeclNode(AstNode):
    specs: DeclSpecs
    declarator: DeclaratorNode | None = None
    attrs: tuple[GnuAttr, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class FuncDeclarator(DeclaratorNode):
    inner: DeclaratorNode
    params: tuple[ParamDeclNode, ...] = ()
    vararg: bool = False
    unprototyped: bool = False
    kr_names: tuple[str, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class TypeNameNode(AstNode):
    specs: DeclSpecs
    declarator: DeclaratorNode | None = None
    span: SourceSpan = EMPTY_SPAN


##
# Initializers.


@dc.dataclass(frozen=True, slots=True)
class FieldDesignator(DesignatorNode):
    name: str
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class IndexDesignator(DesignatorNode):
    index: ExprNode
    end_index: ExprNode | None = None  # GNU [lo ... hi] range designator
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class InitItem(AstNode):
    value: InitList | ExprNode
    designators: tuple[DesignatorNode, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class InitList(InitNode):
    items: tuple[InitItem, ...] = ()
    span: SourceSpan = EMPTY_SPAN


##
# Top-level & local declarations.


@dc.dataclass(frozen=True, slots=True)
class InitDeclarator(AstNode):
    declarator: DeclaratorNode
    init: InitList | ExprNode | None = None
    asm_label: str | None = None
    attrs: tuple[GnuAttr, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class DeclGroup(DeclNode):
    specs: DeclSpecs
    declarators: tuple[InitDeclarator, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class FuncDefNode(DeclNode):
    specs: DeclSpecs
    declarator: DeclaratorNode
    body: CompoundStmt
    kr_decls: tuple[DeclGroup, ...] = ()
    attrs: tuple[GnuAttr, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class TopLevelAsmNode(DeclNode):
    template: str
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class TranslationUnit(AstNode):
    filename: str
    decls: tuple[DeclNode, ...] = ()


##
# Statements.


@dc.dataclass(frozen=True, slots=True)
class EmptyStmt(StmtNode):
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class ExprStmt(StmtNode):
    expr: ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class LocalLabelDecl(DeclNode):
    names: tuple[str, ...]
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class CompoundStmt(StmtNode):
    items: tuple[DeclNode | StmtNode, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class IfStmt(StmtNode):
    cond: ExprNode
    then_body: StmtNode
    else_body: StmtNode | None = None
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class WhileStmt(StmtNode):
    cond: ExprNode
    body: StmtNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class DoWhileStmt(StmtNode):
    body: StmtNode
    cond: ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class ForStmt(StmtNode):
    init: DeclGroup | ExprNode | None
    cond: ExprNode | None
    step: ExprNode | None
    body: StmtNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class SwitchStmt(StmtNode):
    cond: ExprNode
    body: StmtNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class CaseStmt(StmtNode):
    value: ExprNode
    stmt: StmtNode
    end_value: ExprNode | None = None  # GNU `case lo ... hi:`
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class DefaultStmt(StmtNode):
    stmt: StmtNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class BreakStmt(StmtNode):
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class ContinueStmt(StmtNode):
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class ReturnStmt(StmtNode):
    value: ExprNode | None = None
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class LabelStmt(StmtNode):
    name: str
    stmt: StmtNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class GotoStmt(StmtNode):
    label: str
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class ComputedGotoStmt(StmtNode):
    target: ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class AsmOperand(AstNode):
    constraint: str
    expr: ExprNode
    symbolic_name: str | None = None


@dc.dataclass(frozen=True, slots=True)
class AsmStmt(StmtNode):
    template: str
    is_volatile: bool = False
    is_goto: bool = False
    outputs: tuple[AsmOperand, ...] = ()
    inputs: tuple[AsmOperand, ...] = ()
    clobbers: tuple[str, ...] = ()
    goto_labels: tuple[str, ...] = ()
    span: SourceSpan = EMPTY_SPAN


##
# Expressions.


@dc.dataclass(frozen=True, slots=True)
class IntLitExpr(ExprNode):
    raw: str
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class FloatLitExpr(ExprNode):
    raw: str
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class CharLitExpr(ExprNode):
    raw: str
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class StringLitExpr(ExprNode):
    parts: tuple[str, ...]
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class IdentExpr(ExprNode):
    name: str
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class LabelAddrExpr(ExprNode):
    label: str
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class UnaryExpr(ExprNode):
    op: str  # '+', '-', '~', '!', '*', '&', '++', '--', 'post++', 'post--'
    operand: ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class SizeofExpr(ExprNode):
    target: TypeNameNode | ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class AlignofExpr(ExprNode):
    target: TypeNameNode | ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class BinaryExpr(ExprNode):
    op: str
    left: ExprNode
    right: ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class AssignExpr(ExprNode):
    op: str
    target: ExprNode
    value: ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class TernaryExpr(ExprNode):
    cond: ExprNode
    if_true: ExprNode | None  # None for GNU Elvis `a ?: b`
    if_false: ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class CommaExpr(ExprNode):
    exprs: tuple[ExprNode, ...]
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class CastExpr(ExprNode):
    type_name: TypeNameNode
    expr: ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class IndexExpr(ExprNode):
    base: ExprNode
    index: ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class MemberExpr(ExprNode):
    base: ExprNode
    member: str
    via_ptr: bool = False
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class CallExpr(ExprNode):
    callee: ExprNode
    args: tuple[ExprNode, ...] = ()
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class CompoundLitExpr(ExprNode):
    type_name: TypeNameNode
    init: InitList
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class StmtExpr(ExprNode):
    body: CompoundStmt
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class GenericAssoc(AstNode):
    type_name: TypeNameNode | None  # None for `default:`
    expr: ExprNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class GenericExpr(ExprNode):
    control: ExprNode
    assocs: tuple[GenericAssoc, ...]
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class BuiltinVaArgExpr(ExprNode):
    ap: ExprNode
    type_name: TypeNameNode
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class BuiltinOffsetofExpr(ExprNode):
    type_name: TypeNameNode
    path: tuple[str | ExprNode, ...]
    span: SourceSpan = EMPTY_SPAN


@dc.dataclass(frozen=True, slots=True)
class BuiltinTypesCompatExpr(ExprNode):
    type_a: TypeNameNode
    type_b: TypeNameNode
    span: SourceSpan = EMPTY_SPAN


##
# Declarator inspection utility.


def declarator_name(decl: DeclaratorNode | None) -> str | None:
    cur = decl
    while cur is not None:
        if isinstance(cur, IdentDeclarator):
            return cur.name
        if isinstance(cur, (PtrDeclarator, ArrayDeclarator, FuncDeclarator)):
            cur = cur.inner
        else:
            return None
    return None
