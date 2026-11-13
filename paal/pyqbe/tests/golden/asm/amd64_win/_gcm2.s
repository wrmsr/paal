.text
.balign 16
gcm_test:
	endbr64
	addl $1, %ecx
	movl $0, %eax
Lbb2:
	addl %ecx, %eax
	cmpl $10, %eax
	jl Lbb2
	imull $2, %eax, %eax
	ret
/* end function gcm_test */

.text
.balign 16
gcm_test2:
	endbr64
	pushq %rsi
	pushq %rdi
	movl $0, %edx
	movl $1, %esi
	movl $0, %eax
Lbb7:
	cmpl $0, %ecx
	jz Lbb10
	movl %eax, %edi
	addl $1, %edi
	cmpl $0, %esi
	cmovnz %edi, %eax
	movl $0, %edi
	cmovnz %edi, %esi
	addl %eax, %edx
	jmp Lbb7
Lbb10:
	popq %rdi
	popq %rsi
	ret
/* end function gcm_test2 */

