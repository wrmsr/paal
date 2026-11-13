.text
.balign 16
.globl test
test:
	endbr64
	movq $-1988, %rax
Lbb2:
	addq $1, %rax
	cmpq $1991, %rax
	jl Lbb2
	ret
/* end function test */

