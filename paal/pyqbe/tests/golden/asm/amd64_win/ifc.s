.text
.balign 16
.globl ifc1
ifc1:
	endbr64
	testl %r8d, %r8d
	mov %rdx, %rax
	cmovz %rcx, %rax
	ret
/* end function ifc1 */

.text
.balign 16
.globl ifc2
ifc2:
	endbr64
	cmpl $42, %r8d
	mov %rdx, %rax
	cmovz %rcx, %rax
	ret
/* end function ifc2 */

.text
.balign 16
.globl ifc3
ifc3:
	endbr64
	cmpl $42, %r8d
	mov %rdx, %rax
	cmovbe %rcx, %rax
	ret
/* end function ifc3 */

.text
.balign 16
.globl ifclts
ifclts:
	endbr64
	ucomiss %xmm0, %xmm1
	mov %r9, %rax
	cmovbe %r8, %rax
	ret
/* end function ifclts */

.text
.balign 16
.globl ifcles
ifcles:
	endbr64
	ucomiss %xmm0, %xmm1
	mov %r9, %rax
	cmovb %r8, %rax
	ret
/* end function ifcles */

.text
.balign 16
.globl ifcgts
ifcgts:
	endbr64
	ucomiss %xmm1, %xmm0
	mov %r9, %rax
	cmovbe %r8, %rax
	ret
/* end function ifcgts */

.text
.balign 16
.globl ifcges
ifcges:
	endbr64
	ucomiss %xmm1, %xmm0
	mov %r9, %rax
	cmovb %r8, %rax
	ret
/* end function ifcges */

.text
.balign 16
.globl ifceqs
ifceqs:
	endbr64
	ucomiss %xmm1, %xmm0
	setz %al
	movzbl %al, %eax
	setnp %cl
	movzbl %cl, %ecx
	andl %ecx, %eax
	mov %r9, %rax
	cmovz %r8, %rax
	ret
/* end function ifceqs */

.text
.balign 16
.globl ifcnes
ifcnes:
	endbr64
	ucomiss %xmm1, %xmm0
	setnz %al
	movzbl %al, %eax
	setp %cl
	movzbl %cl, %ecx
	orl %ecx, %eax
	mov %r9, %rax
	cmovz %r8, %rax
	ret
/* end function ifcnes */

.text
.balign 16
.globl ifcos
ifcos:
	endbr64
	ucomiss %xmm1, %xmm0
	mov %r9, %rax
	cmovp %r8, %rax
	ret
/* end function ifcos */

.text
.balign 16
.globl ifcuos
ifcuos:
	endbr64
	ucomiss %xmm1, %xmm0
	mov %r9, %rax
	cmovnp %r8, %rax
	ret
/* end function ifcuos */

