"""Token kinds, keyword tables, and immutable `Token` records for C11 + GNU C."""
import typing as ta

from ....utils import dataclasses as dc
from ....utils.enum import Enum
from .spans import SourceSpan


##


class TokenKind(Enum):
    EOF = 'eof'
    IDENT = 'ident'
    INT_LIT = 'int_lit'
    FLOAT_LIT = 'float_lit'
    CHAR_LIT = 'char_lit'
    STR_LIT = 'str_lit'

    # Punctuators & operators.
    LPAREN = '('
    RPAREN = ')'
    LBRACKET = '['
    RBRACKET = ']'
    LBRACE = '{'
    RBRACE = '}'
    DOT = '.'
    ARROW = '->'
    INC = '++'
    DEC = '--'
    AMP = '&'
    STAR = '*'
    PLUS = '+'
    MINUS = '-'
    TILDE = '~'
    BANG = '!'
    SLASH = '/'
    PERCENT = '%'
    LSHIFT = '<<'
    RSHIFT = '>>'
    LT = '<'
    GT = '>'
    LE = '<='
    GE = '>='
    EQ = '=='
    NE = '!='
    CARET = '^'
    PIPE = '|'
    LAND = '&&'
    LOR = '||'
    QUESTION = '?'
    COLON = ':'
    SEMI = ';'
    ELLIPSIS = '...'
    ASSIGN = '='
    MUL_ASSIGN = '*='
    DIV_ASSIGN = '/='
    MOD_ASSIGN = '%='
    ADD_ASSIGN = '+='
    SUB_ASSIGN = '-='
    LSHIFT_ASSIGN = '<<='
    RSHIFT_ASSIGN = '>>='
    AND_ASSIGN = '&='
    XOR_ASSIGN = '^='
    OR_ASSIGN = '|='
    COMMA = ','

    # C11 keywords.
    KW_AUTO = 'auto'
    KW_BREAK = 'break'
    KW_CASE = 'case'
    KW_CHAR = 'char'
    KW_CONST = 'const'
    KW_CONTINUE = 'continue'
    KW_DEFAULT = 'default'
    KW_DO = 'do'
    KW_DOUBLE = 'double'
    KW_ELSE = 'else'
    KW_ENUM = 'enum'
    KW_EXTERN = 'extern'
    KW_FLOAT = 'float'
    KW_FOR = 'for'
    KW_GOTO = 'goto'
    KW_IF = 'if'
    KW_INLINE = 'inline'
    KW_INT = 'int'
    KW_LONG = 'long'
    KW_REGISTER = 'register'
    KW_RESTRICT = 'restrict'
    KW_RETURN = 'return'
    KW_SHORT = 'short'
    KW_SIGNED = 'signed'
    KW_SIZEOF = 'sizeof'
    KW_STATIC = 'static'
    KW_STRUCT = 'struct'
    KW_SWITCH = 'switch'
    KW_TYPEDEF = 'typedef'
    KW_UNION = 'union'
    KW_UNSIGNED = 'unsigned'
    KW_VOID = 'void'
    KW_VOLATILE = 'volatile'
    KW_WHILE = 'while'
    KW_ALIGNAS = '_Alignas'
    KW_ALIGNOF = '_Alignof'
    KW_ATOMIC = '_Atomic'
    KW_BOOL = '_Bool'
    KW_COMPLEX = '_Complex'
    KW_GENERIC = '_Generic'
    KW_IMAGINARY = '_Imaginary'
    KW_NORETURN = '_Noreturn'
    KW_STATIC_ASSERT = '_Static_assert'
    KW_THREAD_LOCAL = '_Thread_local'

    # GNU C & extended C keywords.
    KW_ATTRIBUTE = '__attribute__'
    KW_EXTENSION = '__extension__'
    KW_TYPEOF = '__typeof__'
    KW_TYPEOF_UNQUAL = 'typeof_unqual'
    KW_AUTO_TYPE = '__auto_type'
    KW_ASM = '__asm__'
    KW_LABEL = '__label__'
    KW_INT128 = '__int128'
    KW_FLOAT16 = '_Float16'
    KW_FLOAT32 = '_Float32'
    KW_FLOAT64 = '_Float64'
    KW_FLOAT128 = '_Float128'
    KW_FLOAT32X = '_Float32x'
    KW_FLOAT64X = '_Float64x'
    KW_NONNULL = '_Nonnull'
    KW_NULLABLE = '_Nullable'
    KW_NULL_UNSPECIFIED = '_Null_unspecified'
    KW_NULLABLE_RESULT = '_Nullable_result'
    KW_BUILTIN_VA_ARG = '__builtin_va_arg'
    KW_BUILTIN_OFFSETOF = '__builtin_offsetof'
    KW_BUILTIN_TYPES_COMPAT = '__builtin_types_compatible_p'


