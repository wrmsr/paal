.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $24, %rsp
	pushq %rsi
	movb $0, -3(%rbp)
	xorl %esi, %esi
Lbb1:
	leal 48(%rsi), %eax
	movb %al, -4(%rbp)
	subq $32, %rsp
	leaq -4(%rbp), %rcx
	callq puts
	subq $-32, %rsp
	addl $1, %esi
	cmpl $9, %esi
	jle Lbb1
	popq %rsi
	leave
	ret
/* end function main */

