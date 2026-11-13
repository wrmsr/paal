.text
.balign 16
_test:
	endbr64
	movl $0, %edx
	movl $0, %ecx
	movl $0, %eax
.p2align 4
Lbb2:
	movl %ecx, %esi
	movl %eax, %ecx
	addl %esi, %eax
	addl %edx, %ecx
	addl %esi, %edx
	jmp Lbb2
/* end function test */

