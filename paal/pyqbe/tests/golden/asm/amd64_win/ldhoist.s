.text
.balign 16
.globl f
f:
	endbr64
	movl $0, %eax
Lbb2:
	subl $1, %ecx
	cmpl $0, %ecx
	jl Lbb4
	movl (%rdx), %eax
	jmp Lbb2
Lbb4:
	ret
/* end function f */

