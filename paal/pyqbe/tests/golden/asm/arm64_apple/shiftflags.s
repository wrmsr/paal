.text
.balign 4
.globl _shr
_shr:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	sub	w1, w1, w2
	str	w1, [x0]
	lsr	w0, w3, w4
	cbnz	w0, L2
	mov	w0, #2
	b	L3
L2:
	mov	w0, #1
L3:
	ldp	x29, x30, [sp], 16
	ret
/* end function shr */

.text
.balign 4
.globl _sar
_sar:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	sub	w1, w1, w2
	str	w1, [x0]
	asr	w0, w3, w4
	cbnz	w0, L6
	mov	w0, #2
	b	L7
L6:
	mov	w0, #1
L7:
	ldp	x29, x30, [sp], 16
	ret
/* end function sar */

.text
.balign 4
.globl _shll
_shll:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	sub	x1, x1, x2
	str	x1, [x0]
	lsl	x0, x3, x4
	cbnz	x0, L10
	mov	w0, #2
	b	L11
L10:
	mov	w0, #1
L11:
	ldp	x29, x30, [sp], 16
	ret
/* end function shll */

.text
.balign 4
.globl _zero
_zero:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	sub	w1, w1, w2
	str	w1, [x0]
	lsr	w0, w3, w4
	cbnz	w0, L14
	mov	w0, #2
	b	L15
L14:
	mov	w0, #1
L15:
	ldp	x29, x30, [sp], 16
	ret
/* end function zero */

.text
.balign 4
.globl _con
_con:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	sub	w1, w1, w2
	str	w1, [x0]
	lsr	w0, w3, #3
	cbnz	w0, L18
	mov	w0, #2
	b	L19
L18:
	mov	w0, #1
L19:
	ldp	x29, x30, [sp], 16
	ret
/* end function con */

