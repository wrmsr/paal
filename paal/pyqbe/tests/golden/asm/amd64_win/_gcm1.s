.text
.balign 16
.globl ifmv
ifmv:
	endbr64
	xchgl %edx, %ecx
	movl %ecx, %eax
	addl %r8d, %eax
	subl %r8d, %ecx
	cmpl $0, %edx
	cmovz %ecx, %eax
	ret
/* end function ifmv */

.text
.balign 16
.globl hoist1
hoist1:
	endbr64
	movl $0, %eax
Lbb4:
	subl $1, %ecx
	addl $1, %eax
	cmpl $0, %ecx
	jnz Lbb4
	movl %edx, %ecx
	addl %r8d, %ecx
	addl %ecx, %eax
	ret
/* end function hoist1 */

.text
.balign 16
.globl hoist2
hoist2:
	endbr64
	addl %r8d, %edx
	movl $0, %eax
Lbb9:
	subl $1, %ecx
	addl %edx, %eax
	cmpl $0, %ecx
	jnz Lbb9
	addl %edx, %eax
	ret
/* end function hoist2 */

