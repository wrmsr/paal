.text
.balign 16
.globl f
f:
	endbr64
	subq $16, %rsp
	movl $0, 0(%rsp)
	testl %edi, %edi
	leaq 4(%rsp), %rcx
	leaq 0(%rsp), %rax
	cmovz %rcx, %rax
	movl $1, (%rax)
	movl 0(%rsp), %eax
	addq $16, %rsp
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
