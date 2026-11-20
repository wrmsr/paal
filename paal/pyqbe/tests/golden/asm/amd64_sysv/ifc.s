.text
.balign 16
.globl ifc1
ifc1:
	endbr64
	testl %edx, %edx
	mov %rsi, %rax
	cmovz %rdi, %rax
	ret
.type ifc1, @function
.size ifc1, .-ifc1
/* end function ifc1 */

.text
.balign 16
.globl ifc2
ifc2:
	endbr64
	cmpl $42, %edx
	mov %rsi, %rax
	cmovz %rdi, %rax
	ret
.type ifc2, @function
.size ifc2, .-ifc2
/* end function ifc2 */

.text
.balign 16
.globl ifc3
ifc3:
	endbr64
	cmpl $42, %edx
	mov %rsi, %rax
	cmovbe %rdi, %rax
	ret
.type ifc3, @function
.size ifc3, .-ifc3
/* end function ifc3 */

.text
.balign 16
.globl ifclts
ifclts:
	endbr64
	ucomiss %xmm0, %xmm1
	mov %rsi, %rax
	cmovbe %rdi, %rax
	ret
.type ifclts, @function
.size ifclts, .-ifclts
/* end function ifclts */

.text
.balign 16
.globl ifcles
ifcles:
	endbr64
	ucomiss %xmm0, %xmm1
	mov %rsi, %rax
	cmovb %rdi, %rax
	ret
.type ifcles, @function
.size ifcles, .-ifcles
/* end function ifcles */

.text
.balign 16
.globl ifcgts
ifcgts:
	endbr64
	ucomiss %xmm1, %xmm0
	mov %rsi, %rax
	cmovbe %rdi, %rax
	ret
.type ifcgts, @function
.size ifcgts, .-ifcgts
/* end function ifcgts */

.text
.balign 16
.globl ifcges
ifcges:
	endbr64
	ucomiss %xmm1, %xmm0
	mov %rsi, %rax
	cmovb %rdi, %rax
	ret
.type ifcges, @function
.size ifcges, .-ifcges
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
	mov %rsi, %rax
	cmovz %rdi, %rax
	ret
.type ifceqs, @function
.size ifceqs, .-ifceqs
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
	mov %rsi, %rax
	cmovz %rdi, %rax
	ret
.type ifcnes, @function
.size ifcnes, .-ifcnes
/* end function ifcnes */

.text
.balign 16
.globl ifcos
ifcos:
	endbr64
	ucomiss %xmm1, %xmm0
	mov %rsi, %rax
	cmovp %rdi, %rax
	ret
.type ifcos, @function
.size ifcos, .-ifcos
/* end function ifcos */

.text
.balign 16
.globl ifcuos
ifcuos:
	endbr64
	ucomiss %xmm1, %xmm0
	mov %rsi, %rax
	cmovnp %rdi, %rax
	ret
.type ifcuos, @function
.size ifcuos, .-ifcuos
/* end function ifcuos */

.section .note.GNU-stack,"",@progbits
