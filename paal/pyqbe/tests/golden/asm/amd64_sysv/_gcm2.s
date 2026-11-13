.text
.balign 16
gcm_test:
	endbr64
	movl %edi, %ecx
	addl $1, %ecx
	movl $0, %eax
.p2align 4
.Lbb2:
	addl %ecx, %eax
	cmpl $10, %eax
	jl .Lbb2
	imull $2, %eax, %eax
	ret
.type gcm_test, @function
.size gcm_test, .-gcm_test
/* end function gcm_test */

.text
.balign 16
gcm_test2:
	endbr64
	movl $0, %ecx
	movl $1, %edx
	movl $0, %eax
.p2align 4
.Lbb7:
	cmpl $0, %edi
	jz .Lbb10
	movl %eax, %esi
	addl $1, %esi
	cmpl $0, %edx
	cmovnz %esi, %eax
	movl $0, %esi
	cmovnz %esi, %edx
	addl %eax, %ecx
	jmp .Lbb7
.Lbb10:
	ret
.type gcm_test2, @function
.size gcm_test2, .-gcm_test2
/* end function gcm_test2 */

.section .note.GNU-stack,"",@progbits
