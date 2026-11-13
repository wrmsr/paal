.text
.balign 16
.globl f
f:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	str	x19, [x29, 24]
	mov	w16, #0
	mov	w15, #0
	mov	w14, #0
	mov	w13, #0
	mov	w12, #0
	mov	w11, #0
	mov	w10, #0
	mov	w9, #0
	mov	w8, #0
	mov	w7, #0
	mov	w6, #0
	mov	w5, #0
	mov	w4, #0
	mov	w3, #0
	mov	w2, #0
	mov	w1, #0
.L2:
	mov	w19, #1
	add	w1, w1, w19
	mov	w19, #2
	add	w2, w2, w19
	mov	w19, #3
	add	w3, w3, w19
	mov	w19, #4
	add	w4, w4, w19
	mov	w19, #5
	add	w5, w5, w19
	mov	w19, #6
	add	w6, w6, w19
	mov	w19, #7
	add	w7, w7, w19
	mov	w19, #8
	add	w8, w8, w19
	mov	w19, #9
	add	w9, w9, w19
	mov	w19, #10
	add	w10, w10, w19
	mov	w19, #11
	add	w11, w11, w19
	mov	w19, #12
	add	w12, w12, w19
	mov	w19, #13
	add	w13, w13, w19
	mov	w19, #14
	add	w14, w14, w19
	mov	w19, #15
	add	w15, w15, w19
	mov	w19, #16
	add	w16, w16, w19
	mov	w19, #1
	sub	w0, w0, w19
	cmp	w0, #0
	bne	.L2
	add	w0, w1, w2
	add	w0, w3, w0
	add	w0, w4, w0
	add	w0, w5, w0
	add	w0, w6, w0
	add	w0, w7, w0
	add	w0, w8, w0
	add	w0, w9, w0
	add	w0, w10, w0
	add	w0, w11, w0
	add	w0, w12, w0
	add	w0, w13, w0
	add	w0, w14, w0
	add	w0, w15, w0
	add	w0, w16, w0
	ldr	x19, [x29, 24]
	ldp	x29, x30, [sp], 32
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
