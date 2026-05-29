# This Makefile is used only for project task helpers like 'check' - it isn't relied upon for 'really' building the
# project.

SHELL:=/bin/bash

PYTHON:=./python
SRCS:=paal


all:


##


.PHONY: venv
venv:


##


.PHONY: fix
fix: fix-ruff

RUFF_FIX_CODES:=\
	COM812 \
	I001 \
	UP037 \

.PHONY: fix-ruff
fix-ruff: venv
	${PYTHON} -m ruff check --select "$(shell printf '%s' '$(strip $(RUFF_FIX_CODES))' | tr ' ' ',')" --fix ${SRCS}


##


.PHONY: check
check: flake8 ruff mypy

.PHONY: flake8
flake8: venv
	${PYTHON} -m flake8 ${SRCS}

.PHONY: ruff
ruff: venv
	${PYTHON} -m ruff check ${SRCS}

.PHONY: mypy
mypy: venv
	${PYTHON} -m mypy ${SRCS}


##


.PHONY: test
test: venv
	${PYTHON} -m pytest -svv ${SRCS}
