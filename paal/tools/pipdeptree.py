"""
Inspect installed Python distributions using only the standard library (Python 3.10+).

    python -m pipdeptree
    python -m pipdeptree -r -p urllib3
    python -m pipdeptree -p 'requests[socks]' --json-tree
    python -m pipdeptree --python .venv/bin/python --json

Reads local distribution metadata. A direct URL contributes a dependency by name only.
No imports of the inspected distributions, package index requests, or pip subprocesses.
"""
import argparse
import collections
import dataclasses as dc
import fnmatch
import functools
import importlib.metadata
import json
import os.path
import platform
import re
import site
import subprocess
import sys
import typing as ta


Graph: ta.TypeAlias = ta.Mapping['Package', ta.Sequence['Dependency']]
JsonObject: ta.TypeAlias = dict[str, ta.Any]


##


def _normalize(name: str) -> str:
    return re.sub(r'[-_.]+', '-', name).lower()


##
# Installed version comparisons (PEP 440)


_VERSION = re.compile(r"""
    v?(?:(?P<epoch>[0-9]+)!)?
    (?P<release>[0-9]+(?:\.[0-9]+)*)
    (?:[-_.]?(?P<pre>alpha|a|beta|b|preview|pre|rc|c)[-_.]?(?P<pre_n>[0-9]*))?
    (?:-(?P<dash>[0-9]+)|[-_.]?(?:post|rev|r)[-_.]?(?P<post>[0-9]*))?
    (?:[-_.]?dev[-_.]?(?P<dev>[0-9]*))?
    (?:\+(?P<local>[a-z0-9]+(?:[-_.][a-z0-9]+)*))?
""", re.VERBOSE | re.IGNORECASE | re.ASCII)

_CLAUSE = re.compile(r'(===|==|!=|~=|>=|<=|>|<)\s*([a-zA-Z0-9.*_!+-]+)')
_FINAL = 3
_NO_DEV = float('inf')


@dc.dataclass(frozen=True, order=True)
class _Version:
    epoch: int
    release: tuple[int, ...]
    stage: int
    serial: int
    post: int
    dev: float

    precision: int = dc.field(compare=False)
    local: str = dc.field(compare=False)

    def prefix(self, length: int) -> tuple[int, ...]:
        return (self.epoch, *self.release[:length]) + (0,) * (length - len(self.release))

    def __str__(self) -> str:
        text = f'{self.epoch}!' if self.epoch else ''
        text += '.'.join(map(str, self.prefix(self.precision)[1:]))
        if 0 <= self.stage < _FINAL:
            text += ('a', 'b', 'rc')[self.stage] + str(self.serial)
        if self.post >= 0:
            text += f'.post{self.post}'
        if self.dev != _NO_DEV:
            text += f'.dev{self.dev}'
        if self.local:
            text += '+' + self.local
        return text


@functools.lru_cache(maxsize=2048)
def _parse_version(text: str) -> _Version:
    m = _VERSION.fullmatch(text.strip().lower())
    if m is None:
        raise ValueError(f'Invalid version {text!r}')

    release = [int(n) for n in m['release'].split('.')]
    precision = len(release)
    while release and not release[-1]:
        release.pop()

    post = m['dash'] or m['post']
    if m['pre']:
        stage = {'a': 0, 'b': 1}.get(m['pre'][0], 2)
    elif m['dev'] is not None and post is None:
        stage = -1  # 1.dev0 precedes 1a0, while 1.post0.dev0 follows 1.
    else:
        stage = _FINAL

    return _Version(
        epoch=int(m['epoch'] or 0),
        release=tuple(release),
        stage=stage,
        serial=int(m['pre_n'] or 0),
        post=-1 if post is None else int(post or 0),
        dev=_NO_DEV if m['dev'] is None else int(m['dev'] or 0),
        precision=precision,
        local='.'.join(str(int(p)) if p.isdigit() else p for p in re.split(r'[-_.]', m['local'] or '')),
    )


