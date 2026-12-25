.text
.balign 16
test:
	hint	#34
	movz	w1, #100
	movz	w0, #0
.L1:
	mov	w3, w0
	add	w0, w0, w1
	sub	w2, w1, #1
	sub	w3, w3, w1
	cmp	w1, #10
	csel	w0, w0, w3, le
	csel	w1, w2, w1, le
	sub	w1, w1, #1
	cbnz	w1, .L1
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
