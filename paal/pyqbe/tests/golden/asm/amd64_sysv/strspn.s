.text
.balign 16
.globl strspn_
strspn_:
	endbr64
	movl $0, %edx
.p2align 4
.Lbb2:
	movsbl (%rdi), %ecx
	cmpl $0, %ecx
	jz .Lbb11
	movq %rsi, %rax
.p2align 4
.Lbb4:
	movsbl (%rsi), %r8d
	cmpl $0, %r8d
	jz .Lbb7
	cmpl %ecx, %r8d
	jz .Lbb7
	addq $1, %rsi
	jmp .Lbb4
.Lbb7:
	cmpl $0, %r8d
	jz .Lbb10
	addl $1, %edx
	addq $1, %rdi
	movq %rax, %rsi
	jmp .Lbb2
.Lbb10:
	movl %edx, %eax
	jmp .Lbb12
.Lbb11:
	movl %edx, %eax
.Lbb12:
	ret
.type strspn_, @function
.size strspn_, .-strspn_
/* end function strspn_ */

.section .note.GNU-stack,"",@progbits
