.text
.balign 16
.globl lt
lt:
	endbr64
	ucomisd %xmm0, %xmm1
	movl $0, %eax
	seta %al
	ret
.type lt, @function
.size lt, .-lt
/* end function lt */

.text
.balign 16
.globl le
le:
	endbr64
	ucomisd %xmm0, %xmm1
	movl $0, %eax
	setae %al
	ret
.type le, @function
.size le, .-le
/* end function le */

.text
.balign 16
.globl gt
gt:
	endbr64
	ucomisd %xmm1, %xmm0
	movl $0, %eax
	seta %al
	ret
.type gt, @function
.size gt, .-gt
/* end function gt */

.text
.balign 16
.globl ge
ge:
	endbr64
	ucomisd %xmm1, %xmm0
	movl $0, %eax
	setae %al
	ret
.type ge, @function
.size ge, .-ge
/* end function ge */

.text
.balign 16
.globl eq1
eq1:
	endbr64
	ucomisd %xmm1, %xmm0
	movl $0, %eax
	setz %al
	movl $0, %ecx
	setnp %cl
	andl %ecx, %eax
	ret
.type eq1, @function
.size eq1, .-eq1
/* end function eq1 */

.text
.balign 16
.globl eq2
eq2:
	endbr64
	ucomisd %xmm1, %xmm0
	movl $0, %eax
	setz %al
	movl $0, %ecx
	setnp %cl
	andl %ecx, %eax
	jnz .Lbb7
	xorl %eax, %eax
	jmp .Lbb8
.Lbb7:
	movl $1, %eax
.Lbb8:
	ret
.type eq2, @function
.size eq2, .-eq2
/* end function eq2 */

.text
.balign 16
.globl eq3
eq3:
	endbr64
	ucomisd %xmm1, %xmm0
	movl $0, %eax
	setz %al
	movl $0, %ecx
	setnp %cl
	andl %ecx, %eax
	jnz .Lbb11
	xorl %eax, %eax
	jmp .Lbb12
.Lbb11:
	ucomisd %xmm1, %xmm0
	movl $0, %eax
	setz %al
	movl $0, %ecx
	setnp %cl
	andl %ecx, %eax
.Lbb12:
	ret
.type eq3, @function
.size eq3, .-eq3
/* end function eq3 */

.text
.balign 16
.globl ne1
ne1:
	endbr64
	ucomisd %xmm1, %xmm0
	movl $0, %eax
	setnz %al
	movl $0, %ecx
	setp %cl
	orl %ecx, %eax
	ret
.type ne1, @function
.size ne1, .-ne1
/* end function ne1 */

.text
.balign 16
.globl ne2
ne2:
	endbr64
	ucomisd %xmm1, %xmm0
	movl $0, %eax
	setnz %al
	movl $0, %ecx
	setp %cl
	orl %ecx, %eax
	jnz .Lbb16
	xorl %eax, %eax
	jmp .Lbb17
.Lbb16:
	movl $1, %eax
.Lbb17:
	ret
.type ne2, @function
.size ne2, .-ne2
/* end function ne2 */

.text
.balign 16
.globl ne3
ne3:
	endbr64
	ucomisd %xmm1, %xmm0
	movl $0, %eax
	setnz %al
	movl $0, %ecx
	setp %cl
	orl %ecx, %eax
	jnz .Lbb20
	xorl %eax, %eax
	jmp .Lbb21
.Lbb20:
	ucomisd %xmm1, %xmm0
	movl $0, %eax
	setnz %al
	movl $0, %ecx
	setp %cl
	orl %ecx, %eax
.Lbb21:
	ret
.type ne3, @function
.size ne3, .-ne3
/* end function ne3 */

.text
.balign 16
.globl o
o:
	endbr64
	ucomisd %xmm1, %xmm0
	movl $0, %eax
	setnp %al
	ret
.type o, @function
.size o, .-o
/* end function o */

.text
.balign 16
.globl uo
uo:
	endbr64
	ucomisd %xmm1, %xmm0
	movl $0, %eax
	setp %al
	ret
.type uo, @function
.size uo, .-uo
/* end function uo */

.section .note.GNU-stack,"",@progbits
