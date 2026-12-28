import json
import os

import pytest

from .. import cli
from .. import cpu
from .. import paired
from .. import registry
from .. import reporting
from .. import types
from .. import venvs


##


def test_parse_and_format_cpu_mask():
    assert cpu.parse_cpu_mask('0-3') == (0, 1, 2, 3)
    assert cpu.parse_cpu_mask('8, 0-2, 4-5, 2') == (0, 1, 2, 4, 5, 8)
    assert cpu.format_cpu_mask((0, 1, 2, 4, 5, 8)) == '0-2,4-5,8'
    assert cpu.format_cpu_mask(()) == ''

    for bad in ('', '3-1', '-1', '1-2-3'):
        with pytest.raises(ValueError, match='CPU'):
            cpu.parse_cpu_mask(bad)


def test_resolve_masks():
    full, fg, srv, workers = cpu.resolve_masks((0, 1, 2, 3), uses_server_vcpu=False)
    assert full == (0, 1, 2, 3)
    assert fg == (0,)
    assert srv == ()
    assert workers == (1, 2, 3)

    full, fg, srv, workers = cpu.resolve_masks((4, 5, 6, 7), uses_server_vcpu=True)
    assert full == (4, 5, 6, 7)
    assert fg == (4,)
    assert srv == (5,)
    assert workers == (6, 7)

    # Single-vCPU capacity stress pins everything to that one CPU.
    full, fg, srv, workers = cpu.resolve_masks((8,), uses_server_vcpu=False)
    assert full == fg == workers == (8,)
    assert srv == ()


def test_registry_aliases_and_requirements():
    assert registry.get_app_spec('django').name == 'django:portal'
    assert registry.get_app_spec('dj1').name == 'django:portal'
    assert registry.get_app_spec('template').name == 'django:template'
    assert registry.get_app_spec('fastapi').name == 'fastapi:asgi'
    assert registry.get_app_spec('fa1').name == 'fastapi:asgi'
    assert registry.get_app_spec('http').name == 'fastapi:http'
    assert registry.get_app_spec('mix1').name == 'mixed'

    with pytest.raises(KeyError):
        registry.get_app_spec('nonexistent-app')

    for name in ('django:portal', 'fastapi:asgi'):
        spec = registry.get_app_spec(name)
        assert spec.requirements_package is not None
        req_text = venvs.read_requirements_text(spec.requirements_package)
        assert '==' in req_text


