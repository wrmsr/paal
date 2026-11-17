.text
.balign 16
.globl shr
shr:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	sub	w1, w1, w2
	str	w1, [x0]
	lsr	w0, w3, w4
	cbnz	w0, .L2
	mov	w0, #2
	b	.L3
.L2:
	mov	w0, #1
.L3:
	ldp	x29, x30, [sp], 16
	ret
.type shr, @function
.size shr, .-shr
/* end function shr */

.text
.balign 16
.globl sar
sar:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	sub	w1, w1, w2
	str	w1, [x0]
	asr	w0, w3, w4
	cbnz	w0, .L6
	mov	w0, #2
	b	.L7
.L6:
	mov	w0, #1
.L7:
	ldp	x29, x30, [sp], 16
	ret
.type sar, @function
.size sar, .-sar
/* end function sar */

.text
.balign 16
.globl shll
shll:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	sub	x1, x1, x2
	str	x1, [x0]
	lsl	x0, x3, x4
	cbnz	x0, .L10
	mov	w0, #2
	b	.L11
.L10:
	mov	w0, #1
.L11:
	ldp	x29, x30, [sp], 16
	ret
.type shll, @function
.size shll, .-shll
/* end function shll */

.text
.balign 16
.globl zero
zero:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	sub	w1, w1, w2
	str	w1, [x0]
	lsr	w0, w3, w4
	cbnz	w0, .L14
	mov	w0, #2
	b	.L15
.L14:
	mov	w0, #1
.L15:
	ldp	x29, x30, [sp], 16
	ret
.type zero, @function
.size zero, .-zero
/* end function zero */

.text
.balign 16
.globl con
con:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	sub	w1, w1, w2
	str	w1, [x0]
	lsr	w0, w3, #3
	cbnz	w0, .L18
	mov	w0, #2
	b	.L19
.L18:
	mov	w0, #1
.L19:
	ldp	x29, x30, [sp], 16
	ret
.type con, @function
.size con, .-con
/* end function con */

.section .note.GNU-stack,"",@progbits
