.text
.balign 16
test:
	hint	#34
	movz	w2, #0
	movz	w1, #0
	movz	w0, #0
.L1:
	mov	w3, w1
	mov	w1, w0
	add	w0, w0, w3
	add	w1, w1, w2
	add	w2, w3, w2
	b	.L1
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
