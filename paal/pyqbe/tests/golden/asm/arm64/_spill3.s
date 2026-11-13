.text
.balign 16
test:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	w2, #0
	mov	w1, #0
	mov	w0, #0
.L2:
	mov	w3, w1
	mov	w1, w0
	add	w0, w0, w3
	add	w1, w1, w2
	add	w2, w3, w2
	b	.L2
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
