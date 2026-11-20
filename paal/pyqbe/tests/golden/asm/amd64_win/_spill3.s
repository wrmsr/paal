.text
.balign 16
test:
	endbr64
	pushq %rsi
	xorl %edx, %edx
	xorl %ecx, %ecx
	xorl %eax, %eax
Lbb1:
	movl %ecx, %esi
	movl %eax, %ecx
	addl %esi, %eax
	addl %edx, %ecx
	addl %esi, %edx
	jmp Lbb1
/* end function test */

