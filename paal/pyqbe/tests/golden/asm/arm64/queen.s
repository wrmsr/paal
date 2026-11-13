.text
.balign 16
.globl chk
chk:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	sxtw	x2, w0
	mov	x3, #8
	mul	x4, x2, x3
	sxtw	x2, w1
	mov	x3, #4
	mul	x5, x2, x3
	mov	w3, #0
	mov	w2, #0
.L2:
	adrp	x6, glo1
	add	x6, x6, #:lo12:glo1
	ldr	w6, [x6]
	cmp	w3, w6
	bge	.L12
	adrp	x7, glo3
	add	x7, x7, #:lo12:glo3
	ldr	x7, [x7]
	add	x8, x7, x4
	ldr	x9, [x8]
	sxtw	x8, w3
	mov	x10, #4
	mul	x10, x8, x10
	add	x9, x9, x10
	ldr	w9, [x9]
	add	w2, w9, w2
	mov	x9, #8
	mul	x8, x8, x9
	add	x8, x7, x8
	ldr	x8, [x8]
	add	x8, x8, x5
	ldr	w8, [x8]
	add	w2, w2, w8
	add	w8, w0, w3
	cmp	w8, w6
	cset	w13, lt
	add	w10, w1, w3
	cmp	w10, w6
	cset	w9, lt
	and	w6, w13, w9
	sxtw	x11, w8
	mov	x8, #8
	mul	x8, x11, x8
	sxtw	x10, w10
	mov	x12, #4
	mul	x12, x10, x12
	cmp	w6, #0
	beq	.L5
	add	x6, x7, x8
	ldr	x6, [x6]
	add	x6, x6, x12
	ldr	w6, [x6]
	add	w2, w2, w6
.L5:
	sub	w6, w1, w3
	cmp	w6, #0
	cset	w10, ge
	and	w13, w13, w10
	sxtw	x6, w6
	mov	x14, #4
	mul	x6, x6, x14
	cmp	w13, #0
	beq	.L7
	add	x8, x7, x8
	ldr	x8, [x8]
	add	x8, x8, x6
	ldr	w8, [x8]
	add	w2, w8, w2
.L7:
	sub	w8, w0, w3
	cmp	w8, #0
	cset	w11, ge
	and	w13, w9, w11
	sxtw	x9, w8
	mov	x8, #8
	mul	x8, x9, x8
	cmp	w13, #0
	beq	.L9
	add	x13, x7, x8
	ldr	x13, [x13]
	add	x12, x12, x13
	ldr	w12, [x12]
	add	w2, w12, w2
.L9:
	and	w10, w10, w11
	cmp	w10, #0
	beq	.L11
	add	x7, x7, x8
	ldr	x7, [x7]
	add	x6, x6, x7
	ldr	w6, [x6]
	add	w2, w6, w2
.L11:
	mov	w6, #1
	add	w3, w3, w6
	b	.L2
.L12:
	mov	w0, w2
	ldp	x29, x30, [sp], 16
	ret
.type chk, @function
.size chk, .-chk
/* end function chk */

.text
.balign 16
.globl go
go:
	hint	#34
	stp	x29, x30, [sp, -64]!
	mov	x29, sp
	str	x19, [x29, 56]
	str	x20, [x29, 48]
	str	x21, [x29, 40]
	str	x22, [x29, 32]
	str	x23, [x29, 24]
	adrp	x1, glo1
	add	x1, x1, #:lo12:glo1
	ldr	w1, [x1]
	cmp	w0, w1
	beq	.L22
	sxtw	x1, w0
	mov	x2, #4
	mul	x19, x1, x2
	mov	w1, #1
	add	w21, w0, w1
	mov	w20, #0
.L17:
	adrp	x1, glo1
	add	x1, x1, #:lo12:glo1
	ldr	w1, [x1]
	cmp	w20, w1
	bge	.L21
	mov	w1, w0
	mov	w22, w0
	mov	w0, w20
	bl	chk
	mov	w1, w0
	mov	w0, w22
	cmp	w1, #0
	bne	.L20
	adrp	x1, glo3
	add	x1, x1, #:lo12:glo3
	ldr	x1, [x1]
	sxtw	x2, w20
	mov	x3, #8
	mul	x22, x2, x3
	add	x1, x1, x22
	ldr	x1, [x1]
	add	x2, x1, x19
	ldr	w1, [x2]
	mov	w3, #1
	add	w1, w1, w3
	str	w1, [x2]
	mov	w23, w0
	mov	w0, w21
	bl	go
	mov	w0, w23
	adrp	x1, glo3
	add	x1, x1, #:lo12:glo3
	ldr	x1, [x1]
	add	x1, x22, x1
	ldr	x1, [x1]
	add	x2, x19, x1
	ldr	w1, [x2]
	mov	w3, #1
	sub	w1, w1, w3
	str	w1, [x2]
.L20:
	mov	w1, #1
	add	w20, w20, w1
	b	.L17
.L21:
	mov	w0, #0
	b	.L23
.L22:
	adrp	x0, glo2
	add	x0, x0, #:lo12:glo2
	ldr	w0, [x0]
	mov	w1, #1
	add	w0, w0, w1
	adrp	x1, glo2
	add	x1, x1, #:lo12:glo2
	str	w0, [x1]
	mov	w0, #0
.L23:
	ldr	x19, [x29, 56]
	ldr	x20, [x29, 48]
	ldr	x21, [x29, 40]
	ldr	x22, [x29, 32]
	ldr	x23, [x29, 24]
	ldp	x29, x30, [sp], 64
	ret
.type go, @function
.size go, .-go
/* end function go */

.text
.balign 16
.globl main
main:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	str	x19, [x29, 24]
	adrp	x1, glo1
	add	x1, x1, #:lo12:glo1
	mov	w0, #8
	str	w0, [x1]
	mov	w1, #8
	mov	w0, #8
	bl	calloc
	adrp	x1, glo3
	add	x1, x1, #:lo12:glo3
	str	x0, [x1]
	mov	w19, #0
.L26:
	adrp	x0, glo1
	add	x0, x0, #:lo12:glo1
	ldr	w0, [x0]
	cmp	w19, w0
	bge	.L28
	mov	w1, #4
	bl	calloc
	adrp	x1, glo3
	add	x1, x1, #:lo12:glo3
	ldr	x1, [x1]
	sxtw	x2, w19
	mov	x3, #8
	mul	x2, x2, x3
	add	x1, x1, x2
	str	x0, [x1]
	mov	w0, #1
	add	w19, w19, w0
	b	.L26
.L28:
	mov	w0, #0
	bl	go
	adrp	x0, glo2
	add	x0, x0, #:lo12:glo2
	ldr	w0, [x0]
	cmp	w0, #92
	cset	w0, ne
	ldr	x19, [x29, 24]
	ldp	x29, x30, [sp], 32
	ret
.type main, @function
.size main, .-main
/* end function main */

.data
.balign 8
glo1:
	.int 0
/* end data */

.data
.balign 8
glo2:
	.int 0
/* end data */

.data
.balign 8
glo3:
	.quad 0
/* end data */

.section .note.GNU-stack,"",@progbits
