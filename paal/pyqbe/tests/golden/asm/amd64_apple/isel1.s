.text
.balign 16
.globl _f
_f:
	endbr64
	imulq $8, %rdi, %rax
	leaq _a(%rip), %rcx
	addq %rcx, %rax
	imulq $4, %rsi, %rcx
	addq %rcx, %rax
	movl (%rax), %eax
	ret
/* end function f */

