.text
.balign 16
.globl test
test:
	endbr64
	movq $-1988, %rax
.p2align 4
.Lbb1:
	addq $1, %rax
	cmpq $1991, %rax
	jl .Lbb1
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
