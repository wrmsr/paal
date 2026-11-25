.text
.balign 16
.globl test
test:
	endbr64
	movq $-1988, %rax
Lbb1:
	addq $1, %rax
	cmpq $1991, %rax
	jl Lbb1
	ret
/* end function test */

