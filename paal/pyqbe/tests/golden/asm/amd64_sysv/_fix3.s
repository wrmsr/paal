.text
.balign 16
test:
	endbr64
	movl $100, %ecx
	xorl %eax, %eax
.p2align 4
.Lbb1:
	cmpl $10, %ecx
	setle %dil
	movzbl %dil, %edi
	movl %eax, %esi
	addl %ecx, %eax
	leal -1(%rcx), %edx
	subl %ecx, %esi
	testl %edi, %edi
	cmovz %esi, %eax
	cmovnz %edx, %ecx
	subl $1, %ecx
	jnz .Lbb1
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
