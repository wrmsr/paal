.text
.balign 16
.globl f
f:
	hint	#34
	adrp	x0, a
	add	x0, x0, #:lo12:a
	ldrsb	w0, [x0]
	sxtb	x0, w0
	cmn	x0, #1
	cset	w0, eq
	ret
.type f, @function
.size f, .-f
/* end function f */

.text
.balign 16
.globl g
g:
	hint	#34
.L2:
	cbz	w0, .L2
	uxth	w1, w0
	orr	w0, w1, #65536
	lsr	w0, w0, #1
	orr	w1, w1, #65537
	orr	w0, w0, w1
	uxth	w0, w0
	ret
.type g, @function
.size g, .-g
/* end function g */

.section .note.GNU-stack,"",@progbits
