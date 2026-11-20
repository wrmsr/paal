.text
.balign 16
.globl f
f:
	endbr64
	leaq (, %rcx, 8), %rax
	leaq a(%rip), %rcx
	addq %rcx, %rax
	leaq (, %rdx, 4), %rcx
	addq %rcx, %rax
	movl (%rax), %eax
	ret
/* end function f */

