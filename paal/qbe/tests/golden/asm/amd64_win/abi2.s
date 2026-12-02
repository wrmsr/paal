.text
.balign 16
.globl sum
sum:
	endbr64
	movss (%rcx), %xmm0
	addss 8(%rcx), %xmm0
	ret
/* end function sum */

