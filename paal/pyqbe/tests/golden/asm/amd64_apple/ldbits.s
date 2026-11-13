.text
.balign 16
.globl _tests
_tests:
	endbr64
	movl $1, _a(%rip)
	movl $2, _a(%rip)
	movl $3, _a(%rip)
	movl $0, _a(%rip)
	ret
/* end function tests */

