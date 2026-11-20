.text
.balign 16
.globl lt
lt:
	hint	#34
	fcmpe	d0, d1
	cset	w0, mi
	ret
.type lt, @function
.size lt, .-lt
/* end function lt */

.text
.balign 16
.globl le
le:
	hint	#34
	fcmpe	d0, d1
	cset	w0, ls
	ret
.type le, @function
.size le, .-le
/* end function le */

.text
.balign 16
.globl gt
gt:
	hint	#34
	fcmpe	d0, d1
	cset	w0, gt
	ret
.type gt, @function
.size gt, .-gt
/* end function gt */

.text
.balign 16
.globl ge
ge:
	hint	#34
	fcmpe	d0, d1
	cset	w0, ge
	ret
.type ge, @function
.size ge, .-ge
/* end function ge */

.text
.balign 16
.globl eq1
eq1:
	hint	#34
	fcmpe	d0, d1
	cset	w0, eq
	ret
.type eq1, @function
.size eq1, .-eq1
/* end function eq1 */

.text
.balign 16
.globl eq2
eq2:
	hint	#34
	fcmpe	d0, d1
	beq	.L7
	movz	w0, #0
	b	.L8
.L7:
	mov	w0, #1
.L8:
	ret
.type eq2, @function
.size eq2, .-eq2
/* end function eq2 */

.text
.balign 16
.globl eq3
eq3:
	hint	#34
	fcmpe	d0, d1
	beq	.L11
	movz	w0, #0
	b	.L12
.L11:
	fcmpe	d0, d1
	cset	w0, eq
.L12:
	ret
.type eq3, @function
.size eq3, .-eq3
/* end function eq3 */

.text
.balign 16
.globl ne1
ne1:
	hint	#34
	fcmpe	d0, d1
	cset	w0, ne
	ret
.type ne1, @function
.size ne1, .-ne1
/* end function ne1 */

.text
.balign 16
.globl ne2
ne2:
	hint	#34
	fcmpe	d0, d1
	bne	.L16
	movz	w0, #0
	b	.L17
.L16:
	mov	w0, #1
.L17:
	ret
.type ne2, @function
.size ne2, .-ne2
/* end function ne2 */

.text
.balign 16
.globl ne3
ne3:
	hint	#34
	fcmpe	d0, d1
	bne	.L20
	movz	w0, #0
	b	.L21
.L20:
	fcmpe	d0, d1
	cset	w0, ne
.L21:
	ret
.type ne3, @function
.size ne3, .-ne3
/* end function ne3 */

.text
.balign 16
.globl o
o:
	hint	#34
	fcmpe	d0, d1
	cset	w0, vc
	ret
.type o, @function
.size o, .-o
/* end function o */

.text
.balign 16
.globl uo
uo:
	hint	#34
	fcmpe	d0, d1
	cset	w0, vs
	ret
.type uo, @function
.size uo, .-uo
/* end function uo */

.section .note.GNU-stack,"",@progbits
