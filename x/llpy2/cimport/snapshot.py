"""
Portable JSON snapshot encoder/decoder for `x.llpy2.cimport.CHeaderModule` with transitive record pruning and
`AbiFingerprint` embedding.
"""
import typing as ta

from paal.tools.c.targets import TargetSpec
from paal.tools.c.targets import parse_target
from paal.tools.c.types import ArrayType
from paal.tools.c.types import CType
from paal.tools.c.types import EnumType
from paal.tools.c.types import FieldDecl
from paal.tools.c.types import FloatKind
from paal.tools.c.types import FloatType
from paal.tools.c.types import FuncParamType
from paal.tools.c.types import FuncType
from paal.tools.c.types import IntRank
from paal.tools.c.types import IntType
from paal.tools.c.types import LayoutCalculator
from paal.tools.c.types import PtrType
from paal.tools.c.types import RecordRefType
from paal.tools.c.types import RecordRegistry
from paal.tools.c.types import VoidType

from ..errors import CImportError
from .fingerprint import AbiFingerprint


##


def encode_ctype(ty: CType, rid_remap: ta.Mapping[int, int]) -> dict[str, ta.Any]:
    if isinstance(ty, VoidType):
        return {'k': 'void'}

    if isinstance(ty, IntType):
        d: dict[str, ta.Any] = {'k': 'int', 'rank': int(ty.rank), 'signed': ty.signed}
        if ty.is_atomic:
            d['atomic'] = True
        if ty.is_volatile:
            d['volatile'] = True
        return d

    if isinstance(ty, FloatType):
        d = {'k': 'float', 'fk': ty.kind.value}
        if ty.is_atomic:
            d['atomic'] = True
        if ty.is_volatile:
            d['volatile'] = True
        return d

    if isinstance(ty, PtrType):
        d = {'k': 'ptr', 'to': encode_ctype(ty.pointee, rid_remap)}
        if ty.is_const:
            d['const'] = True
        if ty.is_atomic:
            d['atomic'] = True
        if ty.is_volatile:
            d['volatile'] = True
        return d

    if isinstance(ty, ArrayType):
        return {'k': 'arr', 'elem': encode_ctype(ty.elem, rid_remap), 'len': ty.length}

    if isinstance(ty, FuncType):
        return {
            'k': 'fn',
            'ret': encode_ctype(ty.ret, rid_remap),
            'params': [[p.name, encode_ctype(p.ty, rid_remap)] for p in ty.params],
            'vararg': ty.vararg,
            'unproto': ty.unprototyped,
        }

    if isinstance(ty, RecordRefType):
        return {'k': 'rec', 'id': rid_remap[ty.record_id], 'tag': ty.tag, 'union': ty.is_union}

    if isinstance(ty, EnumType):
        return {'k': 'enum', 'tag': ty.tag, 'under': encode_ctype(ty.underlying, rid_remap)}

    raise CImportError(f'cannot serialize CType: {ty!r}')


def decode_ctype(d: ta.Mapping[str, ta.Any]) -> CType:
    k = d['k']

    if k == 'void':
        return VoidType()

    if k == 'int':
        return IntType(
            rank=IntRank(d['rank']),
            signed=bool(d['signed']),
            is_atomic=bool(d.get('atomic', False)),
            is_volatile=bool(d.get('volatile', False)),
        )

    if k == 'float':
        return FloatType(
            kind=FloatKind(d['fk']),
            is_atomic=bool(d.get('atomic', False)),
            is_volatile=bool(d.get('volatile', False)),
        )

    if k == 'ptr':
        return PtrType(
            pointee=decode_ctype(d['to']),
            is_const=bool(d.get('const', False)),
            is_atomic=bool(d.get('atomic', False)),
            is_volatile=bool(d.get('volatile', False)),
        )

    if k == 'arr':
        return ArrayType(elem=decode_ctype(d['elem']), length=d['len'])

    if k == 'fn':
        params = tuple(FuncParamType(name=p[0], ty=decode_ctype(p[1])) for p in d['params'])
        return FuncType(
            ret=decode_ctype(d['ret']),
            params=params,
            vararg=bool(d.get('vararg', False)),
            unprototyped=bool(d.get('unproto', False)),
        )

    if k == 'rec':
        return RecordRefType(record_id=int(d['id']), tag=d['tag'], is_union=bool(d['union']))

    if k == 'enum':
        under = decode_ctype(d['under'])
        if not isinstance(under, IntType):
            raise CImportError(f'invalid enum underlying type: {under!r}')
        return EnumType(tag=d['tag'], underlying=under)

    raise CImportError(f'unknown serialized CType kind: {k!r}')


