.text
.balign 16
.globl _test
_test:
	endbr64
	movl $747, %esi
	movl $380, %ecx
.p2align 4
Lbb1:
	testl %ecx, %ecx
	jz Lbb3
	movl %esi, %eax
	cltd
	idivl %ecx
	movl %edx, %esi
	xchgl %ecx, %esi
	jmp Lbb1
Lbb3:
	movl %esi, %ecx
	movl %ecx, %eax
	ret
/* end function test */

