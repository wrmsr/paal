.text
.balign 16
.globl _test
_test:
	endbr64
	movl $747, %esi
	movl $380, %ecx
.p2align 4
Lbb1:
	movl %esi, %eax
	cltd
	idivl %ecx
	movl %edx, %esi
	testl %esi, %esi
	jz Lbb3
	xchgl %ecx, %esi
	jmp Lbb1
Lbb3:
	movl %ecx, _a(%rip)
	ret
/* end function test */

