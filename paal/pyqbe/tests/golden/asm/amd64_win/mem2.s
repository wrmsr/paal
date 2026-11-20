.text
.balign 16
func:
	endbr64
	subq $16, %rsp
	movl $1, 0(%rsp)
	movl 0(%rsp), %eax
	movl %eax, 4(%rsp)
	movl $2, 0(%rsp)
	movq 0(%rsp), %rax
	addq $16, %rsp
	ret
/* end function func */

.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $16, %rsp
	subq $32, %rsp
	callq func
	movq %rax, -8(%rbp)
	subq $-32, %rsp
	movl -4(%rbp), %eax
	cmpl $1, %eax
	jz Lbb3
	subq $32, %rsp
	callq abort
	subq $-32, %rsp
Lbb3:
	xorl %eax, %eax
	leave
	ret
/* end function main */

