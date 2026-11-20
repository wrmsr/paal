.text
.balign 16
g:
	endbr64
	ret
.type g, @function
.size g, .-g
/* end function g */

.text
.balign 16
f:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $24, %rsp
	pushq %rbx
	movl %edi, %ebx
	callq g
	movq $180388626474, %rax
	movq %rax, -16(%rbp)
	movq $180388626474, %rax
	movq %rax, -8(%rbp)
	movl %ebx, %eax
	popq %rbx
	leave
	ret
.type f, @function
.size f, .-f
/* end function f */

.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $8, %rsp
	pushq %rbx
	xorl %edi, %edi
	callq f
	movl %eax, %ebx
	xorl %edi, %edi
	callq f
	movl %ebx, %eax
	popq %rbx
	leave
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
