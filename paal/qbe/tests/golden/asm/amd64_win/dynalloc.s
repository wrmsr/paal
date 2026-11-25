.text
.balign 16
g:
	endbr64
	ret
/* end function g */

.text
.balign 16
f:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $24, %rsp
	pushq %rsi
	movl %ecx, %esi
	subq $32, %rsp
	callq g
	subq $-32, %rsp
	movq $180388626474, %rax
	movq %rax, -16(%rbp)
	movq $180388626474, %rax
	movq %rax, -8(%rbp)
	movl %esi, %eax
	popq %rsi
	leave
	ret
/* end function f */

.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $8, %rsp
	pushq %rsi
	subq $32, %rsp
	xorl %ecx, %ecx
	callq f
	movl %eax, %esi
	subq $-32, %rsp
	subq $32, %rsp
	xorl %ecx, %ecx
	callq f
	subq $-32, %rsp
	movl %esi, %eax
	popq %rsi
	leave
	ret
/* end function main */