KEYWORDS: ta.Mapping[str, TokenKind] = frozendict({
    'auto': TokenKind.KW_AUTO,
    'break': TokenKind.KW_BREAK,
    'case': TokenKind.KW_CASE,
    'char': TokenKind.KW_CHAR,
    'const': TokenKind.KW_CONST,
    '__const': TokenKind.KW_CONST,
    '__const__': TokenKind.KW_CONST,
    'continue': TokenKind.KW_CONTINUE,
    'default': TokenKind.KW_DEFAULT,
    'do': TokenKind.KW_DO,
    'double': TokenKind.KW_DOUBLE,
    'else': TokenKind.KW_ELSE,
    'enum': TokenKind.KW_ENUM,
    'extern': TokenKind.KW_EXTERN,
    'float': TokenKind.KW_FLOAT,
    'for': TokenKind.KW_FOR,
    'goto': TokenKind.KW_GOTO,
    'if': TokenKind.KW_IF,
    'inline': TokenKind.KW_INLINE,
    '__inline': TokenKind.KW_INLINE,
    '__inline__': TokenKind.KW_INLINE,
    'int': TokenKind.KW_INT,
    'long': TokenKind.KW_LONG,
    'register': TokenKind.KW_REGISTER,
    'restrict': TokenKind.KW_RESTRICT,
    '__restrict': TokenKind.KW_RESTRICT,
    '__restrict__': TokenKind.KW_RESTRICT,
    'return': TokenKind.KW_RETURN,
    'short': TokenKind.KW_SHORT,
    'signed': TokenKind.KW_SIGNED,
    '__signed': TokenKind.KW_SIGNED,
    '__signed__': TokenKind.KW_SIGNED,
    'sizeof': TokenKind.KW_SIZEOF,
    'static': TokenKind.KW_STATIC,
    'struct': TokenKind.KW_STRUCT,
    'switch': TokenKind.KW_SWITCH,
    'typedef': TokenKind.KW_TYPEDEF,
    'union': TokenKind.KW_UNION,
    'unsigned': TokenKind.KW_UNSIGNED,
    'void': TokenKind.KW_VOID,
    'volatile': TokenKind.KW_VOLATILE,
    '__volatile': TokenKind.KW_VOLATILE,
    '__volatile__': TokenKind.KW_VOLATILE,
    'while': TokenKind.KW_WHILE,
    '_Alignas': TokenKind.KW_ALIGNAS,
    'alignas': TokenKind.KW_ALIGNAS,
    '_Alignof': TokenKind.KW_ALIGNOF,
    'alignof': TokenKind.KW_ALIGNOF,
    '__alignof': TokenKind.KW_ALIGNOF,
    '__alignof__': TokenKind.KW_ALIGNOF,
    '_Atomic': TokenKind.KW_ATOMIC,
    '_Bool': TokenKind.KW_BOOL,
    '_Complex': TokenKind.KW_COMPLEX,
    '__complex__': TokenKind.KW_COMPLEX,
    '_Generic': TokenKind.KW_GENERIC,
    '_Imaginary': TokenKind.KW_IMAGINARY,
    '_Noreturn': TokenKind.KW_NORETURN,
    '_Static_assert': TokenKind.KW_STATIC_ASSERT,
    'static_assert': TokenKind.KW_STATIC_ASSERT,
    '_Thread_local': TokenKind.KW_THREAD_LOCAL,
    '__thread': TokenKind.KW_THREAD_LOCAL,
    '__attribute__': TokenKind.KW_ATTRIBUTE,
    '__attribute': TokenKind.KW_ATTRIBUTE,
    '__extension__': TokenKind.KW_EXTENSION,
    'typeof': TokenKind.KW_TYPEOF,
    '__typeof': TokenKind.KW_TYPEOF,
    '__typeof__': TokenKind.KW_TYPEOF,
    'typeof_unqual': TokenKind.KW_TYPEOF_UNQUAL,
    '__typeof_unqual': TokenKind.KW_TYPEOF_UNQUAL,
    '__typeof_unqual__': TokenKind.KW_TYPEOF_UNQUAL,
    '__auto_type': TokenKind.KW_AUTO_TYPE,
    'asm': TokenKind.KW_ASM,
    '__asm': TokenKind.KW_ASM,
    '__asm__': TokenKind.KW_ASM,
    '__label__': TokenKind.KW_LABEL,
    '__int128': TokenKind.KW_INT128,
    '__int128_t': TokenKind.KW_INT128,
    '_Float16': TokenKind.KW_FLOAT16,
    '__fp16': TokenKind.KW_FLOAT16,
    '__bf16': TokenKind.KW_FLOAT16,
    '_Float32': TokenKind.KW_FLOAT32,
    '_Float64': TokenKind.KW_FLOAT64,
    '_Float128': TokenKind.KW_FLOAT128,
    '_Float128x': TokenKind.KW_FLOAT128,
    '__float80': TokenKind.KW_FLOAT128,
    '__float128': TokenKind.KW_FLOAT128,
    '_Float32x': TokenKind.KW_FLOAT32X,
    '_Float64x': TokenKind.KW_FLOAT64X,
    '_Nonnull': TokenKind.KW_NONNULL,
    '_Nullable': TokenKind.KW_NULLABLE,
    '_Null_unspecified': TokenKind.KW_NULL_UNSPECIFIED,
    '_Nullable_result': TokenKind.KW_NULLABLE_RESULT,
    '__builtin_va_arg': TokenKind.KW_BUILTIN_VA_ARG,
    '__builtin_offsetof': TokenKind.KW_BUILTIN_OFFSETOF,
    '__builtin_types_compatible_p': TokenKind.KW_BUILTIN_TYPES_COMPAT,
})


