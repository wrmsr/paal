.text
.balign 16
.globl chacha20_rounds_qbe
chacha20_rounds_qbe:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	str	x19, [x29, 40]
	str	x20, [x29, 32]
	str	x21, [x29, 24]
	mov	x2, x1
	ldr	w1, [x2]
	mov	x3, #4
	add	x3, x2, x3
	ldr	w4, [x3]
	mov	x3, #8
	add	x3, x2, x3
	ldr	w7, [x3]
	mov	x3, #12
	add	x3, x2, x3
	ldr	w10, [x3]
	mov	x3, #16
	add	x3, x2, x3
	ldr	w19, [x3]
	mov	x3, #20
	add	x3, x2, x3
	ldr	w14, [x3]
	mov	x3, #24
	add	x3, x2, x3
	ldr	w15, [x3]
	mov	x3, #28
	add	x3, x2, x3
	ldr	w16, [x3]
	mov	x3, #32
	add	x3, x2, x3
	ldr	w9, [x3]
	mov	x3, #36
	add	x3, x2, x3
	ldr	w12, [x3]
	mov	x3, #40
	add	x3, x2, x3
	ldr	w3, [x3]
	mov	x5, #44
	add	x5, x2, x5
	ldr	w6, [x5]
	mov	x5, #48
	add	x5, x2, x5
	ldr	w5, [x5]
	mov	x8, #52
	add	x8, x2, x8
	ldr	w8, [x8]
	mov	x11, #56
	add	x11, x2, x11
	ldr	w11, [x11]
	mov	x13, #60
	add	x2, x2, x13
	ldr	w2, [x2]
	mov	w13, #10
