.text
.balign 16
.globl test
test:
	endbr64
	movl $100, %ecx
	xorl %eax, %eax
.p2align 4
.Lbb1:
	addl %ecx, %eax
	subl $1, %ecx
	jnz .Lbb1
	movl %eax, a(%rip)
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
