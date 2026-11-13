.text
.balign 16
.globl sum
sum:
	endbr64
	movss (%rcx), %xmm0
	movss 8(%rcx), %xmm1
	addss %xmm1, %xmm0
	ret
/* end function sum */

