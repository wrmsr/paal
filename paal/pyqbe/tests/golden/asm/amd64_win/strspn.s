.text
.balign 16
.globl strspn_
strspn_:
	endbr64
	pushq %rsi
	pushq %rdi
	movq %rdx, %rax
	movl $0, %edi
Lbb2:
	movsbl (%rcx), %esi
	cmpl $0, %esi
	jz Lbb10
	movq %rax, %rdx
Lbb4:
	movsbl (%rdx), %r8d
	cmpl $0, %r8d
	jz Lbb7
	cmpl %esi, %r8d
	jz Lbb7
	addq $1, %rdx
	jmp Lbb4
Lbb7:
	cmpl $0, %r8d
	jz Lbb9
	addl $1, %edi
	addq $1, %rcx
	jmp Lbb2
Lbb9:
	movl %edi, %eax
	jmp Lbb11
Lbb10:
	movl %edi, %eax
Lbb11:
	popq %rdi
	popq %rsi
	ret
/* end function strspn_ */

