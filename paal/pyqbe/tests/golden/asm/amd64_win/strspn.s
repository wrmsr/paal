.text
.balign 16
.globl strspn_
strspn_:
	endbr64
	pushq %rsi
	pushq %rdi
	xorl %edi, %edi
Lbb1:
	movsbl (%rcx), %esi
	testl %esi, %esi
	jz Lbb9
	movq %rdx, %rax
Lbb3:
	movsbl (%rdx), %r8d
	testl %r8d, %r8d
	jz Lbb6
	cmpl %esi, %r8d
	jz Lbb6
	addq $1, %rdx
	jmp Lbb3
Lbb6:
	testl %r8d, %r8d
	jz Lbb8
	addl $1, %edi
	addq $1, %rcx
	movq %rax, %rdx
	jmp Lbb1
Lbb8:
	movl %edi, %eax
	jmp Lbb10
Lbb9:
	movl %edi, %eax
Lbb10:
	popq %rdi
	popq %rsi
	ret
/* end function strspn_ */

