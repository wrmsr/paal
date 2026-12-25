.text
.balign 16
.globl strspn_
strspn_:
	endbr64
	pushq %rsi
	pushq %rdi
	xorl %eax, %eax
Lbb1:
	movsbl (%rcx), %edi
	testl %edi, %edi
	jz Lbb8
	movq %rdx, %rsi
Lbb3:
	movsbl (%rdx), %r8d
	testl %r8d, %r8d
	jz Lbb6
	cmpl %edi, %r8d
	jz Lbb6
	addq $1, %rdx
	jmp Lbb3
Lbb6:
	testl %r8d, %r8d
	jz Lbb8
	addl $1, %eax
	addq $1, %rcx
	movq %rsi, %rdx
	jmp Lbb1
Lbb8:
	popq %rdi
	popq %rsi
	ret
/* end function strspn_ */

