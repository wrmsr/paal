.text
.balign 16
.globl sum
sum:
	endbr64
	pushq %rsi
	xorl %eax, %eax
Lbb1:
	testl %edx, %edx
	jle Lbb3
	subl $1, %edx
	movslq %edx, %rsi
	movl (%rcx, %rsi, 4), %esi
	addl %esi, %eax
	jmp Lbb1
Lbb3:
	popq %rsi
	ret
/* end function sum */

