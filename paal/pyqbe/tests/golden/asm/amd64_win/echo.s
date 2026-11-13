.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $16, %rsp
	pushq %rsi
	pushq %rdi
	movq $1663398693, -8(%rbp)
	movq %rdx, %rsi
	addq $8, %rsi
	movl %ecx, %edi
	subl $1, %edi
Lbb1:
	cmpl $0, %edi
	jz Lbb4
	cmpl $1, %edi
	movl $32, %ecx
	movl $10, %eax
	mov %eax, %r8d
	cmovnz %ecx, %r8d
	movq (%rsi), %rdx
	subq $32, %rsp
	leaq -8(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	addq $8, %rsi
	subl $1, %edi
	jmp Lbb1
Lbb4:
	movl $0, %eax
	popq %rdi
	popq %rsi
	leave
	ret
/* end function main */