def _match_clause(version: str, op: str, target: str) -> bool:
    if op == '===':
        return version.lower() == target.lower()

    actual = _parse_version(version)
    wanted = _parse_version(target.removesuffix('.*'))

    if op in ('==', '!='):
        if target.endswith('.*'):
            same = actual.prefix(wanted.precision) == wanted.prefix(wanted.precision)
        else:
            same = actual == wanted and (not wanted.local or actual.local == wanted.local)
        return same if op == '==' else not same

    if op == '~=':
        length = wanted.precision - 1
        return actual >= wanted and actual.prefix(length) == wanted.prefix(length)
    if op == '>=':
        return actual >= wanted
    if op == '<=':
        return actual <= wanted

    # Exclusive bounds omit pre-releases of the upper bound and post-releases of the lower bound.
    if op == '<':
        if wanted.stage == _FINAL and wanted.dev == _NO_DEV:
            if wanted.post < 0:
                return (actual.epoch, actual.release) < (wanted.epoch, wanted.release)
            return actual < dc.replace(wanted, dev=0)
        return actual < wanted

    if op == '>':
        if actual.post >= 0 and wanted.post < 0 and dc.replace(actual, post=-1, dev=_NO_DEV) == wanted:
            return False
        return actual > wanted

    raise ValueError(op)


def _matches(version: str, specifier: str) -> bool:
    for clause in specifier.split(','):
        if not clause.strip():
            continue
        if (m := _CLAUSE.fullmatch(clause.strip())) is None:
            raise ValueError(f'Invalid specifier {clause!r}')
        if not _match_clause(version, m[1], m[2]):
            return False
    return True


##
# Environment markers (PEP 508)


@functools.cache
def _marker_environment() -> ta.Mapping[str, str]:
    v = sys.implementation.version
    implementation_version = f'{v.major}.{v.minor}.{v.micro}'
    if v.releaselevel != 'final':
        implementation_version += f'{v.releaselevel[0]}{v.serial}'

    return {
        'implementation_name': sys.implementation.name,
        'implementation_version': implementation_version,
        'os_name': os.name,
        'platform_machine': platform.machine(),
        'platform_python_implementation': platform.python_implementation(),
        'platform_release': platform.release(),
        'platform_system': platform.system(),
        'platform_version': platform.version(),
        'python_full_version': platform.python_version().rstrip('+'),
        'python_version': f'{sys.version_info.major}.{sys.version_info.minor}',
        'sys_platform': sys.platform,
    }


_MARKER_OPERAND = r"""("[^"]*"|'[^']*'|[a-zA-Z_][a-zA-Z_.]*)"""
_MARKER_TEST = re.compile(_MARKER_OPERAND + r'\s*(===|==|!=|~=|<=|>=|<|>|not\s+in|in)\s*' + _MARKER_OPERAND)
_VERSION_MARKERS = frozenset(('implementation_version', 'python_version', 'python_full_version', 'platform_release'))


def _compare_marker(
        left: str,
        op: str,
        right: str,
        *,
        extra: str,
) -> bool:
    def resolve(operand: str) -> str:
        if operand[0] in ('"', "'"):
            return operand[1:-1]
        if operand == 'extra':
            return extra

        key = operand.replace('.', '_')
        if key == 'python_implementation':
            key = 'platform_python_implementation'
        if key not in (env := _marker_environment()):
            raise ValueError(f'Unknown marker {operand!r}')
        return env[key]

    a, b = resolve(left), resolve(right)
    field = right if left[0] in ('"', "'") else left
    if field == 'extra':
        a, b = _normalize(a), _normalize(b)

    if op == 'in':
        return a in b
    if op.startswith('not'):
        return a not in b

    if field in _VERSION_MARKERS:
        try:
            return _match_clause(a, op, b)
        except ValueError:
            # A platform release need not be a Python version.
            pass

    if op == '!=':
        return a != b
    if op in ('==', '<=', '>='):
        return a == b
    if op in ('<', '>'):
        return False
    raise ValueError(f'Invalid comparison {left} {op} {right}')


def _evaluate_marker(marker: str, *, extra: str = '') -> bool:
    if not marker:
        return True

    pos = 0

    def take(token: str) -> bool:
        nonlocal pos
        while pos < len(marker) and marker[pos].isspace():
            pos += 1
        if not marker.startswith(token, pos):
            return False
        pos += len(token)
        return True

    def group() -> bool:
        nonlocal pos
        # Each group is a disjunction of conjunctions. Always consume both sides.
        result = False
        term = True
        while True:
            if take('('):
                value = group()
                if not take(')'):
                    raise ValueError(marker)
            elif (m := _MARKER_TEST.match(marker, pos)) is not None:
                pos = m.end()
                value = _compare_marker(m[1], m[2], m[3], extra=extra)
            else:
                raise ValueError(marker)

            term = term and value
            if take('and'):
                continue
            result = result or term
            if not take('or'):
                return result
            term = True

    value = group()
    if pos != len(marker):
        raise ValueError(marker)
    return value


