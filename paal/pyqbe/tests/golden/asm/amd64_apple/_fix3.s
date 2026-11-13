.text
.balign 16
_test:
	endbr64
	movl $100, %ecx
	movl $0, %eax
.p2align 4
Lbb2:
	cmpl $10, %ecx
	setle %dil
	movzbl %dil, %edi
	movl %eax, %esi
	addl %ecx, %eax
	movl %ecx, %edx
	subl $1, %edx
	subl %ecx, %esi
	cmpl $0, %edi
	cmovz %esi, %eax
	cmovnz %edx, %ecx
	subl $1, %ecx
	jnz Lbb2
	ret
/* end function test */

