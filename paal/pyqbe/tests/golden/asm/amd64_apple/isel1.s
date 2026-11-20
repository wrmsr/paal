.text
.balign 16
.globl _f
_f:
	endbr64
	leaq (, %rdi, 8), %rax
	leaq _a(%rip), %rcx
	addq %rcx, %rax
	leaq (, %rsi, 4), %rcx
	addq %rcx, %rax
	movl (%rax), %eax
	ret
/* end function f */

