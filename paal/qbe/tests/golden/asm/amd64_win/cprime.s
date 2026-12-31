.text
.balign 16
.globl main
main:
	endbr64
	pushq %rsi
	pushq %rdi
	movl $5, %r8d
	movl $11, %r9d
	movl $12, %ecx
Lbb1:
	cmpl $201, %r8d
	jz Lbb8
	movl %ecx, %eax
	shrl $31, %eax
	addl %ecx, %eax
	andl $4294967294, %eax
	negl %eax
	addl %ecx, %eax
	testl %eax, %eax
	movl $1, %edx
	movl $0, %eax
	mov %eax, %edi
	cmovnz %edx, %edi
	movl $3, %esi
Lbb3:
	cmpl %ecx, %esi
	jge Lbb7
	movl %ecx, %eax
	cltd
	idivl %esi
	testl %edx, %edx
	jz Lbb6
	addl $2, %esi
	jmp Lbb3
Lbb6:
	xorl %edi, %edi
Lbb7:
	leal 1(%r8), %eax
	testl %edi, %edi
	cmovnz %ecx, %r9d
	cmovnz %eax, %r8d
	addl $1, %ecx
	jmp Lbb1
Lbb8:
	cmpl $1229, %r9d
	jnz Lbb10
	xorl %eax, %eax
	jmp Lbb11
Lbb10:
	movl $1, %eax
Lbb11:
	popq %rdi
	popq %rsi
	ret
/* end function main */

