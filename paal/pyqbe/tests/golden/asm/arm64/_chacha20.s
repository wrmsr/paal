.text
.balign 16
.globl chacha20_rounds_qbe
chacha20_rounds_qbe:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	stp	x20, x19, [x29, #16]
	mov	x2, x1
	ldr	w1, [x2]
	ldr	w4, [x2, #4]
	ldr	w7, [x2, #8]
	ldr	w10, [x2, #12]
	ldr	w19, [x2, #16]
	ldr	w14, [x2, #20]
	ldr	w15, [x2, #24]
	ldr	w16, [x2, #28]
	ldr	w9, [x2, #32]
	ldr	w12, [x2, #36]
	ldr	w3, [x2, #40]
	ldr	w6, [x2, #44]
	ldr	w5, [x2, #48]
	ldr	w8, [x2, #52]
	ldr	w11, [x2, #56]
	ldr	w2, [x2, #60]
	movz	w13, #10
.L1:
	add	w1, w19, w1
	eor	w20, w5, w1
	lsl	w5, w20, #16
	lsr	w20, w20, #16
	eor	w5, w5, w20
	add	w9, w9, w5
	eor	w20, w19, w9
	lsl	w19, w20, #12
	lsr	w20, w20, #20
	eor	w19, w19, w20
	add	w1, w1, w19
	eor	w20, w5, w1
	lsl	w5, w20, #8
	lsr	w20, w20, #24
	eor	w5, w5, w20
	add	w9, w9, w5
	eor	w20, w19, w9
	lsl	w19, w20, #7
	lsr	w20, w20, #25
	eor	w19, w19, w20
	add	w4, w14, w4
	eor	w20, w8, w4
	lsl	w8, w20, #16
	lsr	w20, w20, #16
	eor	w8, w8, w20
	add	w12, w12, w8
	eor	w20, w14, w12
	lsl	w14, w20, #12
	lsr	w20, w20, #20
	eor	w14, w14, w20
	add	w4, w4, w14
	eor	w20, w8, w4
	lsl	w8, w20, #8
	lsr	w20, w20, #24
	eor	w8, w8, w20
	add	w12, w12, w8
	eor	w20, w14, w12
	lsl	w14, w20, #7
	lsr	w20, w20, #25
	eor	w14, w14, w20
	add	w7, w15, w7
	eor	w20, w11, w7
	lsl	w11, w20, #16
	lsr	w20, w20, #16
	eor	w11, w11, w20
	add	w3, w3, w11
	eor	w20, w15, w3
	lsl	w15, w20, #12
	lsr	w20, w20, #20
	eor	w15, w15, w20
	add	w7, w7, w15
	eor	w20, w11, w7
	lsl	w11, w20, #8
	lsr	w20, w20, #24
	eor	w11, w11, w20
	add	w3, w3, w11
	eor	w20, w15, w3
	lsl	w15, w20, #7
	lsr	w20, w20, #25
	eor	w15, w15, w20
	add	w10, w16, w10
	eor	w20, w2, w10
	lsl	w2, w20, #16
	lsr	w20, w20, #16
	eor	w2, w2, w20
	add	w6, w6, w2
	eor	w20, w16, w6
	lsl	w16, w20, #12
	lsr	w20, w20, #20
	eor	w16, w16, w20
	add	w10, w10, w16
	eor	w20, w2, w10
	lsl	w2, w20, #8
	lsr	w20, w20, #24
	eor	w2, w2, w20
	add	w6, w6, w2
	eor	w20, w16, w6
	lsl	w16, w20, #7
	lsr	w20, w20, #25
	eor	w16, w16, w20
	add	w1, w1, w14
	eor	w20, w2, w1
	lsl	w2, w20, #16
	lsr	w20, w20, #16
	eor	w2, w2, w20
	add	w3, w3, w2
	eor	w20, w14, w3
	lsl	w14, w20, #12
	lsr	w20, w20, #20
	eor	w14, w14, w20
	add	w1, w1, w14
	eor	w20, w2, w1
	lsl	w2, w20, #8
	lsr	w20, w20, #24
	eor	w2, w2, w20
	add	w3, w3, w2
	eor	w20, w14, w3
	lsl	w14, w20, #7
	lsr	w20, w20, #25
	eor	w14, w14, w20
	add	w4, w4, w15
	eor	w20, w5, w4
	lsl	w5, w20, #16
	lsr	w20, w20, #16
	eor	w5, w5, w20
	add	w6, w6, w5
	eor	w20, w15, w6
	lsl	w15, w20, #12
	lsr	w20, w20, #20
	eor	w15, w15, w20
	add	w4, w4, w15
	eor	w20, w5, w4
	lsl	w5, w20, #8
	lsr	w20, w20, #24
	eor	w5, w5, w20
	add	w6, w6, w5
	eor	w20, w15, w6
	lsl	w15, w20, #7
	lsr	w20, w20, #25
	eor	w15, w15, w20
	add	w7, w7, w16
	eor	w20, w8, w7
	lsl	w8, w20, #16
	lsr	w20, w20, #16
	eor	w8, w8, w20
	add	w9, w9, w8
	eor	w20, w16, w9
	lsl	w16, w20, #12
	lsr	w20, w20, #20
	eor	w16, w16, w20
	add	w7, w7, w16
	eor	w20, w8, w7
	lsl	w8, w20, #8
	lsr	w20, w20, #24
	eor	w8, w8, w20
	add	w9, w9, w8
	eor	w20, w16, w9
	lsl	w16, w20, #7
	lsr	w20, w20, #25
	eor	w16, w16, w20
	add	w10, w19, w10
	eor	w20, w11, w10
	lsl	w11, w20, #16
	lsr	w20, w20, #16
	eor	w11, w11, w20
	add	w12, w12, w11
	eor	w20, w19, w12
	lsl	w19, w20, #12
	lsr	w20, w20, #20
	eor	w19, w19, w20
	add	w10, w10, w19
	eor	w20, w11, w10
	lsl	w11, w20, #8
	lsr	w20, w20, #24
	eor	w11, w11, w20
	add	w12, w12, w11
	eor	w20, w19, w12
	lsl	w19, w20, #7
	lsr	w20, w20, #25
	eor	w19, w19, w20
	sub	w13, w13, #10
	cbnz	w13, .L1
	str	w1, [x0]
	str	w4, [x0, #4]
	str	w7, [x0, #8]
	str	w10, [x0, #12]
	str	w19, [x0, #16]
	str	w14, [x0, #20]
	str	w15, [x0, #24]
	str	w16, [x0, #28]
	str	w9, [x0, #32]
	str	w12, [x0, #36]
	str	w3, [x0, #40]
	str	w6, [x0, #44]
	str	w5, [x0, #48]
	str	w8, [x0, #52]
	str	w11, [x0, #56]
	str	w2, [x0, #60]
	ldp	x20, x19, [x29, #16]
	ldp	x29, x30, [sp], 32
	ret
.type chacha20_rounds_qbe, @function
.size chacha20_rounds_qbe, .-chacha20_rounds_qbe
/* end function chacha20_rounds_qbe */

.section .note.GNU-stack,"",@progbits