def encode_header_snapshot(
        *,
        target: TargetSpec,
        records: RecordRegistry,
        sel_typedefs: ta.Mapping[str, CType],
        sel_tags: ta.Mapping[str, RecordRefType],
        sel_funcs: ta.Mapping[str, FuncType],
        sel_consts: ta.Mapping[str, int],
        fingerprint: AbiFingerprint | None = None,
) -> dict[str, ta.Any]:
    rid_remap: dict[int, int] = {}
    queue: list[int] = []

    def visit_type(ty: CType) -> None:
        if isinstance(ty, RecordRefType):
            if ty.record_id not in rid_remap:
                rid_remap[ty.record_id] = len(rid_remap)
                queue.append(ty.record_id)

        elif isinstance(ty, PtrType):
            visit_type(ty.pointee)

        elif isinstance(ty, ArrayType):
            visit_type(ty.elem)

        elif isinstance(ty, FuncType):
            visit_type(ty.ret)
            for p in ty.params:
                visit_type(p.ty)

    for ty in sel_typedefs.values():
        visit_type(ty)

    for ref in sel_tags.values():
        visit_type(ref)

    for fn_ty in sel_funcs.values():
        visit_type(fn_ty)

    qi = 0
    while qi < len(queue):
        old_rid = queue[qi]
        qi += 1
        rdef = records.get(old_rid)
        if rdef.fields is not None:
            for fl in rdef.fields:
                visit_type(fl.ty)

    records_out: list[dict[str, ta.Any]] = []
    for old_rid in queue:
        rdef = records.get(old_rid)

        fields_json: list[dict[str, ta.Any]] | None = None
        if rdef.fields is not None:
            fields_json = [
                {
                    'name': fl.name,
                    'ty': encode_ctype(fl.ty, rid_remap),
                    **({'bit_width': fl.bit_width} if fl.bit_width is not None else {}),
                }
                for fl in rdef.fields
            ]

        records_out.append({
            'tag': rdef.tag,
            'is_union': rdef.is_union,
            'fields': fields_json,
            'align_override': rdef.align_override,
            'is_packed': rdef.is_packed,
        })

    out: dict[str, ta.Any] = {
        'schema': 1,
        'target': target.name,
        'records': records_out,
        'typedefs': {k: encode_ctype(v, rid_remap) for k, v in sorted(sel_typedefs.items())},
        'struct_tags': {k: encode_ctype(v, rid_remap) for k, v in sorted(sel_tags.items())},
        'functions': {k: encode_ctype(v, rid_remap) for k, v in sorted(sel_funcs.items())},
        'constants': dict(sorted(sel_consts.items())),
    }

    if fingerprint is not None:
        out['fingerprint'] = fingerprint.to_dict()

    return out


def decode_header_snapshot(
        data: ta.Mapping[str, ta.Any],
) -> tuple[
    TargetSpec,
    RecordRegistry,
    LayoutCalculator,
    dict[str, CType],
    dict[str, RecordRefType],
    dict[str, FuncType],
    dict[str, int],
    AbiFingerprint | None,
]:
    if data.get('schema') != 1:
        raise CImportError(f'unsupported CHeaderModule snapshot schema: {data.get("schema")!r}')

    target = parse_target(str(data['target']))
    records = RecordRegistry()

    raw_recs = data['records']
    for rec in raw_recs:
        records.declare(rec['tag'], is_union=bool(rec['is_union']))

    for rid, rec in enumerate(raw_recs):
        if rec['fields'] is not None:
            flds = [
                FieldDecl(
                    name=fl['name'],
                    ty=decode_ctype(fl['ty']),
                    bit_width=fl.get('bit_width'),
                )
                for fl in rec['fields']
            ]

            records.define(
                rid,
                flds,
                align_override=rec.get('align_override'),
                is_packed=bool(rec.get('is_packed', False)),
            )

    typedefs = {k: decode_ctype(v) for k, v in data['typedefs'].items()}

    struct_tags: dict[str, RecordRefType] = {}
    for k, v in data['struct_tags'].items():
        dt = decode_ctype(v)
        if not isinstance(dt, RecordRefType):
            raise CImportError(f'invalid struct tag in snapshot: {k!r}')
        struct_tags[k] = dt

    functions: dict[str, FuncType] = {}
    for k, v in data['functions'].items():
        ft = decode_ctype(v)
        if not isinstance(ft, FuncType):
            raise CImportError(f'invalid function type in snapshot: {k!r}')
        functions[k] = ft

    constants = {str(k): int(v) for k, v in data['constants'].items()}
    layout = LayoutCalculator(target, records)

    raw_fp = data.get('fingerprint')
    fingerprint = AbiFingerprint.from_dict(raw_fp) if isinstance(raw_fp, ta.Mapping) else None

    return target, records, layout, typedefs, struct_tags, functions, constants, fingerprint