##
# Requirements


_NAME = r'[a-zA-Z0-9](?:[a-zA-Z0-9._-]*[a-zA-Z0-9])?'
_REQUIREMENT = re.compile(
    rf'(?P<name>{_NAME})\s*(?:\[(?P<extras>[^\]]*)\])?\s*'
    r'(?:@\s*\S+(?=\s|$)|(?P<spec>[^;@]*))\s*(?:;\s*(?P<marker>.+))?',
)


def _split_extras(text: str) -> tuple[str, ...]:
    names = tuple(_normalize(s.strip()) for s in text.split(',') if s.strip())
    if any(not re.fullmatch(_NAME, name) for name in names):
        raise ValueError(f'Invalid extras {text!r}')
    return names


def _parse_specifier(text: str) -> str:
    if text.startswith('(') and text.endswith(')'):
        text = text[1:-1].strip()
    if not text:
        return ''

    clauses: list[tuple[_Version, str]] = []
    for part in text.removesuffix(',').split(','):
        if (m := _CLAUSE.fullmatch(part.strip())) is None:
            raise ValueError(text)
        op, target = m.groups()
        if op == '===':
            clauses.append((_parse_version('0'), op + target))
            continue

        version = _parse_version(target.removesuffix('.*'))
        if op == '~=' and version.precision < 2:
            raise ValueError(text)
        if op not in ('==', '!=') and (version.local or target.endswith('.*')):
            raise ValueError(text)
        wildcard = '.*' if target.endswith('.*') else ''
        if wildcard and (version.stage != _FINAL or version.post >= 0 or version.dev != _NO_DEV or version.local):
            raise ValueError(text)
        clauses.append((version, op + str(version) + wildcard))

    return ','.join(clause for _, clause in sorted(clauses, key=lambda pair: pair[0]))


@dc.dataclass(frozen=True, order=True)
class Package:
    key: str
    name: str
    version: str

    def as_json(self) -> JsonObject:
        return dict(key=self.key, package_name=self.name, installed_version=self.version)


@dc.dataclass(frozen=True)
class Dependency:
    target: Package
    specifier: str = ''
    extra: str = ''
    requested: tuple[str, ...] = ()

    def is_satisfied(self) -> bool:
        if self.target.version == '?':
            return False
        try:
            return _matches(self.target.version, self.specifier)
        except ValueError:
            return False

    def as_json(self, *, reverse: bool = False) -> JsonObject:
        obj = self.target.as_json()
        obj['required_version'] = self.specifier or 'Any'
        if self.extra and not reverse:
            obj['extra'] = self.extra
        return obj


def _parse_requirement(text: str, installed: ta.Mapping[str, Package]) -> tuple[Dependency, str]:
    if (m := _REQUIREMENT.fullmatch(text.strip())) is None:
        raise ValueError(text)

    key = _normalize(m['name'])
    dep = Dependency(
        target=installed.get(key) or Package(key, key, '?'),
        specifier=_parse_specifier((m['spec'] or '').strip()),
        requested=_split_extras(m['extras'] or ''),
    )
    return dep, (m['marker'] or '').strip()


def _read_distributions(
        distributions: ta.Iterable[importlib.metadata.Distribution],
        *,
        warn: ta.Callable[[str], None],
) -> tuple[dict[Package, list[str]], dict[Package, set[str]]]:
    requirements: dict[Package, list[str]] = {}
    extras: dict[Package, set[str]] = {}
    seen: set[str] = set()

    for dist in distributions:
        try:
            metadata = dist.metadata
            name = metadata.get('Name', '')
            version = metadata.get('Version', '')
            if not re.fullmatch(_NAME, name) or not version or not version.isprintable():
                warn(f'Invalid package metadata at {dist.locate_file("")}')
                continue

            key = _normalize(name)
            if key in seen:
                warn(f'Ignoring duplicate distribution {name}=={version}')
                continue

            pkg = Package(key, name, version)
            # Distribution.requires also translates legacy egg-info requires.txt sections.
            requirements[pkg] = list(dict.fromkeys(metadata.get_all('Requires-Dist') or dist.requires or ()))
            extras[pkg] = {_normalize(s) for s in metadata.get_all('Provides-Extra') or ()}
            seen.add(key)

        except (OSError, ValueError, KeyError) as exc:
            warn(f'Cannot read distribution metadata: {exc}')

    return requirements, extras


