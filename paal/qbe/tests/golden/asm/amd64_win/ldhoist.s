.text
.balign 16
.globl f
f:
	endbr64
	xorl %eax, %eax
Lbb1:
	subl $1, %ecx
	testl %ecx, %ecx
	jl Lbb3
	movl (%rdx), %eax
	jmp Lbb1
Lbb3:
	ret
/* end function f */

