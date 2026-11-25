.text
.balign 4
.globl _ifc1
_ifc1:
	hint	#34
	cmp	w2, #0
	csel	x0, x1, x0, ne
	ret
/* end function ifc1 */

.text
.balign 4
.globl _ifc2
_ifc2:
	hint	#34
	cmp	w2, #42
	csel	x0, x1, x0, ne
	ret
/* end function ifc2 */

.text
.balign 4
.globl _ifc3
_ifc3:
	hint	#34
	cmp	w2, #42
	csel	x0, x1, x0, hi
	ret
/* end function ifc3 */

.text
.balign 4
.globl _ifclts
_ifclts:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, mi
	ret
/* end function ifclts */

.text
.balign 4
.globl _ifcles
_ifcles:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, ls
	ret
/* end function ifcles */

.text
.balign 4
.globl _ifcgts
_ifcgts:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, gt
	ret
/* end function ifcgts */

.text
.balign 4
.globl _ifcges
_ifcges:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, ge
	ret
/* end function ifcges */

.text
.balign 4
.globl _ifceqs
_ifceqs:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, eq
	ret
/* end function ifceqs */

.text
.balign 4
.globl _ifcnes
_ifcnes:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, ne
	ret
/* end function ifcnes */

.text
.balign 4
.globl _ifcos
_ifcos:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, vc
	ret
/* end function ifcos */

.text
.balign 4
.globl _ifcuos
_ifcuos:
	hint	#34
	fcmpe	s0, s1
	csel	x0, x1, x0, vs
	ret
/* end function ifcuos */

