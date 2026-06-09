# This Makefile is used only for project task helpers like 'check' - it isn't relied upon for 'really' building the
# project.

SHELL:=/bin/bash

PYTHON:=.venv/bin/python

SRCS:=\
	paal \
	pyasm \
	pyops \
	pyqbe \
	pyssa \


all:


##


#.PHONY: clean
#clean:
#	-rm -rf build
#	-rm *.so
#	-find ${PKG} -name '*.so' -delete


##


.PHONY: venv
venv:


##


.PHONY: dep-refresh
dep-refresh: venv
	${PYTHON} -mpip install -r requirements-dev.txt


##


.PHONY: build
build: venv
	${PYTHON} setup.py build_ext --inplace

.PHONY: gen-opinfo
gen-opinfo: venv
	${PYTHON} -m paal.opinfo._gen


##


.PHONY: fix
fix: fix-docstrings fix-ruff

.PHONY: check
check: flake8 ruff mypy

.PHONY: fix-docstrings
fix-docstrings: venv
	${PYTHON} \
		-m omdev.py.tools.fixdocstrings \
		-j- \
		-X '(?m)^# @omlish-generated$$' \
		-X '(?m)^# @omlish-no-fixdocstrings$$' \
		-W \
		${SRCS}

.PHONY: flake8
flake8: venv
	${PYTHON} -m flake8 ${SRCS}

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


##


.PHONY: test-all
test-all: test-paal test-pyqbe test-pyssa

PYTEST_OPTS:=\
	-svvv \

.PHONY: test-paal
test-paal: venv
	${PYTHON} -m pytest ${PYTEST_OPTS} paal

.PHONY: test-pyasm
test-pyasm: venv
	${PYTHON} -m pytest ${PYTEST_OPTS} pyasm

.PHONY: test-pyqbe
test-pyqbe: venv
	${PYTHON} -m pytest ${PYTEST_OPTS} pyqbe

.PHONY: test-pyssa
test-pyssa: venv
	${PYTHON} -m pytest ${PYTEST_OPTS} pyssa
