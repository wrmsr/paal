.text
.balign 16
test:
	hint	#34
	movz	w0, #100
	movz	w1, #0
.L1:
	mov	w3, w1
	add	w1, w1, w0
	sub	w2, w0, #1
	sub	w3, w3, w0
	cmp	w0, #10
	csel	w1, w1, w3, le
	csel	w0, w2, w0, le
	sub	w0, w0, #1
	cbnz	w0, .L1
	mov	w0, w1
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
