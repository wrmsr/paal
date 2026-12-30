.text
.balign 16
.globl ifmv
ifmv:
	endbr64
	xchgl %edx, %ecx
	leal (%rcx, %r8, 1), %eax
	subl %r8d, %ecx
	testl %edx, %edx
	cmovz %ecx, %eax
	ret
/* end function ifmv */

.text
.balign 16
.globl hoist1
hoist1:
	endbr64
	xorl %eax, %eax
Lbb2:
	subl $1, %ecx
	addl $1, %eax
	testl %ecx, %ecx
	jnz Lbb2
	leal (%rdx, %r8, 1), %ecx
	addl %ecx, %eax
	ret
/* end function hoist1 */

.text
.balign 16
.globl hoist2
hoist2:
	endbr64
	addl %r8d, %edx
	xorl %eax, %eax
Lbb5:
	subl $1, %ecx
	addl %edx, %eax
	testl %ecx, %ecx
	jnz Lbb5
	addl %edx, %eax
	ret
/* end function hoist2 */

