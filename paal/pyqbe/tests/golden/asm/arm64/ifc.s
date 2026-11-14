.text
.balign 16
.globl ifc1
ifc1:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	cmp	w2, #0
	bne	.L2
	mov	x0, x1
.L2:
	ldp	x29, x30, [sp], 16
	ret
.type ifc1, @function
.size ifc1, .-ifc1
/* end function ifc1 */

.text
.balign 16
.globl ifc2
ifc2:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	cmp	w2, #42
	bne	.L5
	mov	x0, x1
.L5:
	ldp	x29, x30, [sp], 16
	ret
.type ifc2, @function
.size ifc2, .-ifc2
/* end function ifc2 */

.text
.balign 16
.globl ifc3
ifc3:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	cmp	w2, #42
	bhi	.L8
	mov	x0, x1
.L8:
	ldp	x29, x30, [sp], 16
	ret
.type ifc3, @function
.size ifc3, .-ifc3
/* end function ifc3 */

.text
.balign 16
.globl ifclts
ifclts:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bmi	.L11
	mov	x0, x1
.L11:
	ldp	x29, x30, [sp], 16
	ret
.type ifclts, @function
.size ifclts, .-ifclts
/* end function ifclts */

.text
.balign 16
.globl ifcles
ifcles:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bls	.L14
	mov	x0, x1
.L14:
	ldp	x29, x30, [sp], 16
	ret
.type ifcles, @function
.size ifcles, .-ifcles
/* end function ifcles */

.text
.balign 16
.globl ifcgts
ifcgts:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bgt	.L17
	mov	x0, x1
.L17:
	ldp	x29, x30, [sp], 16
	ret
.type ifcgts, @function
.size ifcgts, .-ifcgts
/* end function ifcgts */

.text
.balign 16
.globl ifcges
ifcges:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bge	.L20
	mov	x0, x1
.L20:
	ldp	x29, x30, [sp], 16
	ret
.type ifcges, @function
.size ifcges, .-ifcges
/* end function ifcges */

.text
.balign 16
.globl ifceqs
ifceqs:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	beq	.L23
	mov	x0, x1
.L23:
	ldp	x29, x30, [sp], 16
	ret
.type ifceqs, @function
.size ifceqs, .-ifceqs
/* end function ifceqs */

.text
.balign 16
.globl ifcnes
ifcnes:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bne	.L26
	mov	x0, x1
.L26:
	ldp	x29, x30, [sp], 16
	ret
.type ifcnes, @function
.size ifcnes, .-ifcnes
/* end function ifcnes */

.text
.balign 16
.globl ifcos
ifcos:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bvc	.L29
	mov	x0, x1
.L29:
	ldp	x29, x30, [sp], 16
	ret
.type ifcos, @function
.size ifcos, .-ifcos
/* end function ifcos */

.text
.balign 16
.globl ifcuos
ifcuos:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bvs	.L32
	mov	x0, x1
.L32:
	ldp	x29, x30, [sp], 16
	ret
.type ifcuos, @function
.size ifcuos, .-ifcuos
/* end function ifcuos */

.section .note.GNU-stack,"",@progbits
