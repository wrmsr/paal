.text
.balign 16
test:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	w1, #100
	mov	w3, #0
.L2:
	mov	w0, #1
	sub	w3, w0, w3
	cbnz	w3, .L5
	mov	w2, #10
.L4:
	mov	w0, w2
	sub	w2, w0, #1
	cbz	w0, .L2
	b	.L4
.L5:
	sub	w1, w1, #10
	cbnz	w1, .L2
	ldp	x29, x30, [sp], 16
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
