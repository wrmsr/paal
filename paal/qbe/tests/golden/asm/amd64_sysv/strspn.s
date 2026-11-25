.text
.balign 16
.globl strspn_
strspn_:
	endbr64
	xorl %edx, %edx
.p2align 4
.Lbb1:
	movsbl (%rdi), %ecx
	testl %ecx, %ecx
	jz .Lbb9
	movq %rsi, %rax
.p2align 4
.Lbb3:
	movsbl (%rsi), %r8d
	testl %r8d, %r8d
	jz .Lbb6
	cmpl %ecx, %r8d
	jz .Lbb6
	addq $1, %rsi
	jmp .Lbb3
.Lbb6:
	testl %r8d, %r8d
	jz .Lbb8
	addl $1, %edx
	addq $1, %rdi
	movq %rax, %rsi
	jmp .Lbb1
.Lbb8:
	movl %edx, %eax
	jmp .Lbb10
.Lbb9:
	movl %edx, %eax
.Lbb10:
	ret
.type strspn_, @function
.size strspn_, .-strspn_
/* end function strspn_ */

.section .note.GNU-stack,"",@progbits
