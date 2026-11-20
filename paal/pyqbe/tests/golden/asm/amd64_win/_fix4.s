.text
.balign 16
test:
	endbr64
	pushq %rsi
	pushq %rdi
	movl $3, %ecx
	movl $2, %esi
Lbb1:
	cmpl $10000, %esi
	jz Lbb7
	addl $2, %ecx
	movl $3, %edi
Lbb3:
	movl %edi, %eax
	imull %edi, %eax
	cmpl %ecx, %eax
	jg Lbb6
	movl %ecx, %eax
	cltd
	idivl %edi
	movl %edx, %eax
	testl %eax, %eax
	jz Lbb1
	addl $2, %edi
	jmp Lbb3
Lbb6:
	addl $1, %esi
	jmp Lbb1
Lbb7:
	movl %ecx, a(%rip)
	popq %rdi
	popq %rsi
	ret
/* end function test */

