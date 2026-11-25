.text
.balign 4
.globl _lt
_lt:
	hint	#34
	fcmpe	d0, d1
	cset	w0, mi
	ret
/* end function lt */

.text
.balign 4
.globl _le
_le:
	hint	#34
	fcmpe	d0, d1
	cset	w0, ls
	ret
/* end function le */

.text
.balign 4
.globl _gt
_gt:
	hint	#34
	fcmpe	d0, d1
	cset	w0, gt
	ret
/* end function gt */

.text
.balign 4
.globl _ge
_ge:
	hint	#34
	fcmpe	d0, d1
	cset	w0, ge
	ret
/* end function ge */

.text
.balign 4
.globl _eq1
_eq1:
	hint	#34
	fcmpe	d0, d1
	cset	w0, eq
	ret
/* end function eq1 */

.text
.balign 4
.globl _eq2
_eq2:
	hint	#34
	fcmpe	d0, d1
	beq	L7
	movz	w0, #0
	b	L8
L7:
	mov	w0, #1
L8:
	ret
/* end function eq2 */

.text
.balign 4
.globl _eq3
_eq3:
	hint	#34
	fcmpe	d0, d1
	beq	L11
	movz	w0, #0
	b	L12
L11:
	fcmpe	d0, d1
	cset	w0, eq
L12:
	ret
/* end function eq3 */

.text
.balign 4
.globl _ne1
_ne1:
	hint	#34
	fcmpe	d0, d1
	cset	w0, ne
	ret
/* end function ne1 */

.text
.balign 4
.globl _ne2
_ne2:
	hint	#34
	fcmpe	d0, d1
	bne	L16
	movz	w0, #0
	b	L17
L16:
	mov	w0, #1
L17:
	ret
/* end function ne2 */

.text
.balign 4
.globl _ne3
_ne3:
	hint	#34
	fcmpe	d0, d1
	bne	L20
	movz	w0, #0
	b	L21
L20:
	fcmpe	d0, d1
	cset	w0, ne
L21:
	ret
/* end function ne3 */

.text
.balign 4
.globl _o
_o:
	hint	#34
	fcmpe	d0, d1
	cset	w0, vc
	ret
/* end function o */

.text
.balign 4
.globl _uo
_uo:
	hint	#34
	fcmpe	d0, d1
	cset	w0, vs
	ret
/* end function uo */

