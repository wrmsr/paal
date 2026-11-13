.text
.balign 16
.globl sum
sum:
	endbr64
	pushq %rsi
	movl $0, %eax
Lbb2:
	cmpl $0, %edx
	jle Lbb4
	subl $1, %edx
	movslq %edx, %rsi
	movl (%rcx, %rsi, 4), %esi
	addl %esi, %eax
	jmp Lbb2
Lbb4:
	popq %rsi
	ret
/* end function sum */

