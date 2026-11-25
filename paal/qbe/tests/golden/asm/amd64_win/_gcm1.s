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
Lbb3:
	subl $1, %ecx
	addl $1, %eax
	testl %ecx, %ecx
	jnz Lbb3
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
Lbb6:
	subl $1, %ecx
	addl %edx, %eax
	testl %ecx, %ecx
	jnz Lbb6
	addl %edx, %eax
	ret
/* end function hoist2 */

