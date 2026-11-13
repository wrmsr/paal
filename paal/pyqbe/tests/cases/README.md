# The corpus

IL inputs the suite runs through pyqbe: every stage's dump and every target's assembly compared with `../golden`,
and (those not named `_*`) compiled, linked with the C driver embedded in the file and run, the output compared with
the one embedded beside it.

- Everything but the files listed below is qbe's own `test/*.ssa`, as of upstream commit `e786f06` ("rv64: use
  pc-relative addressing for globals") - copied here when pyqbe stopped being tested against a clone of qbe. They
  are under qbe's license (`../../LICENSE`).
- pyqbe's own: `cnew_long.ssa` (the input behind `../../patches/copy-identity-class.patch`).

The format is qbe's `tools/test.sh`'s: an optional first line `# skip <target> ...`; the IL; then an optional
`# >>> driver` ... `# <<<` C program and an optional `# >>> output` ... `# <<<` expected stdout, each line prefixed
`# `. A new case is a new file here and `python -m paal.pyqbe.tests.golden` for its golden outputs.
