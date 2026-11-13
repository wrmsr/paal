.text
.balign 16
.globl f
f:
	endbr64
	imulq $8, %rcx, %rax
	leaq a(%rip), %rcx
	addq %rcx, %rax
	imulq $4, %rdx, %rcx
	addq %rcx, %rax
	movl (%rax), %eax
	ret
/* end function f */

