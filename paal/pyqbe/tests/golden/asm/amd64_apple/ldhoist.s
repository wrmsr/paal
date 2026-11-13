.text
.balign 16
.globl _f
_f:
	endbr64
	movl $0, %eax
.p2align 4
Lbb2:
	subl $1, %edi
	cmpl $0, %edi
	jl Lbb4
	movl (%rsi), %eax
	jmp Lbb2
Lbb4:
	ret
/* end function f */

