.text
.balign 16
test:
	endbr64
	movl $3, %ecx
	movl $2, %esi
.p2align 4
.Lbb1:
	cmpl $10000, %esi
	jz .Lbb7
	addl $2, %ecx
	movl $3, %edi
.p2align 4
.Lbb3:
	movl %edi, %eax
	imull %edi, %eax
	cmpl %ecx, %eax
	jg .Lbb6
	movl %ecx, %eax
	cltd
	idivl %edi
	movl %edx, %eax
	testl %eax, %eax
	jz .Lbb1
	addl $2, %edi
	jmp .Lbb3
.Lbb6:
	addl $1, %esi
	jmp .Lbb1
.Lbb7:
	movl %ecx, a(%rip)
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
