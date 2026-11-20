.text
.balign 16
.globl test
test:
	endbr64
	pushq %rsi
	movl $747, %esi
	movl $380, %ecx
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
	movl %ecx, a(%rip)
	popq %rsi
	ret
/* end function test */

