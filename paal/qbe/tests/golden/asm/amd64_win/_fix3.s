.text
.balign 16
test:
	endbr64
	pushq %rsi
	pushq %rdi
	movl $100, %ecx
	xorl %eax, %eax
Lbb1:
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
	jnz Lbb1
	popq %rdi
	popq %rsi
	ret
/* end function test */