def _dependency_order(dep: Dependency) -> tuple[str, str]:
    return dep.target.key, dep.extra


@dc.dataclass(frozen=True)
class Environment:
    required: Graph
    optional: ta.Mapping[Package, ta.Sequence[tuple[Dependency, str]]]
    provided: ta.Mapping[Package, ta.AbstractSet[str]]

    def iter_extra(self, pkg: Package, name: str) -> ta.Iterator[Dependency]:
        for dep, marker in self.optional.get(pkg, ()):
            if _evaluate_marker(marker, extra=name):
                yield dc.replace(dep, extra=name)

    def _active_extras(self) -> set[tuple[Package, str]]:
        needs: dict[tuple[Package, str], set[tuple[Package, str]]] = {}
        for pkg, names in self.provided.items():
            for name in names:
                group = list(self.iter_extra(pkg, name))
                if all(d.is_satisfied() for d in group):
                    needs[pkg, name] = {(d.target, x) for d in group for x in d.requested}

        # A group may require other groups, even on the same package.
        active = set(needs)
        while (remaining := {k for k in active if needs[k] <= active}) != active:
            active = remaining
        return active

    def build_graph(
            self,
            *,
            requested: ta.Mapping[str, ta.AbstractSet[str]] | None = None,
            extras: str = 'explicit',
    ) -> dict[Package, list[Dependency]]:
        graph = {pkg: list(deps) for pkg, deps in self.required.items()}
        pending: collections.deque[tuple[Package, str]] = collections.deque()
        if extras != 'none':
            for deps in graph.values():
                pending.extend((d.target, x) for d in deps for x in d.requested)
        if extras == 'active':
            pending.extend(sorted(self._active_extras()))

        for pattern, names in (requested or {}).items():
            for pkg in graph:
                if fnmatch.fnmatchcase(pkg.key, pattern):
                    pending.extend((pkg, name) for name in sorted(names))

        visited: set[tuple[Package, str]] = set()
        while pending:
            pkg, name = pending.popleft()
            if (pkg, name) in visited:
                continue
            visited.add((pkg, name))

            for dep in self.iter_extra(pkg, name):
                if dep.target in graph:
                    graph[pkg].append(dep)
                    pending.extend((dep.target, x) for x in dep.requested)

        for deps in graph.values():
            deps.sort(key=_dependency_order)
        return graph


def read_environment(
        distributions: ta.Iterable[importlib.metadata.Distribution],
        *,
        warn: ta.Callable[[str], None],
) -> Environment:
    requirements, provided = _read_distributions(distributions, warn=warn)
    installed = {pkg.key: pkg for pkg in requirements}
    required: dict[Package, list[Dependency]] = {pkg: [] for pkg in sorted(requirements)}
    optional: dict[Package, list[tuple[Dependency, str]]] = collections.defaultdict(list)

    for pkg, texts in requirements.items():
        for text in texts:
            try:
                dep, marker = _parse_requirement(text, installed)
                if _evaluate_marker(marker):
                    required[pkg].append(dep)
                elif 'extra' in marker:
                    optional[pkg].append((dep, marker))
            except (ValueError, RecursionError):
                warn(f'Ignoring invalid requirement of {pkg.name}: {text!r}')

    return Environment(
        required=required,
        optional=optional,
        provided=provided,
    )


##
# Graph operations


def reverse_graph(graph: Graph) -> dict[Package, list[Dependency]]:
    result: dict[Package, list[Dependency]] = {pkg: [] for pkg in graph}
    for pkg in sorted(graph):
        for dep in graph[pkg]:
            result.setdefault(dep.target, []).append(dc.replace(dep, target=pkg))
    return dict(sorted(result.items()))


def _reachable(
        graph: Graph,
        starts: ta.Iterable[Package],
        *,
        blocked: ta.AbstractSet[Package] = frozenset(),
) -> set[Package]:
    stack = list(starts)
    found: set[Package] = set()
    while stack:
        pkg = stack.pop()
        if pkg in found or pkg in blocked or pkg not in graph:
            continue
        found.add(pkg)
        stack.extend(dep.target for dep in graph[pkg])
    return found


