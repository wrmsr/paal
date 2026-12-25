.text
.balign 16
.globl strspn_
strspn_:
	endbr64
	xorl %eax, %eax
.p2align 4
.Lbb1:
	movsbl (%rdi), %edx
	testl %edx, %edx
	jz .Lbb8
	movq %rsi, %rcx
.p2align 4
.Lbb3:
	movsbl (%rsi), %r8d
	testl %r8d, %r8d
	jz .Lbb6
	cmpl %edx, %r8d
	jz .Lbb6
	addq $1, %rsi
	jmp .Lbb3
.Lbb6:
	testl %r8d, %r8d
	jz .Lbb8
	addl $1, %eax
	addq $1, %rdi
	movq %rcx, %rsi
	jmp .Lbb1
.Lbb8:
	ret
.type strspn_, @function
.size strspn_, .-strspn_
/* end function strspn_ */

.section .note.GNU-stack,"",@progbits
