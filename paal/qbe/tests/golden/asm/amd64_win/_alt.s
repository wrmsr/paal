.text
.balign 16
test:
	endbr64
	pushq %rsi
	movl $100, %eax
	xorl %edx, %edx
Lbb1:
	negl %edx
	addl $1, %edx
	jnz Lbb4
	movl $10, %ecx
Lbb3:
	movl %ecx, %esi
	subl $1, %ecx
	testl %esi, %esi
	jnz Lbb3
	jmp Lbb1
Lbb4:
	subl $10, %eax
	jnz Lbb1
	popq %rsi
	ret
/* end function test */