def test_reporting_warmup_and_paired_summaries(tmp_path):
    warmup_rows = [
        {'kind': 'setup', 'name': 'django:portal', 'mode': 'cold'},
        {
            'kind': 'base', 't': 1.0, 'cpu': 1.0, 'fg': 1.0,
            'dt': 1.0, 'dc': 1.0, 'df': 1.0, 'cycles': 10, 'us': [[100_000] * 10],
        },
        {
            'kind': 'base', 't': 2.0, 'cpu': 2.0, 'fg': 2.0,
            'dt': 1.0, 'dc': 1.0, 'df': 1.0, 'cycles': 10, 'us': [[100_000] * 10],
        },
        {'kind': 'install', 'wall': 1.25, 'cpu': 1.1, 'fg': 1.0, 'preload': {'loaded': 446}, 'cache': None},
    ]
    for i in range(1, 16):
        warmup_rows.append({
            'kind': 'test',
            't': float(i) + 1.25,
            'cpu': float(i) * 1.5 + 1.1,
            'fg': float(i) + 1.0,
            'dt': 1.0,
            'dc': 1.0,
            'df': 1.0,
            'cycles': 20,
            'us': [[50_000] * 20],
            'comp': 100 if i >= 3 else i * 30,
            'opt': 50,
            'idle': i >= 3,
            'q': 0 if i >= 3 else 15,
            'busy': 0 if i >= 3 else 2,
            'streak': max(0, i - 3),
            'rss': 204_800,
        })
    warmup_rows.append({
        'kind': 'end',
        'cache': {'hits': 30, 'misses': 5, 'saved': 5, 'load_failures': 0},
        'modules': {},
        'tiers': {},
        'bytes': 1024,
        'deopts': 0,
        'arena': {},
    })

    warmup_file = os.path.join(str(tmp_path), 'sample-cold.jsonl')
    with open(warmup_file, 'w', encoding='utf-8') as f:
        for row in warmup_rows:
            f.write(json.dumps(row) + '\n')

    paired_rows = [
        {'kind': 'ready', 'mode': 'py', 'compiles': 0, 'ready_s': 2.0},
        {'kind': 'ready', 'mode': 'jit', 'compiles': 100, 'ready_s': 3.5},
    ]
    for _ in range(4):
        paired_rows.append({
            'kind': 'trial', 'mode': 'py', 'compiles': 0, 'idle': True,
            'dt': 1.0, 'dc': 1.0, 'df': 1.0, 'n': 10, 'per': [0.1],
        })
        paired_rows.append({
            'kind': 'trial', 'mode': 'jit', 'compiles': 100, 'idle': True,
            'dt': 0.5, 'dc': 0.5, 'df': 0.5, 'n': 10, 'per': [0.05],
        })
    paired_rows.append({'kind': 'stats', 'mode': 'py', 'counts': {'code_ids': 10, 'starts': 100}})
    paired_rows.append({'kind': 'stats', 'mode': 'jit', 'counts': {'sum': 0, 'top': []}})
    paired_rows.append({
        'kind': 'profile',
        'mode': 'jit',
        'samples': 100,
        'categories': {
            'JIT:opt': 30, 'JIT:FL': 5, 'llpy': 15, 'entries': 5,
            'py:opcode': 2, 'py:alloc_gc': 10, 'py:refcnt': 5,
        },
        'extra_compiles': 0,
    })

    paired_file = os.path.join(str(tmp_path), 'sample-pair.ndjson')
    with open(paired_file, 'w', encoding='utf-8') as f:
        for row in paired_rows:
            f.write(json.dumps(row) + '\n')

    summary = reporting.summarize_paths([str(tmp_path)])
    assert 'sample-cold' in summary
    assert 'sample-pair' in summary
    assert summary['sample-cold']['settled'] is True
    assert summary['sample-cold']['loaded'] == 446
    assert summary['sample-cold']['components'] == [2.0]
    assert summary['sample-pair']['wall'] == [2.0, 2.0, 2.0]
    assert summary['sample-pair']['wins'] == 4
    assert summary['sample-pair']['profiles']['jit']['jit'] == 35.0
    assert summary['sample-pair']['profiles']['jit']['jit_fl'] == 5.0

    table = reporting.format_summary_table(summary)
    assert 'sample-pair' in table
    assert 'sample-cold' in table


def test_cli_parser_accepts_core_subcommands():
    parser = cli.build_parser()
    assert parser.parse_args(['list']).command == 'list'
    assert parser.parse_args(['setup', 'django', 'fastapi']).apps == ['django', 'fastapi']
    warm = parser.parse_args([
        'warmup', 'django', 'cold', '--cache-dir', 'cache-dir', '--cpu-mask', '0-3', '--hookless',
    ])
    assert warm.command == 'warmup'
    assert warm.hookless is True
    pair = parser.parse_args(['paired', 'fastapi', '--reps', '4', '--window', '0.1', '--no-sampler'])
    assert pair.command == 'paired'
    assert pair.reps == 4
    assert pair.no_sampler is True


def test_paired_worker_cli_args_uses_real_module_name():
    cfg = types.PairedConfig(app='django:portal', reps=2, no_sampler=True)
    cmd = paired._worker_cli_args(cfg, arm_mode='py')
    m_idx = cmd.index('-m')
    assert cmd[m_idx + 1] != '__main__'
    assert cmd[m_idx + 1].endswith('.paired')
    assert '--worker-arm' in cmd
    assert 'py' in cmd