.L2:
	add	w1, w19, w1
	eor	w20, w5, w1
	mov	w5, #16
	lsl	w5, w20, w5
	mov	w21, #16
	lsr	w20, w20, w21
	eor	w5, w5, w20
	add	w9, w9, w5
	eor	w20, w19, w9
	mov	w19, #12
	lsl	w19, w20, w19
	mov	w21, #20
	lsr	w20, w20, w21
	eor	w19, w19, w20
	add	w1, w1, w19
	eor	w20, w5, w1
	mov	w5, #8
	lsl	w5, w20, w5
	mov	w21, #24
	lsr	w20, w20, w21
	eor	w5, w5, w20
	add	w9, w9, w5
	eor	w20, w19, w9
	mov	w19, #7
	lsl	w19, w20, w19
	mov	w21, #25
	lsr	w20, w20, w21
	eor	w19, w19, w20
	add	w4, w14, w4
	eor	w20, w8, w4
	mov	w8, #16
	lsl	w8, w20, w8
	mov	w21, #16
	lsr	w20, w20, w21
	eor	w8, w8, w20
	add	w12, w12, w8
	eor	w20, w14, w12
	mov	w14, #12
	lsl	w14, w20, w14
	mov	w21, #20
	lsr	w20, w20, w21
	eor	w14, w14, w20
	add	w4, w4, w14
	eor	w20, w8, w4
	mov	w8, #8
	lsl	w8, w20, w8
	mov	w21, #24
	lsr	w20, w20, w21
	eor	w8, w8, w20
	add	w12, w12, w8
	eor	w20, w14, w12
	mov	w14, #7
	lsl	w14, w20, w14
	mov	w21, #25
	lsr	w20, w20, w21
	eor	w14, w14, w20
	add	w7, w15, w7
	eor	w20, w11, w7
	mov	w11, #16
	lsl	w11, w20, w11
	mov	w21, #16
	lsr	w20, w20, w21
	eor	w11, w11, w20
	add	w3, w3, w11
	eor	w20, w15, w3
	mov	w15, #12
	lsl	w15, w20, w15
	mov	w21, #20
	lsr	w20, w20, w21
	eor	w15, w15, w20
	add	w7, w7, w15
	eor	w20, w11, w7
	mov	w11, #8
	lsl	w11, w20, w11
	mov	w21, #24
	lsr	w20, w20, w21
	eor	w11, w11, w20
	add	w3, w3, w11
	eor	w20, w15, w3
	mov	w15, #7
	lsl	w15, w20, w15
	mov	w21, #25
	lsr	w20, w20, w21
	eor	w15, w15, w20
	add	w10, w16, w10
	eor	w20, w2, w10
	mov	w2, #16
	lsl	w2, w20, w2
	mov	w21, #16
	lsr	w20, w20, w21
	eor	w2, w2, w20
	add	w6, w6, w2
	eor	w20, w16, w6
	mov	w16, #12
	lsl	w16, w20, w16
	mov	w21, #20
	lsr	w20, w20, w21
	eor	w16, w16, w20
	add	w10, w10, w16
	eor	w20, w2, w10
	mov	w2, #8
	lsl	w2, w20, w2
	mov	w21, #24
	lsr	w20, w20, w21
	eor	w2, w2, w20
	add	w6, w6, w2
	eor	w20, w16, w6
	mov	w16, #7
	lsl	w16, w20, w16
	mov	w21, #25
	lsr	w20, w20, w21
	eor	w16, w16, w20
	add	w1, w1, w14
	eor	w20, w2, w1
	mov	w2, #16
	lsl	w2, w20, w2
	mov	w21, #16
	lsr	w20, w20, w21
	eor	w2, w2, w20
	add	w3, w3, w2
	eor	w20, w14, w3
	mov	w14, #12
	lsl	w14, w20, w14
	mov	w21, #20
	lsr	w20, w20, w21
	eor	w14, w14, w20
	add	w1, w1, w14
	eor	w20, w2, w1
	mov	w2, #8
	lsl	w2, w20, w2
	mov	w21, #24
	lsr	w20, w20, w21
	eor	w2, w2, w20
	add	w3, w3, w2
	eor	w20, w14, w3
	mov	w14, #7
	lsl	w14, w20, w14
	mov	w21, #25
	lsr	w20, w20, w21
	eor	w14, w14, w20
	add	w4, w4, w15
	eor	w20, w5, w4
	mov	w5, #16
	lsl	w5, w20, w5
	mov	w21, #16
	lsr	w20, w20, w21
	eor	w5, w5, w20
	add	w6, w6, w5
	eor	w20, w15, w6
	mov	w15, #12
	lsl	w15, w20, w15
	mov	w21, #20
	lsr	w20, w20, w21
	eor	w15, w15, w20
	add	w4, w4, w15
	eor	w20, w5, w4
	mov	w5, #8
	lsl	w5, w20, w5
	mov	w21, #24
	lsr	w20, w20, w21
	eor	w5, w5, w20
	add	w6, w6, w5
	eor	w20, w15, w6
	mov	w15, #7
	lsl	w15, w20, w15
	mov	w21, #25
	lsr	w20, w20, w21
	eor	w15, w15, w20
	add	w7, w7, w16
	eor	w20, w8, w7
	mov	w8, #16
	lsl	w8, w20, w8
	mov	w21, #16
	lsr	w20, w20, w21
	eor	w8, w8, w20
	add	w9, w9, w8
	eor	w20, w16, w9
	mov	w16, #12
	lsl	w16, w20, w16
	mov	w21, #20
	lsr	w20, w20, w21
	eor	w16, w16, w20
	add	w7, w7, w16
	eor	w20, w8, w7
	mov	w8, #8
	lsl	w8, w20, w8
	mov	w21, #24
	lsr	w20, w20, w21
	eor	w8, w8, w20
	add	w9, w9, w8
	eor	w20, w16, w9
	mov	w16, #7
	lsl	w16, w20, w16
	mov	w21, #25
	lsr	w20, w20, w21
	eor	w16, w16, w20
	add	w10, w19, w10
	eor	w20, w11, w10
	mov	w11, #16
	lsl	w11, w20, w11
	mov	w21, #16
	lsr	w20, w20, w21
	eor	w11, w11, w20
	add	w12, w12, w11
	eor	w20, w19, w12
	mov	w19, #12
	lsl	w19, w20, w19
	mov	w21, #20
	lsr	w20, w20, w21
	eor	w19, w19, w20
	add	w10, w10, w19
	eor	w20, w11, w10
	mov	w11, #8
	lsl	w11, w20, w11
	mov	w21, #24
	lsr	w20, w20, w21
	eor	w11, w11, w20
	add	w12, w12, w11
	eor	w20, w19, w12
	mov	w19, #7
	lsl	w19, w20, w19
	mov	w21, #25
	lsr	w20, w20, w21
	eor	w19, w19, w20
	mov	w20, #10
	sub	w13, w13, w20
	cmp	w13, #0
	bne	.L2
	str	w1, [x0]
	mov	x1, #4
	add	x1, x0, x1
	str	w4, [x1]
	mov	x1, #8
	add	x1, x0, x1
	str	w7, [x1]
	mov	x1, #12
	add	x1, x0, x1
	str	w10, [x1]
	mov	x1, #16
	add	x1, x0, x1
	str	w19, [x1]
	mov	x1, #20
	add	x1, x0, x1
	str	w14, [x1]
	mov	x1, #24
	add	x1, x0, x1
	str	w15, [x1]
	mov	x1, #28
	add	x1, x0, x1
	str	w16, [x1]
	mov	x1, #32
	add	x1, x0, x1
	str	w9, [x1]
	mov	x1, #36
	add	x1, x0, x1
	str	w12, [x1]
	mov	x1, #40
	add	x1, x0, x1
	str	w3, [x1]
	mov	x1, #44
	add	x1, x0, x1
	str	w6, [x1]
	mov	x1, #48
	add	x1, x0, x1
	str	w5, [x1]
	mov	x1, #52
	add	x1, x0, x1
	str	w8, [x1]
	mov	x1, #56
	add	x1, x0, x1
	str	w11, [x1]
	mov	x1, #60
	add	x0, x0, x1
	str	w2, [x0]
	ldr	x19, [x29, 40]
	ldr	x20, [x29, 32]
	ldr	x21, [x29, 24]
	ldp	x29, x30, [sp], 48
	ret
.type chacha20_rounds_qbe, @function
.size chacha20_rounds_qbe, .-chacha20_rounds_qbe
/* end function chacha20_rounds_qbe */

.section .note.GNU-stack,"",@progbits
