# This Makefile is used only for project task helpers like 'check' - it isn't relied upon for 'really' building the
# project.

SHELL:=/bin/bash

PYTHON_VERSION:=3.15.3

SRCS:=\
	paal \


all:

.PHONY: dr
dr: dep-refresh

.PHONY: cbb
cbb: clean-build build

.PHONY: fgc
fgc: fix gen check


### Bootstrap

BOOTSTRAP_PYTHON?=$$( \
	p="$$HOME/.pyenv/versions/${PYTHON_VERSION}t/bin/python" ; \
	\
	if [ -f "$$p" ] && [ -x "$$p" ] ; then \
		printf '%s\n' "$$p" ; \
	else \
		uv python find "${PYTHON_VERSION}t" ; \
	fi \
)


### Venv

PYTHON:=.venv/bin/python

ABS_PYTHON:=$$(${PYTHON} -c 'import sys; print(sys.executable)')

.PHONY: venv
venv:
	@if [ ! -d .venv ] ; then \
		set -e ; \
		\
		BOOTSTRAP="${BOOTSTRAP_PYTHON}" ; \
		if [ ! -f "$$BOOTSTRAP" ] || [ ! -x "$$BOOTSTRAP" ] ; then \
			printf 'Invalid bootstrap Python for %s: "%s"\n' "${PYTHON_VERSION}t" "$$BOOTSTRAP" >&2 ; \
			exit 1 ; \
		fi ; \
		\
		"$$BOOTSTRAP" -m venv .venv ; \
		\
		${MAKE} dep-refresh ; \
		\
		${PYTHON} -m omcore.diag._pycharm.runhack install -e || true ; \
	fi


### Deps

.PHONY: dep-refresh
dep-refresh: venv
	${PYTHON} -m pip install $$(grep '^uv==' requirements-dev.txt) && \
	${PYTHON} -m uv pip install -r requirements-dev.txt

.PHONY: dep-updates
dep-updates: venv
	${PYTHON} -m pip list --outdated

.PHONY: dep-freeze
dep-freeze: venv
	${PYTHON} -m pip freeze > requirements-frz.txt

.PHONY: dep-tree
dep-tree: venv
	${PYTHON} -m paal.tools.pipdeptree


### Build

