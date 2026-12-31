.text
.balign 16
.globl chacha20_rounds_qbe
chacha20_rounds_qbe:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	str	x19, [x29, 24]
	mov	x2, x1
	ldp	w1, w4, [x2]
	ldp	w7, w10, [x2, #8]
	ldp	w19, w14, [x2, #16]
	ldp	w15, w16, [x2, #24]
	ldp	w9, w12, [x2, #32]
	ldp	w3, w6, [x2, #40]
	ldp	w5, w8, [x2, #48]
	ldp	w11, w2, [x2, #56]
	movz	w13, #10
.L1:
	add	w1, w19, w1
	eor	w5, w5, w1
	ror	w5, w5, #16
	add	w9, w9, w5
	eor	w19, w19, w9
	ror	w19, w19, #20
	add	w1, w1, w19
	eor	w5, w5, w1
	ror	w5, w5, #24
	add	w9, w9, w5
	eor	w19, w19, w9
	ror	w19, w19, #25
	add	w4, w14, w4
	eor	w8, w8, w4
	ror	w8, w8, #16
	add	w12, w12, w8
	eor	w14, w14, w12
	ror	w14, w14, #20
	add	w4, w4, w14
	eor	w8, w8, w4
	ror	w8, w8, #24
	add	w12, w12, w8
	eor	w14, w14, w12
	ror	w14, w14, #25
	add	w7, w15, w7
	eor	w11, w11, w7
	ror	w11, w11, #16
	add	w3, w3, w11
	eor	w15, w15, w3
	ror	w15, w15, #20
	add	w7, w7, w15
	eor	w11, w11, w7
	ror	w11, w11, #24
	add	w3, w3, w11
	eor	w15, w15, w3
	ror	w15, w15, #25
	add	w10, w16, w10
	eor	w2, w2, w10
	ror	w2, w2, #16
	add	w6, w6, w2
	eor	w16, w16, w6
	ror	w16, w16, #20
	add	w10, w10, w16
	eor	w2, w2, w10
	ror	w2, w2, #24
	add	w6, w6, w2
	eor	w16, w16, w6
	ror	w16, w16, #25
	add	w1, w1, w14
	eor	w2, w2, w1
	ror	w2, w2, #16
	add	w3, w3, w2
	eor	w14, w14, w3
	ror	w14, w14, #20
	add	w1, w1, w14
	eor	w2, w2, w1
	ror	w2, w2, #24
	add	w3, w3, w2
	eor	w14, w14, w3
	ror	w14, w14, #25
	add	w4, w4, w15
	eor	w5, w5, w4
	ror	w5, w5, #16
	add	w6, w6, w5
	eor	w15, w15, w6
	ror	w15, w15, #20
	add	w4, w4, w15
	eor	w5, w5, w4
	ror	w5, w5, #24
	add	w6, w6, w5
	eor	w15, w15, w6
	ror	w15, w15, #25
	add	w7, w7, w16
	eor	w8, w8, w7
	ror	w8, w8, #16
	add	w9, w9, w8
	eor	w16, w16, w9
	ror	w16, w16, #20
	add	w7, w7, w16
	eor	w8, w8, w7
	ror	w8, w8, #24
	add	w9, w9, w8
	eor	w16, w16, w9
	ror	w16, w16, #25
	add	w10, w19, w10
	eor	w11, w11, w10
	ror	w11, w11, #16
	add	w12, w12, w11
	eor	w19, w19, w12
	ror	w19, w19, #20
	add	w10, w10, w19
	eor	w11, w11, w10
	ror	w11, w11, #24
	add	w12, w12, w11
	eor	w19, w19, w12
	ror	w19, w19, #25
	sub	w13, w13, #10
	cbnz	w13, .L1
	stp	w1, w4, [x0]
	stp	w7, w10, [x0, #8]
	stp	w19, w14, [x0, #16]
	stp	w15, w16, [x0, #24]
	stp	w9, w12, [x0, #32]
	stp	w3, w6, [x0, #40]
	stp	w5, w8, [x0, #48]
	stp	w11, w2, [x0, #56]
	ldr	x19, [x29, 24]
	ldp	x29, x30, [sp], 32
	ret
.type chacha20_rounds_qbe, @function
.size chacha20_rounds_qbe, .-chacha20_rounds_qbe
/* end function chacha20_rounds_qbe */

.section .note.GNU-stack,"",@progbits
