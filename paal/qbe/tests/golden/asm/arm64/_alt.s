.text
.balign 16
test:
	hint	#34
	movz	w1, #100
	movz	w3, #0
.L1:
	mov	w0, #1
	sub	w3, w0, w3
	cbnz	w3, .L4
	movz	w2, #10
.L3:
	mov	w0, w2
	sub	w2, w0, #1
	cbnz	w0, .L3
	b	.L1
.L4:
	sub	w1, w1, #10
	cbnz	w1, .L1
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
