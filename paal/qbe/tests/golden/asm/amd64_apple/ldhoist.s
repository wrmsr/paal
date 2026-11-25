.text
.balign 16
.globl _f
_f:
	endbr64
	xorl %eax, %eax
.p2align 4
Lbb1:
	subl $1, %edi
	testl %edi, %edi
	jl Lbb3
	movl (%rsi), %eax
	jmp Lbb1
Lbb3:
	ret
/* end function f */

