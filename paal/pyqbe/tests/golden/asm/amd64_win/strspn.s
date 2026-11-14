.text
.balign 16
.globl strspn_
strspn_:
	endbr64
	pushq %rsi
	pushq %rdi
	movl $0, %edi
Lbb2:
	movsbl (%rcx), %esi
	cmpl $0, %esi
	jz Lbb11
	movq %rdx, %rax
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
	jz Lbb10
	addl $1, %edi
	addq $1, %rcx
	movq %rax, %rdx
	jmp Lbb2
Lbb10:
	movl %edi, %eax
	jmp Lbb12
Lbb11:
	movl %edi, %eax
Lbb12:
	popq %rdi
	popq %rsi
	ret
/* end function strspn_ */

