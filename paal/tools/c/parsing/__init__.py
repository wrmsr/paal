# ruff: noqa: I001
# flake8: noqa: E402
from ....utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)


##


from .ast import (
    AlignasSpec,
    AlignofExpr,
    ArrayDeclarator,
    AsmOperand,
    AsmStmt,
    AssignExpr,
    AstNode,
    AtomicTypeSpec,
    BinaryExpr,
    BreakStmt,
    BuiltinOffsetofExpr,
    BuiltinTypeSpec,
    BuiltinTypesCompatExpr,
    BuiltinVaArgExpr,
    CallExpr,
    CaseStmt,
    CastExpr,
    CharLitExpr,
    CommaExpr,
    CompoundLitExpr,
    CompoundStmt,
    ComputedGotoStmt,
    ContinueStmt,
    DeclaratorNode,
    DeclGroup,
    DeclNode,
    DeclSpecs,
    DefaultStmt,
    DesignatorNode,
    DoWhileStmt,
    EmptyStmt,
    EnumeratorNode,
    EnumSpec,
    ExprNode,
    ExprStmt,
    FieldDeclNode,
    FieldDesignator,
    FloatLitExpr,
    ForStmt,
    FuncDeclarator,
    FuncDefNode,
    GenericAssoc,
    GenericExpr,
    GnuAttr,
    GotoStmt,
    IdentDeclarator,
    IdentExpr,
    IfStmt,
    IndexDesignator,
    IndexExpr,
    InitDeclarator,
    InitItem,
    InitList,
    InitNode,
    IntLitExpr,
    LabelAddrExpr,
    LabelStmt,
    LocalLabelDecl,
    MemberExpr,
    ParamDeclNode,
    PtrDeclarator,
    RecordSpec,
    ReturnStmt,
    SizeofExpr,
    StaticAssertNode,
    StmtExpr,
    StmtNode,
    StringLitExpr,
    SwitchStmt,
    TernaryExpr,
    TopLevelAsmNode,
    TranslationUnit,
    TypedefNameSpec,
    TypeNameNode,
    TypeofSpec,
    TypeSpecNode,
    UnaryExpr,
    WhileStmt,
    declarator_name,
)

from .interfaces import (
    CParser,
)

from .lexer import (
    CLexer,
)

from .parser import (
    NativeCParser,
)

from .spans import (
    EMPTY_SPAN,
    SourceSpan,
)

from .tokens import (
    Token,
    TokenKind,
)
