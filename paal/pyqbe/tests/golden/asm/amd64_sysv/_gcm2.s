.text
.balign 16
gcm_test:
	endbr64
	leal 1(%rdi), %ecx
	xorl %eax, %eax
.p2align 4
.Lbb1:
	addl %ecx, %eax
	cmpl $10, %eax
	jl .Lbb1
	imull $2, %eax, %eax
	ret
.type gcm_test, @function
.size gcm_test, .-gcm_test
/* end function gcm_test */

.text
.balign 16
gcm_test2:
	endbr64
	xorl %ecx, %ecx
	movl $1, %edx
	xorl %eax, %eax
.p2align 4
.Lbb4:
	testl %edi, %edi
	jz .Lbb6
	leal 1(%rax), %esi
	testl %edx, %edx
	cmovnz %esi, %eax
	movl $0, %esi
	cmovnz %esi, %edx
	addl %eax, %ecx
	jmp .Lbb4
.Lbb6:
	ret
.type gcm_test2, @function
.size gcm_test2, .-gcm_test2
/* end function gcm_test2 */

.section .note.GNU-stack,"",@progbits
