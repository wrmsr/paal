.text
.balign 16
.globl test
test:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	add	x0, x29, #16
	add	x1, x0, #8
	asr	w0, w1, #3
	lsr	w0, w0, #28
	add	w0, w1, w0
	and	w0, w0, #4294967280
	sub	w0, w1, w0
	str	w0, [x1]
	adrp	x1, a
	add	x1, x1, #:lo12:a
	str	w0, [x1]
	ldp	x29, x30, [sp], 32
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