STORAGE_CLASS_TOKENS: frozenset[TokenKind] = frozenset({
    TokenKind.KW_TYPEDEF,
    TokenKind.KW_EXTERN,
    TokenKind.KW_STATIC,
    TokenKind.KW_THREAD_LOCAL,
    TokenKind.KW_AUTO,
    TokenKind.KW_REGISTER,
})

TYPE_QUAL_TOKENS: frozenset[TokenKind] = frozenset({
    TokenKind.KW_CONST,
    TokenKind.KW_RESTRICT,
    TokenKind.KW_VOLATILE,
    TokenKind.KW_ATOMIC,
    TokenKind.KW_NONNULL,
    TokenKind.KW_NULLABLE,
    TokenKind.KW_NULL_UNSPECIFIED,
    TokenKind.KW_NULLABLE_RESULT,
})

FUNC_SPEC_TOKENS: frozenset[TokenKind] = frozenset({
    TokenKind.KW_INLINE,
    TokenKind.KW_NORETURN,
})

BUILTIN_TYPE_TOKENS: frozenset[TokenKind] = frozenset({
    TokenKind.KW_VOID,
    TokenKind.KW_CHAR,
    TokenKind.KW_SHORT,
    TokenKind.KW_INT,
    TokenKind.KW_LONG,
    TokenKind.KW_FLOAT,
    TokenKind.KW_DOUBLE,
    TokenKind.KW_SIGNED,
    TokenKind.KW_UNSIGNED,
    TokenKind.KW_BOOL,
    TokenKind.KW_COMPLEX,
    TokenKind.KW_IMAGINARY,
    TokenKind.KW_INT128,
    TokenKind.KW_FLOAT16,
    TokenKind.KW_FLOAT32,
    TokenKind.KW_FLOAT64,
    TokenKind.KW_FLOAT128,
    TokenKind.KW_FLOAT32X,
    TokenKind.KW_FLOAT64X,
    TokenKind.KW_AUTO_TYPE,
})

ASSIGN_TOKENS: ta.Mapping[TokenKind, str] = frozendict({
    TokenKind.ASSIGN: '=',
    TokenKind.MUL_ASSIGN: '*=',
    TokenKind.DIV_ASSIGN: '/=',
    TokenKind.MOD_ASSIGN: '%=',
    TokenKind.ADD_ASSIGN: '+=',
    TokenKind.SUB_ASSIGN: '-=',
    TokenKind.LSHIFT_ASSIGN: '<<=',
    TokenKind.RSHIFT_ASSIGN: '>>=',
    TokenKind.AND_ASSIGN: '&=',
    TokenKind.XOR_ASSIGN: '^=',
    TokenKind.OR_ASSIGN: '|=',
})


@dc.dataclass(frozen=True, slots=True)
class Token:
    kind: TokenKind
    text: str
    span: SourceSpan
