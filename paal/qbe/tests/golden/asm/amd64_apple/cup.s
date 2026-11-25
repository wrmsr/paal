.text
.balign 16
.globl _test
_test:
	endbr64
	movq $-1988, %rax
.p2align 4
Lbb1:
	addq $1, %rax
	cmpq $1991, %rax
	jl Lbb1
	ret
/* end function test */

