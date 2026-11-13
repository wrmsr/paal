.text
.balign 16
.globl _ifmv
_ifmv:
	endbr64
	movl %esi, %eax
	addl %edx, %eax
	movl %esi, %ecx
	subl %edx, %ecx
	cmpl $0, %edi
	cmovz %ecx, %eax
	ret
/* end function ifmv */

.text
.balign 16
.globl _hoist1
_hoist1:
	endbr64
	movl $0, %eax
.p2align 4
Lbb4:
	subl $1, %edi
	addl $1, %eax
	cmpl $0, %edi
	jnz Lbb4
	movl %esi, %ecx
	addl %edx, %ecx
	addl %ecx, %eax
	ret
/* end function hoist1 */

.text
.balign 16
.globl _hoist2
_hoist2:
	endbr64
	movl %esi, %ecx
	addl %edx, %ecx
	movl $0, %eax
.p2align 4
Lbb9:
	subl $1, %edi
	addl %ecx, %eax
	cmpl $0, %edi
	jnz Lbb9
	addl %ecx, %eax
	ret
/* end function hoist2 */