def _postorder(graph: Graph, cycles: list[str]) -> list[Package]:
    order: list[Package] = []
    done: set[Package] = set()
    path: dict[Package, int] = {}

    for start in graph:
        stack = [(start, False)]
        while stack:
            pkg, leaving = stack.pop()
            if leaving:
                del path[pkg]
                done.add(pkg)
                order.append(pkg)
            elif pkg in path:
                cycle = [*list(path)[path[pkg]:], pkg]
                cycles.append(' => '.join(p.key for p in cycle))
            elif pkg in graph and pkg not in done:
                path[pkg] = len(path)
                stack.append((pkg, True))
                stack.extend((d.target, False) for d in reversed(graph[pkg]))

    return order


def find_roots(graph: Graph) -> list[Package]:
    roots = set(graph).difference(dep.target for deps in graph.values() for dep in deps)
    covered = _reachable(graph, roots)
    if len(covered) != len(graph):
        # A cycle with no incoming edges has no zero-indegree node. In reverse finish order
        # the first uncovered node belongs to a source component, as do all its ancestors.
        parents = reverse_graph(graph)
        for pkg in reversed(_postorder(graph, [])):
            if pkg not in covered:
                roots.update(_reachable(parents, [pkg]))
                covered.update(_reachable(graph, [pkg], blocked=covered))
    return sorted(roots)


def filter_graph(
        graph: Graph,
        *,
        include: ta.Collection[str],
        exclude: ta.Collection[str],
        exclude_dependencies: bool = False,
        warn: ta.Callable[[str], None],
) -> dict[Package, list[Dependency]]:
    def select(patterns: ta.Iterable[str]) -> set[Package]:
        matched: set[Package] = set()
        for pattern in patterns:
            group = {pkg for pkg in graph if fnmatch.fnmatchcase(pkg.key, pattern)}
            if not group:
                warn(f'No packages matched {pattern!r}')
            matched.update(group)
        return matched

    selected = select(include)
    keep = _reachable(graph, selected) if include else set(graph)
    excluded = select(exclude)
    if excluded and exclude_dependencies:
        # Retain shared dependencies still reachable from another root.
        keep.intersection_update(_reachable(graph, find_roots(graph), blocked=excluded))
    keep.difference_update(excluded)

    return {
        pkg: [dep for dep in graph[pkg] if dep.target in keep or dep.target not in graph]
        for pkg in sorted(keep)
        if pkg.version != '?' or any(d.target in keep for d in graph[pkg])
    }


def check_graph(graph: Graph) -> ta.Iterator[str]:
    for pkg, deps in graph.items():
        issues = [
            f'  - {d.target.key} [required: {d.specifier or "Any"}, installed: {d.target.version}]'
            for d in deps if not d.is_satisfied()
        ]
        if issues:
            yield '\n'.join([f'* {pkg.name}=={pkg.version}', *issues])

    cycles: list[str] = []
    _postorder(graph, cycles)
    if cycles:
        yield '* Cyclic dependencies found:\n  ' + '\n  '.join(dict.fromkeys(cycles))


##
# Rendering


@dc.dataclass(frozen=True)
class TreeRow:
    depth: int
    parent: Package | None
    dependency: Dependency
    repeated: bool

    def as_text(self, *, reverse: bool = False) -> str:
        dep = self.dependency
        pkg = dep.target
        if self.parent is None:
            return f'{pkg.name}=={pkg.version}'

        if reverse:
            label = f'{pkg.name}=={pkg.version} [requires: {self.parent.name}{dep.specifier}'
        else:
            label = f'{pkg.name} [required: {dep.specifier or "Any"}, installed: {pkg.version}'
        if dep.extra:
            label += f', extra: {dep.extra}'
        return '  ' * self.depth + '- ' + label + ('] (*)' if self.repeated else ']')


