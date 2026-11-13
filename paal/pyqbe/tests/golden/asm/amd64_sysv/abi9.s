.text
.balign 16
.globl f
f:
	endbr64
	subq $16, %rsp
	movq %rdi, %rax
	movq $77, 0(%rsp)
	movq 0(%rsp), %rcx
	movq %rcx, 0(%rax)
	movq 8(%rsp), %rcx
	movq %rcx, 8(%rax)
	movq 16(%rsp), %rcx
	movq %rcx, 16(%rax)
	movq 24(%rsp), %rcx
	movq %rcx, 24(%rax)
	addq $16, %rsp
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
