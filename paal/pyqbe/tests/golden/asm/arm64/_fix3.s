.text
.balign 16
test:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	w1, #100
	mov	w0, #0
.L2:
	cmp	w1, #10
	ble	.L4
	sub	w0, w0, w1
	b	.L5
.L4:
	add	w0, w0, w1
	sub	w1, w1, #1
.L5:
	sub	w1, w1, #1
	cbnz	w1, .L2
	ldp	x29, x30, [sp], 16
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
