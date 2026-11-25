.text
.balign 16
.globl f
f:
	endbr64
	leaq (, %rdi, 8), %rax
	leaq a(%rip), %rcx
	addq %rcx, %rax
	leaq (, %rsi, 4), %rcx
	addq %rcx, %rax
	movl (%rax), %eax
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
