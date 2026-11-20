.text
.balign 16
.globl test
test:
	endbr64
	pushq %rsi
	movl $747, %esi
	movl $380, %ecx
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
	popq %rsi
	ret
/* end function test */