.PHONY: clean-build
clean-build:
	rm -rf \
		paal/*.so \
		\
		build \
		cmake-build \
		target \
		\
		|| true

.PHONY: build
build: venv
	${PYTHON} setup.py build_ext --inplace

.PHONY: cmake-build
cmake-build:
	rm -rf cmake-build || true ; \
	\
	cmake -B cmake-build -S . && \
	cmake --build cmake-build -j


### Fix & Check

.PHONY: fix
fix: fix-docstrings fix-ruff

.PHONY: check
check: flake8 ruff mypy precheck

.PHONY: fix-docstrings
fix-docstrings: venv
	${PYTHON} \
		-m paal.tools.fixdocstrings \
		-j- \
		-X '(?m)^# @paal-generated$$' \
		-X '(?m)^# @paal-no-fixdocstrings$$' \
		-W \
		${SRCS}

.PHONY: flake8
flake8: venv
	${PYTHON} -m flake8 -j 4 ${SRCS}

RUFF_FIX_CODES:=\
	COM812 \
	F401 \
	I001 \
	Q000 \
	W291 \
	W292 \
	W293 \

.PHONY: fix-ruff
fix-ruff: venv
	${PYTHON} -m ruff check --select "$(shell printf '%s' '$(strip $(RUFF_FIX_CODES))' | tr ' ' ',')" --fix ${SRCS}

.PHONY: ruff
ruff: venv
	${PYTHON} -m ruff check ${SRCS}

.PHONY: ruff-stats
ruff-stats: venv
	${PYTHON} -m ruff check --statistics ${SRCS}

.PHONY: mypy
mypy: venv
	${PYTHON} -m mypy ${SRCS}

.PHONY: precheck
precheck: venv
	${PYTHON} -m paal.tools.precheck check paal

CLANG_TIDY?=clang-tidy
CLANG_TIDY_OPTS?=

.PHONY: clang-tidy
clang-tidy: venv
	${PYTHON} -m paal.tools.clangtidy \
		--clang-tidy "${CLANG_TIDY}" \
		--header-filter 'paal/_rt/' \
		${CLANG_TIDY_OPTS} \
		paal/_rt/*.c \
		-- \
		-std=gnu11 \
		-Ipaal/_rt \
		-Wall \
		-Wextra \
		-Wno-unused-parameter


### Gen

.PHONY: gen
gen: gen-rt-registry gen-dataclasses gen-hir-matchers gen-manifests gen-gitattributes

.PHONY: gen-rt-registry
gen-rt-registry: venv
	${PYTHON} -m paal.tools.rt.gen

.PHONY: gen-dataclasses
gen-dataclasses: venv
	${PYTHON} -m paal.utils.dataclasses.cli gen ${SRCS}

.PHONY: gen-hir-matchers
gen-hir-matchers: venv
	${PYTHON} -m paal.hir.matching.cli gen paal/hir

.PHONY: gen-manifests
gen-manifests: venv
	${PYTHON} -m paal.utils.manifests.cli gen ${SRCS}

.PHONY: gen-gitattributes
gen-gitattributes: venv
	${PYTHON} -m paal.tools.gitgenerated ${SRCS}

.PHONY: update-generated
update-generated: gen-gitattributes

.PHONY: gen-opinfo
gen-opinfo: venv
	${PYTHON} -m paal.opinfo._gen


### Test

.PHONY: test
test: test-paal

PYTEST_OPTS:=\
	-svvv \

.PHONY: test-paal
test-paal: venv
	${PYTHON} -m pytest ${PYTEST_OPTS} paal

# parallel (pytest-xdist) and without the large, slow qbe/asm suites (see paal/conftest.py for the switches)
.PHONY: test-fast
test-fast: venv
	${PYTHON} -m pytest -n auto --skip-backends paal

# everything, parallel
.PHONY: test-par
test-par: venv
	${PYTHON} -m pytest -n auto paal


### CI


CI_TESTS:=\
    paal/hir/tests/test_escape.py::test_escape_analysis_build_tuple \
    paal/hir/tests/test_lifetime.py::test_hir_mid_pass_abort_releases_all_blocks_with_gc_disabled \
    paal/hir/tests/test_refcounts.py::test_borrowed_dup_cold_deopt_materializes_owned_ref \
    paal/llpy/tests/test_llpy.py::test_emit_inline_compiles_for_the_types_the_site_says \
    paal/qbe/tests/test_lifetime.py::test_driver_releases_blocks_with_gc_disabled \
    paal/tests/test_clean.py::test_import_paal_spawns_no_background_threads \
    paal/tests/test_pin.py \

CI_IMAGE:=$$(docker build -q -f docker/ci/Dockerfile .)

.PHONY: ci-build
ci-build:
	docker build -f docker/ci/Dockerfile .

.PHONY: _ci-build
_ci-build:
	bash --login -c 'BOOTSTRAP_PYTHON="$$PYTHON" make venv'

.PHONY: ci-bash
ci-bash: ci-build
	docker run ${CI_DOCKER_OPTS} -it ${CI_IMAGE} bash

.PHONY: ci
ci: ci-build
	docker run ${CI_DOCKER_OPTS} -t --rm ${CI_IMAGE} bash --login -c 'BOOTSTRAP_PYTHON="$$PYTHON" make _ci'

.PHONY: _ci
_ci: check build _ci-test

.PHONY: _ci-test
_ci-test:
	if [ ! -z "${PYTEST_JUNIT_XML_PATH}" ] && [ -f "${PYTEST_JUNIT_XML_PATH}" ] ; then \
		rm "${PYTEST_JUNIT_XML_PATH}" ; \
	fi ; \
	\
	${PYTHON} -m pytest \
		-q \
		-n 2 \
		--junitxml="${PYTEST_JUNIT_XML_PATH}" \
		${CI_TESTS}

CI_BASE_IMAGE:=ubuntu:24.04

.PHONY: ci-base-image-sha
ci-base-image-sha:
	docker buildx imagetools inspect --format '{{.Manifest.Digest}}' ${CI_BASE_IMAGE}


### Package

MACOSX_DEPLOYMENT_TARGET=26.0
BUNDLE_VAULT?=1
BUNDLE_WORKERS?=0

.PHONY: bundle-vault
bundle-vault: venv
	${PYTHON} -m paal.hir.vault bundle --workers ${BUNDLE_WORKERS}

.PHONY: package
package: venv
	if [ "$$(uname -s)" = Darwin ] ; then \
		MACOSX_DEPLOYMENT_TARGET=${MACOSX_DEPLOYMENT_TARGET} \
		_PYTHON_HOST_PLATFORM=macosx-${MACOSX_DEPLOYMENT_TARGET}-arm64 \
		${PYTHON} -m build ; \
	else \
		${PYTHON} -m build ; \
	fi
	if [ "${BUNDLE_VAULT}" = "1" ] ; then \
		set -euo pipefail ; \
		REV="$$(git rev-parse --verify HEAD)" ; \
		DIRTY="$$(git status --porcelain --untracked-files=normal)" ; \
		if [ -n "$$DIRTY" ] ; then \
			REV="$$REV-dirty" ; \
		fi ; \
		${PYTHON} -m paal.tools.stampdist -d dist "paal.__about__:__revision__=$$REV" ; \
		for WHL in dist/paal-*.whl ; do \
			[ -f "$$WHL" ] || continue ; \
			D=$$(mktemp -d) ; \
			trap 'rm -rf "$$D"' EXIT ; \
			${PYTHON} -m venv "$$D/venv" ; \
			"$$D/venv/bin/python" -m pip install --no-deps --no-cache-dir "$$WHL" ; \
			(cd "$$D" && "$$D/venv/bin/python" -m paal.hir.vault bundle --workers ${BUNDLE_WORKERS} --into-wheel "$(abspath .)/$$WHL") ; \
			rm -rf "$$D" ; \
			trap - EXIT ; \
		done ; \
	fi

.PHONY: package-autoload
package-autoload: venv
	_PYTHON=${ABS_PYTHON} && \
	(cd paal_autoload && "$$_PYTHON" -m build) && \
	mkdir -p dist && \
	cp paal_autoload/dist/* dist/


### Docker Wheel

DOCKER_WHEEL_DOCKERFILE:=docker/wheel/Dockerfile
DOCKER_WHEEL_DIST:=dist
DOCKER_WHEEL_REPO_ROOT:=$(abspath .)

DOCKER_WHEEL_ARCHS?=\
	amd64 \
	arm64 \

DOCKER_WHEEL_PYTHON?=cp315-cp315t

.PHONY: docker-pull-wheel-builder
docker-pull-wheel-builder:
	grep -e '^FROM quay\.io' ${DOCKER_WHEEL_DOCKERFILE} | cut -d ' ' -f 2 | xargs -n1 docker pull

.PHONY: docker-build-wheels
docker-build-wheels: venv docker-pull-wheel-builder
	${PYTHON} -m paal.tools.doall \
		-E DOCKER_WHEEL_ARCH="${DOCKER_WHEEL_ARCHS}" \
		${MAKE} _docker-build-wheel

DOCKER_BUILD_WHEEL_FILES:=\
	MANIFEST.in \
	paal \
	pyproject.toml \
	setup.py \

.PHONY: _docker-build-wheel
_docker-build-wheel:
	set -e ; \
	\
	: "$${DOCKER_WHEEL_ARCH:?DOCKER_WHEEL_ARCH must be set}" ; \
	REV="$$(git rev-parse --verify HEAD)" ; \
	DIRTY="$$(git status --porcelain --untracked-files=normal)" ; \
	if [ -n "$$DIRTY" ] ; then \
		REV="$$REV-dirty" ; \
	fi ; \
	\
	tar -chzf - \
		$(if $(filter Darwin,$(shell uname -s)),--no-mac-metadata) \
		--exclude './build' --exclude './dist' \
		--exclude '.git' --exclude '__pycache__' \
		--exclude 'paal/hir/vault/bundled' \
		${DOCKER_BUILD_WHEEL_FILES} \
		-C "$(DOCKER_WHEEL_REPO_ROOT)" docker/wheel/Dockerfile \
	\
	| docker buildx build \
		--platform "linux/$$DOCKER_WHEEL_ARCH" \
		--file docker/wheel/Dockerfile \
		--build-arg "PY=$(DOCKER_WHEEL_PYTHON)" \
		--build-arg "PAAL_REVISION=$$REV" \
		--build-arg "BUNDLE_VAULT=$(BUNDLE_VAULT)" \
		--build-arg "BUNDLE_WORKERS=$(BUNDLE_WORKERS)" \
		--target dist \
		--output "type=local,dest=$(DOCKER_WHEEL_DIST)/" \
		-


### Dist

.PHONY: dist
dist: clean-dist package package-autoload docker-build-wheels stamp-dist

.PHONY: clean-dist
clean-dist:
	rm -rf \
		dist \
		paal_autoload/dist \
		\
		|| true

.PHONY: stamp-dist
stamp-dist: venv
	set -euo pipefail ; \
	\
	REV="$$(git rev-parse --verify HEAD)" ; \
	DIRTY="$$(git status --porcelain --untracked-files=normal)" ; \
	if [ -n "$$DIRTY" ] ; then \
		REV="$$REV-dirty" ; \
	fi ; \
	\
	${PYTHON} -m paal.tools.stampdist \
		-d dist \
		"paal.__about__:__revision__=$$REV"

# FIXME: convert to a .py obviously lol

define _TEST_INSTALL_CHECK_IMPORT
import sys
import paal
import paal.__about__ as ab

assert not sys._is_gil_enabled()
assert ab.__revision__ and ab.__revision__ != chr(36) + 'REV', ab.__revision__
print(f'{sys.argv[1]} ok:', ab.__version__, ab.__revision__)
endef

define _TEST_INSTALL_CHECK_PREPACK
import time
import paal
import paal.runtime as rt

assert paal.is_installed_release()
paal.install(threshold=2)

eng = rt._RUNTIME._engine
lp = eng.last_preload
lfr = dict(eng.stats.load_failure_reasons)

assert (
    rt._RUNTIME.self_accel_mode == 'prepack' and
    eng.config.read_only and
    eng.config.use_reloc_worker and
    eng.config.effective_lazy_compiler and
    not eng.self_enqueue
)
assert (
    lp.get('compiler_deferred') == 1 and
    lp['vault_bootstrapped'] > 0 and
    lp['stubs_from_cache'] == 1 and
    not lfr
), (lp, lfr)

def f(n):
    return sum(i * 3 + 1 for i in range(n))

exp = sum(i * 3 + 1 for i in range(40))
for _ in range(30):
    f(40)

dl = time.monotonic() + 60.0
while not rt._RUNTIME.is_idle() and time.monotonic() < dl:
    time.sleep(0.01)

assert (
    rt._RUNTIME.is_idle() and
    not eng.errors and
    not eng.self_enqueue and
    f(40) == exp
)

paal.shutdown()
print('wheel default prepack ok:', lp)
endef

define _TEST_INSTALL_CHECK_PREPACK_NO_PYC
import paal
import paal.runtime as rt

assert paal.is_installed_release()
paal.install(threshold=2)

eng = rt._RUNTIME._engine
lp = eng.last_preload
lfr = dict(eng.stats.load_failure_reasons)

assert (
    lp.get('compiler_deferred') == 1 and
    lp['vault_bootstrapped'] > 0 and
    lp['stubs_from_cache'] == 1 and
    not lfr
), (lp, lfr)

paal.shutdown()
print('wheel no-pyc default prepack ok:', lp)
endef

.PHONY: test-install
test-install: export _TEST_INSTALL_CHECK_IMPORT := $(value _TEST_INSTALL_CHECK_IMPORT)
test-install: export _TEST_INSTALL_CHECK_PREPACK := $(value _TEST_INSTALL_CHECK_PREPACK)
test-install: export _TEST_INSTALL_CHECK_PREPACK_NO_PYC := $(value _TEST_INSTALL_CHECK_PREPACK_NO_PYC)
test-install: venv
	set -euo pipefail ; \
	DIST_ABS="$(abspath dist)" ; \
	for MODE in sdist wheel ; do \
		D=$$(mktemp -d) ; \
		trap 'rm -rf "$$D"' EXIT ; \
		echo "$$MODE: $$D" ; \
		${PYTHON} -m venv "$$D/venv" ; \
		if [ "$$MODE" = sdist ] ; then \
			find "$$DIST_ABS" -maxdepth 1 -name '*.tar.gz' -print0 | xargs -0 "$$D/venv/bin/python3" -m pip install --no-cache-dir ; \
		else \
			PKGS="paal" ; \
			if compgen -G "$$DIST_ABS/paal_autoload-*.whl" > /dev/null ; then \
				PKGS="$$PKGS paal-autoload" ; \
			fi ; \
			"$$D/venv/bin/python3" -m pip install --no-cache-dir --no-index --find-links "$$DIST_ABS" --only-binary=:all: $$PKGS ; \
		fi ; \
		(cd "$$D" && PAAL_CONFIG=false "$$D/venv/bin/python3" -c "$$_TEST_INSTALL_CHECK_IMPORT" "$$MODE") ; \
		if [ "$$MODE" = wheel ] && [ "${BUNDLE_VAULT}" = "1" ] ; then \
			(cd "$$D" && PAAL_CONFIG=false "$$D/venv/bin/python3" -c "$$_TEST_INSTALL_CHECK_PREPACK") ; \
			find "$$D/venv" -name '__pycache__' -type d -exec rm -rf {} + ; \
			(cd "$$D" && PAAL_CONFIG=false "$$D/venv/bin/python3" -B -c "$$_TEST_INSTALL_CHECK_PREPACK_NO_PYC") ; \
		fi ; \
		rm -rf "$$D" ; \
		trap - EXIT ; \
	done


### Publish

LOCAL_VERSION:=$$(${PYTHON} -c 'from paal import __about__; print(__about__.__version__)')
PYPI_VERSION:=$$(${PYTHON} -m paal.tools.pip lookup-latest-version paal)

.PHONY: versions
versions: venv
	echo "PyPI version: ${PYPI_VERSION}"
	echo "Local version: ${LOCAL_VERSION}"

.PHONY: publish
publish: dist test-install
	ls -al dist/*

	if [[ $$(git status --porcelain=v1 2>/dev/null) ]] ; then \
		echo 'Uncommitted changes' ; \
		exit 1 ; \
	fi

	${MAKE} versions
	read -p "Press enter to publish"

	find dist -maxdepth 1 -type f -print0 | xargs -n1 -P4 -0 uv run twine upload

	${MAKE} _post-publish

.PHONY: _post-publish
_post-publish:
	${PYTHON} -m paal.tools.bumpversion -w paal/__about__.py pyproject.toml paal_autoload/pyproject.toml
	${MAKE} gen