def iter_tree(
        graph: Graph,
        *,
        reverse: bool = False,
        all_packages: bool = False,
        max_depth: int | None = None,
        active_extras: bool = False,
        environment: Environment | None = None,
) -> ta.Iterator[TreeRow]:
    for root in sorted(graph) if all_packages else find_roots(graph):
        # Record expansions per edge, since a second path may request different extras.
        seen: dict[tuple[Package, str], set[Dependency]] = collections.defaultdict(set)
        truncated: dict[tuple[Package, str], int] = {}
        path: list[tuple[Package, str]] = []
        stack: list[tuple[int, Package | None, Dependency]] = [(0, None, Dependency(root, root.version))]
        while stack:
            depth, parent, dep = stack.pop()
            pkg = dep.target
            children = graph.get(pkg, ())
            if parent is not None and not active_extras:
                if reverse:
                    children = [d for d in children if not dep.extra or dep.extra in d.requested]
                elif environment is not None and dep.requested:
                    # A requirement like foo[bar] can explain an existing edge on this path
                    # even when --extras none kept the group out of global package selection.
                    children = [d for d in children if not d.extra]
                    for name in dep.requested:
                        children.extend(d for d in environment.iter_extra(pkg, name) if d.target in graph)
                    children.sort(key=_dependency_order)
                else:
                    children = [d for d in children if not d.extra or d.extra in dep.requested]

            key = (pkg, dep.extra if reverse and not active_extras else '')
            if depth < truncated.get(key, 0):
                del truncated[key]
                seen[key].clear()
            fresh = [d for d in children if d not in seen[key]]

            if max_depth is not None:
                del path[depth:]
                # Revisit a branch only if the previous pass actually left something hidden.
                if depth >= max_depth:
                    if fresh:
                        truncated.update((ancestor, i) for i, ancestor in enumerate(path))
                    children = fresh = []
                path.append(key)

            seen[key].update(fresh)
            yield TreeRow(
                depth=depth,
                parent=parent,
                dependency=dep,
                repeated=bool(children) and not fresh,
            )
            for child in reversed(fresh):
                stack.append((depth + 1, pkg, child))


def render_json(graph: Graph, *, reverse: bool = False) -> list[JsonObject]:
    return [
        {
            'package': pkg.as_json(),
            'dependencies': [d.as_json(reverse=reverse) for d in graph[pkg]],
        }
        for pkg in sorted(graph, key=lambda p: (p.version == '?', p.key))
    ]


def render_json_tree(rows: ta.Iterable[TreeRow], *, reverse: bool = False) -> list[JsonObject]:
    roots: list[JsonObject] = []
    levels = [roots]
    for row in rows:
        node = row.dependency.as_json(reverse=reverse)
        children: list[JsonObject] = []
        node['dependencies'] = children
        if row.repeated:
            node['repeated'] = True
        levels[row.depth].append(node)
        levels[row.depth + 1:] = [children]
    return roots


##
# Command line


def _parse_patterns(values: ta.Sequence[str]) -> dict[str, set[str]]:
    patterns: dict[str, set[str]] = {}
    for value in values:
        for item in re.split(r',(?=[^\]]*(?:\[|$))', value):
            m = re.fullmatch(r'([^\[\],\s]+)(?:\[([^\[\]]+)\])?', item.strip())
            if m is None:
                raise ValueError(f'Invalid package filter {item!r}')
            patterns.setdefault(_normalize(m[1]), set()).update(_split_extras(m[2] or ''))
    return patterns


def _get_paths(*, user_only: bool, local_only: bool) -> list[str] | None:
    if user_only:
        user_site = site.getusersitepackages()
        return [user_site] if isinstance(user_site, str) else list(user_site)
    if local_only and sys.prefix != sys.base_prefix:
        prefix = os.path.abspath(sys.prefix) + os.sep
        return [p for p in sys.path if os.path.abspath(p).startswith(prefix)]
    return None


def _run_python(python: str, args: ta.Sequence[str]) -> ta.NoReturn:
    if python == 'auto':
        prefix = os.environ.get('VIRTUAL_ENV') or os.environ.get('CONDA_PREFIX')
        if not prefix and sys.prefix != sys.base_prefix:
            prefix = sys.prefix
        if not prefix:
            raise SystemExit('No active virtual environment')
        if os.name == 'nt':
            python = os.path.join(prefix, 'Scripts', 'python.exe')
        else:
            python = os.path.join(prefix, 'bin', 'python')

    try:
        result = subprocess.run([python, sys.argv[0], *args], timeout=300, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f'Cannot run {python!r}: {exc}') from exc
    raise SystemExit(result.returncode)


