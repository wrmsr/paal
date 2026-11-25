.text
.balign 16
.globl ifc1
ifc1:
	hint	#34
	cmp	w2, #0
	csel	x0, x1, x0, ne
	ret
.type ifc1, @function
.size ifc1, .-ifc1
/* end function ifc1 */

.text
.balign 16
.globl ifc2
ifc2:
	hint	#34
	cmp	w2, #42
	csel	x0, x1, x0, ne
	ret
.type ifc2, @function
.size ifc2, .-ifc2
/* end function ifc2 */

.text
.balign 16
.globl ifc3
ifc3:
	hint	#34
	cmp	w2, #42
	csel	x0, x1, x0, hi
	ret
.type ifc3, @function
.size ifc3, .-ifc3
/* end function ifc3 */

.text
.balign 16
.globl ifclts
ifclts:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, mi
	ret
.type ifclts, @function
.size ifclts, .-ifclts
/* end function ifclts */

.text
.balign 16
.globl ifcles
ifcles:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, ls
	ret
.type ifcles, @function
.size ifcles, .-ifcles
/* end function ifcles */

.text
.balign 16
.globl ifcgts
ifcgts:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, gt
	ret
.type ifcgts, @function
.size ifcgts, .-ifcgts
/* end function ifcgts */

.text
.balign 16
.globl ifcges
ifcges:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, ge
	ret
.type ifcges, @function
.size ifcges, .-ifcges
/* end function ifcges */

.text
.balign 16
.globl ifceqs
ifceqs:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, eq
	ret
.type ifceqs, @function
.size ifceqs, .-ifceqs
/* end function ifceqs */

.text
.balign 16
.globl ifcnes
ifcnes:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, ne
	ret
.type ifcnes, @function
.size ifcnes, .-ifcnes
/* end function ifcnes */

.text
.balign 16
.globl ifcos
ifcos:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, vc
	ret
.type ifcos, @function
.size ifcos, .-ifcos
/* end function ifcos */

.text
.balign 16
.globl ifcuos
ifcuos:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, vs
	ret
.type ifcuos, @function
.size ifcuos, .-ifcuos
/* end function ifcuos */

.section .note.GNU-stack,"",@progbits
