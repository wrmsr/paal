.text
.balign 4
.globl _f
_f:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	adrp	x0, _a@page
	add	x0, x0, _a@pageoff
	ldrsb	w0, [x0]
	sxtb	x0, w0
	cmn	x0, #1
	cset	w0, eq
	ldp	x29, x30, [sp], 16
	ret
/* end function f */

.text
.balign 4
.globl _g
_g:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
L3:
	cbz	w0, L3
	uxth	w1, w0
	orr	w0, w1, #65536
	lsr	w0, w0, #1
	orr	w1, w1, #65537
	orr	w0, w0, w1
	uxth	w0, w0
	ldp	x29, x30, [sp], 16
	ret
/* end function g */