def _main() -> None:
    interpreter = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    interpreter.add_argument('--python', help='run under another Python 3.10+ interpreter, or auto for an active venv')

    parser = argparse.ArgumentParser(
        description='Show dependencies of installed Python packages. Defaults to an ASCII tree.',
        parents=[interpreter],
        allow_abbrev=False,
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--path', action='append', help='search only this package directory (repeatable)')
    source.add_argument(
        '-l',
        '--local-only',
        action='store_true',
        help='omit global packages in a virtual environment',
    )
    source.add_argument(
        '-u',
        '--user-only',
        action='store_true',
        help='inspect the user site only',
    )

    parser.add_argument(
        '-p',
        '--packages',
        action='append',
        help='names or globs, e.g. requests[socks],pip',
    )
    parser.add_argument(
        '-e',
        '--exclude',
        action='append',
        help='comma-separated names or globs to omit',
    )
    parser.add_argument('--exclude-dependencies', action='store_true', help='also omit dependencies left orphaned')
    parser.add_argument(
        '-r',
        '--reverse',
        action='store_true',
        help='show what depends on each package',
    )
    parser.add_argument(
        '-a',
        '--all',
        action='store_true',
        help='start an ASCII tree at every package',
    )
    parser.add_argument(
        '-d',
        '--depth',
        type=int,
        help='maximum ASCII tree depth, with roots at zero',
    )
    parser.add_argument(
        '-x',
        '--extras',
        choices=['none', 'explicit', 'active'],
        nargs='?',
        const='explicit',
        default='explicit',
        help='include requested extras (default), only -p extras, or all satisfied groups',
    )
    parser.add_argument(
        '-w',
        '--warn',
        choices=['silence', 'suppress', 'fail'],
        help='hide warnings, show them, or show them and exit 1 (defaults to showing them for text only)',
    )

    output = parser.add_mutually_exclusive_group()
    output.add_argument(
        '-o',
        '--output',
        choices=['text', 'ascii', 'json', 'json-tree'],
        default='text',
    )
    output.add_argument(
        '-j',
        '--json',
        action='store_const',
        dest='output',
        const='json',
        help='flat JSON graph',
    )
    output.add_argument(
        '--json-tree',
        action='store_const',
        dest='output',
        const='json-tree',
        help='nested JSON tree',
    )
    parser.add_argument('--encoding', choices=['ascii'], help=argparse.SUPPRESS)

    args = parser.parse_args()
    if args.python:
        _, remaining = interpreter.parse_known_args()
        _run_python(args.python, remaining)

    if args.depth is not None and args.depth < 0:
        parser.error('--depth must be nonnegative')
    try:
        include = _parse_patterns(args.packages or ())
        exclude = _parse_patterns(args.exclude or ())
    except ValueError as exc:
        parser.error(str(exc))
    if include.keys() & exclude.keys():
        parser.error('Cannot include and exclude the same package')
    if args.exclude_dependencies and not exclude:
        parser.error('--exclude-dependencies requires --exclude')

    paths = args.path or _get_paths(user_only=args.user_only, local_only=args.local_only)
    if paths is None:
        distributions = importlib.metadata.distributions()
    else:
        distributions = importlib.metadata.distributions(path=paths)

    warnings: list[str] = []
    environment = read_environment(
        distributions,
        warn=warnings.append,
    )
    graph: Graph = environment.build_graph(requested=include, extras=args.extras)

    as_json = args.output in ('json', 'json-tree')
    warn = args.warn or ('silence' if as_json else 'suppress')
    if warn != 'silence':
        warnings.extend(check_graph(graph))
    if args.reverse:
        graph = reverse_graph(graph)
    if include or exclude:
        graph = filter_graph(
            graph,
            include=include,
            exclude=exclude,
            exclude_dependencies=args.exclude_dependencies,
            warn=warnings.append,
        )
    if warn != 'silence':
        for message in warnings:
            print(
                'Warning: dependency problems found:',
                message,
                '-' * 72,
                '',
                sep='\n',
                file=sys.stderr,
            )

    if args.output == 'json':
        print(json.dumps(render_json(graph, reverse=args.reverse), indent=4))
    else:
        rows = iter_tree(
            graph,
            reverse=args.reverse,
            all_packages=args.all and not as_json,
            max_depth=None if as_json else args.depth,
            active_extras=args.extras == 'active',
            environment=environment if args.extras == 'none' else None,
        )
        if as_json:
            try:
                print(json.dumps(render_json_tree(rows, reverse=args.reverse), indent=4))
            except RecursionError:
                raise SystemExit('Tree too deep for nested JSON. Use --json for the flat graph.') from None
        else:
            for row in rows:
                print(row.as_text(reverse=args.reverse))

    if warnings and warn == 'fail':
        raise SystemExit(1)


if __name__ == '__main__':
    try:
        _main()
        sys.stdout.flush()
    except BrokenPipeError:
        with open(os.devnull, 'w') as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
        raise SystemExit(1) from None
