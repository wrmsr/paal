.text
.balign 16
.globl _ifc1
_ifc1:
	endbr64
	testl %edx, %edx
	mov %rsi, %rax
	cmovz %rdi, %rax
	ret
/* end function ifc1 */

.text
.balign 16
.globl _ifc2
_ifc2:
	endbr64
	cmpl $42, %edx
	mov %rsi, %rax
	cmovz %rdi, %rax
	ret
/* end function ifc2 */

.text
.balign 16
.globl _ifc3
_ifc3:
	endbr64
	cmpl $42, %edx
	mov %rsi, %rax
	cmovbe %rdi, %rax
	ret
/* end function ifc3 */

.text
.balign 16
.globl _ifclts
_ifclts:
	endbr64
	ucomiss %xmm0, %xmm1
	mov %rsi, %rax
	cmovbe %rdi, %rax
	ret
/* end function ifclts */

.text
.balign 16
.globl _ifcles
_ifcles:
	endbr64
	ucomiss %xmm0, %xmm1
	mov %rsi, %rax
	cmovb %rdi, %rax
	ret
/* end function ifcles */

.text
.balign 16
.globl _ifcgts
_ifcgts:
	endbr64
	ucomiss %xmm1, %xmm0
	mov %rsi, %rax
	cmovbe %rdi, %rax
	ret
/* end function ifcgts */

.text
.balign 16
.globl _ifcges
_ifcges:
	endbr64
	ucomiss %xmm1, %xmm0
	mov %rsi, %rax
	cmovb %rdi, %rax
	ret
/* end function ifcges */

.text
.balign 16
.globl _ifceqs
_ifceqs:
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
/* end function ifceqs */

.text
.balign 16
.globl _ifcnes
_ifcnes:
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
/* end function ifcnes */

.text
.balign 16
.globl _ifcos
_ifcos:
	endbr64
	ucomiss %xmm1, %xmm0
	mov %rsi, %rax
	cmovp %rdi, %rax
	ret
/* end function ifcos */

.text
.balign 16
.globl _ifcuos
_ifcuos:
	endbr64
	ucomiss %xmm1, %xmm0
	mov %rsi, %rax
	cmovnp %rdi, %rax
	ret
/* end function ifcuos */

