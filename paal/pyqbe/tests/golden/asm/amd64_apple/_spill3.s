.text
.balign 16
_test:
	endbr64
	xorl %edx, %edx
	xorl %ecx, %ecx
	xorl %eax, %eax
.p2align 4
Lbb1:
	movl %ecx, %esi
	movl %eax, %ecx
	addl %esi, %eax
	addl %edx, %ecx
	addl %esi, %edx
	jmp Lbb1
/* end function test */

