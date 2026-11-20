.text
.balign 16
gcm_test:
	endbr64
	addl $1, %ecx
	xorl %eax, %eax
Lbb1:
	addl %ecx, %eax
	cmpl $10, %eax
	jl Lbb1
	imull $2, %eax, %eax
	ret
/* end function gcm_test */

.text
.balign 16
gcm_test2:
	endbr64
	pushq %rsi
	pushq %rdi
	xorl %edx, %edx
	movl $1, %esi
	xorl %eax, %eax
Lbb4:
	testl %ecx, %ecx
	jz Lbb6
	leal 1(%rax), %edi
	testl %esi, %esi
	cmovnz %edi, %eax
	movl $0, %edi
	cmovnz %edi, %esi
	addl %eax, %edx
	jmp Lbb4
Lbb6:
	popq %rdi
	popq %rsi
	ret
/* end function gcm_test2 */

