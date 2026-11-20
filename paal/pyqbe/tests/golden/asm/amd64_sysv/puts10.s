.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $24, %rsp
	pushq %rbx
	movb $0, -3(%rbp)
	xorl %ebx, %ebx
.p2align 4
.Lbb1:
	leal 48(%rbx), %eax
	movb %al, -4(%rbp)
	leaq -4(%rbp), %rdi
	callq puts
	addl $1, %ebx
	cmpl $9, %ebx
	jle .Lbb1
	popq %rbx
	leave
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
