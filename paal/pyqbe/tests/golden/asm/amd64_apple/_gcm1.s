.text
.balign 16
.globl _ifmv
_ifmv:
	endbr64
	leal (%rsi, %rdx, 1), %eax
	movl %esi, %ecx
	subl %edx, %ecx
	testl %edi, %edi
	cmovz %ecx, %eax
	ret
/* end function ifmv */

.text
.balign 16
.globl _hoist1
_hoist1:
	endbr64
	xorl %eax, %eax
.p2align 4
Lbb3:
	subl $1, %edi
	addl $1, %eax
	testl %edi, %edi
	jnz Lbb3
	leal (%rsi, %rdx, 1), %ecx
	addl %ecx, %eax
	ret
/* end function hoist1 */

.text
.balign 16
.globl _hoist2
_hoist2:
	endbr64
	leal (%rsi, %rdx, 1), %ecx
	xorl %eax, %eax
.p2align 4
Lbb6:
	subl $1, %edi
	addl %ecx, %eax
	testl %edi, %edi
	jnz Lbb6
	addl %ecx, %eax
	ret
/* end function hoist2 */

