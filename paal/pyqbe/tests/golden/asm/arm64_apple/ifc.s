.text
.balign 4
.globl _ifc1
_ifc1:
	hint	#34
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	cbnz	w2, L2
	mov	x0, x1
L2:
	ret
/* end function ifc1 */

.text
.balign 4
.globl _ifc2
_ifc2:
	hint	#34
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	cmp	w2, #42
	bne	L5
	mov	x0, x1
L5:
	ret
/* end function ifc2 */

.text
.balign 4
.globl _ifc3
_ifc3:
	hint	#34
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	cmp	w2, #42
	bhi	L8
	mov	x0, x1
L8:
	ret
/* end function ifc3 */

.text
.balign 4
.globl _ifclts
_ifclts:
	hint	#34
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bmi	L11
	mov	x0, x1
L11:
	ret
/* end function ifclts */

.text
.balign 4
.globl _ifcles
_ifcles:
	hint	#34
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bls	L14
	mov	x0, x1
L14:
	ret
/* end function ifcles */

.text
.balign 4
.globl _ifcgts
_ifcgts:
	hint	#34
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bgt	L17
	mov	x0, x1
L17:
	ret
/* end function ifcgts */

.text
.balign 4
.globl _ifcges
_ifcges:
	hint	#34
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bge	L20
	mov	x0, x1
L20:
	ret
/* end function ifcges */

.text
.balign 4
.globl _ifceqs
_ifceqs:
	hint	#34
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	beq	L23
	mov	x0, x1
L23:
	ret
/* end function ifceqs */

.text
.balign 4
.globl _ifcnes
_ifcnes:
	hint	#34
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bne	L26
	mov	x0, x1
L26:
	ret
/* end function ifcnes */

.text
.balign 4
.globl _ifcos
_ifcos:
	hint	#34
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bvc	L29
	mov	x0, x1
L29:
	ret
/* end function ifcos */

.text
.balign 4
.globl _ifcuos
_ifcuos:
	hint	#34
	mov	x17, x1
	mov	x1, x0
	mov	x0, x17
	fcmpe	s0, s1
	bvs	L32
	mov	x0, x1
L32:
	ret
/* end function ifcuos */

