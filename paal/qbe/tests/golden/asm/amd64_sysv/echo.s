.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $16, %rsp
	pushq %rbx
	pushq %r12
	movq $1663398693, -8(%rbp)
	leaq 8(%rsi), %rbx
	leal -1(%rdi), %r12d
.p2align 4
.Lbb1:
	testl %r12d, %r12d
	jz .Lbb3
	cmpl $1, %r12d
	movl $32, %ecx
	movl $10, %eax
	mov %eax, %edx
	cmovnz %ecx, %edx
	movq (%rbx), %rsi
	leaq -8(%rbp), %rdi
	xorl %eax, %eax
	callq printf
	addq $8, %rbx
	subl $1, %r12d
	jmp .Lbb1
.Lbb3:
	xorl %eax, %eax
	popq %r12
	popq %rbx
	leave
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
