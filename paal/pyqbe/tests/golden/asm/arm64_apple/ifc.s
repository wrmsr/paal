.text
.balign 4
.globl _ifc1
_ifc1:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	cmp	w2, #0
	beq	L2
	mov	x0, x1
L2:
	ldp	x29, x30, [sp], 16
	ret
/* end function ifc1 */

.text
.balign 4
.globl _ifc2
_ifc2:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	cmp	w2, #42
	beq	L5
	mov	x0, x1
L5:
	ldp	x29, x30, [sp], 16
	ret
/* end function ifc2 */

.text
.balign 4
.globl _ifc3
_ifc3:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	cmp	w2, #42
	bls	L8
	mov	x0, x1
L8:
	ldp	x29, x30, [sp], 16
	ret
/* end function ifc3 */

.text
.balign 4
.globl _ifclts
_ifclts:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	fcmpe	s0, s1
	bpl	L11
	mov	x0, x1
L11:
	ldp	x29, x30, [sp], 16
	ret
/* end function ifclts */

.text
.balign 4
.globl _ifcles
_ifcles:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	fcmpe	s0, s1
	bhi	L14
	mov	x0, x1
L14:
	ldp	x29, x30, [sp], 16
	ret
/* end function ifcles */

.text
.balign 4
.globl _ifcgts
_ifcgts:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	fcmpe	s0, s1
	ble	L17
	mov	x0, x1
L17:
	ldp	x29, x30, [sp], 16
	ret
/* end function ifcgts */

.text
.balign 4
.globl _ifcges
_ifcges:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	fcmpe	s0, s1
	blt	L20
	mov	x0, x1
L20:
	ldp	x29, x30, [sp], 16
	ret
/* end function ifcges */

.text
.balign 4
.globl _ifceqs
_ifceqs:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	fcmpe	s0, s1
	bne	L23
	mov	x0, x1
L23:
	ldp	x29, x30, [sp], 16
	ret
/* end function ifceqs */

.text
.balign 4
.globl _ifcnes
_ifcnes:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	fcmpe	s0, s1
	beq	L26
	mov	x0, x1
L26:
	ldp	x29, x30, [sp], 16
	ret
/* end function ifcnes */

.text
.balign 4
.globl _ifcos
_ifcos:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	fcmpe	s0, s1
	bvs	L29
	mov	x0, x1
L29:
	ldp	x29, x30, [sp], 16
	ret
/* end function ifcos */

.text
.balign 4
.globl _ifcuos
_ifcuos:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	fcmpe	s0, s1
	bvc	L32
	mov	x0, x1
L32:
	ldp	x29, x30, [sp], 16
	ret
/* end function ifcuos */

