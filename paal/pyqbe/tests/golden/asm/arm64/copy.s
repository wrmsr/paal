.text
.balign 16
.globl f
f:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	adrp	x0, a
	add	x0, x0, #:lo12:a
	ldrsb	w0, [x0]
	sxtb	x0, w0
	cmn	x0, #1
	cset	w0, eq
	ldp	x29, x30, [sp], 16
	ret
.type f, @function
.size f, .-f
/* end function f */

.text
.balign 16
.globl g
g:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
.L3:
	cmp	w0, #0
	beq	.L3
	uxth	w1, w0
	mov	w0, #65536
	orr	w0, w1, w0
	mov	w2, #1
	lsr	w0, w0, w2
	mov	w2, #65537
	orr	w1, w1, w2
	orr	w0, w0, w1
	uxth	w0, w0
	ldp	x29, x30, [sp], 16
	ret
.type g, @function
.size g, .-g
/* end function g */

.section .note.GNU-stack,"",@progbits
