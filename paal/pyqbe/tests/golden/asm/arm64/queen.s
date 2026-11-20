.text
.balign 16
.globl chk
chk:
	hint	#34
	sxtw	x2, w0
	lsl	x4, x2, #3
	sxtw	x2, w1
	lsl	x5, x2, #2
	movz	w3, #0
	movz	w2, #0
.L1:
	adrp	x6, glo1
	add	x6, x6, #:lo12:glo1
	ldr	w9, [x6]
	cmp	w3, w9
	bge	.L11
	adrp	x6, glo3
	add	x6, x6, #:lo12:glo3
	ldr	x7, [x6]
	add	x6, x7, x4
	ldr	x8, [x6]
	sxtw	x6, w3
	lsl	x10, x6, #2
	add	x8, x8, x10
	ldr	w8, [x8]
	add	w2, w8, w2
	lsl	x6, x6, #3
	add	x6, x7, x6
	ldr	x6, [x6]
	add	x6, x6, x5
	ldr	w6, [x6]
	add	w2, w2, w6
	add	w8, w0, w3
	cmp	w8, w9
	cset	w10, lt
	add	w6, w1, w3
	cmp	w6, w9
	cset	w12, lt
	sxtw	x8, w8
	lsl	x8, x8, #3
	sxtw	x6, w6
	lsl	x11, x6, #2
	tst	w10, w12
	beq	.L4
	add	x6, x7, x8
	ldr	x6, [x6]
	add	x6, x6, x11
	ldr	w6, [x6]
	add	w2, w2, w6
.L4:
	sub	w6, w1, w3
	cmp	w6, #0
	cset	w9, ge
	sxtw	x6, w6
	lsl	x6, x6, #2
	tst	w10, w9
	beq	.L6
	add	x8, x7, x8
	ldr	x8, [x8]
	add	x8, x8, x6
	ldr	w8, [x8]
	add	w2, w8, w2
.L6:
	sub	w8, w0, w3
	cmp	w8, #0
	cset	w10, ge
	sxtw	x8, w8
	lsl	x8, x8, #3
	tst	w12, w10
	beq	.L8
	add	x12, x7, x8
	ldr	x12, [x12]
	add	x11, x11, x12
	ldr	w11, [x11]
	add	w2, w11, w2
.L8:
	tst	w9, w10
	beq	.L10
	add	x7, x7, x8
	ldr	x7, [x7]
	add	x6, x6, x7
	ldr	w6, [x6]
	add	w2, w6, w2
.L10:
	add	w3, w3, #1
	b	.L1
.L11:
	mov	w0, w2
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
	stp	x20, x19, [x29, #48]
	stp	x22, x21, [x29, #32]
	str	x23, [x29, 24]
	mov	w19, w0
	adrp	x0, glo1
	add	x0, x0, #:lo12:glo1
	ldr	w0, [x0]
	cmp	w19, w0
	beq	.L20
	sxtw	x0, w19
	lsl	x20, x0, #2
	add	w22, w19, #1
	movz	w21, #0
.L15:
	adrp	x0, glo1
	add	x0, x0, #:lo12:glo1
	ldr	w0, [x0]
	cmp	w21, w0
	bge	.L19
	mov	w1, w19
	mov	w0, w21
	bl	chk
	cbnz	w0, .L18
	adrp	x0, glo3
	add	x0, x0, #:lo12:glo3
	ldr	x0, [x0]
	sxtw	x1, w21
	lsl	x23, x1, #3
	add	x0, x0, x23
	ldr	x0, [x0]
	add	x1, x0, x20
	ldr	w0, [x1]
	add	w0, w0, #1
	str	w0, [x1]
	mov	w0, w22
	bl	go
	adrp	x0, glo3
	add	x0, x0, #:lo12:glo3
	ldr	x0, [x0]
	add	x0, x23, x0
	ldr	x0, [x0]
	add	x1, x20, x0
	ldr	w0, [x1]
	sub	w0, w0, #1
	str	w0, [x1]
.L18:
	add	w21, w21, #1
	b	.L15
.L19:
	movz	w0, #0
	b	.L21
.L20:
	adrp	x0, glo2
	add	x0, x0, #:lo12:glo2
	ldr	w0, [x0]
	add	w0, w0, #1
	adrp	x1, glo2
	add	x1, x1, #:lo12:glo2
	str	w0, [x1]
	movz	w0, #0
.L21:
	ldp	x20, x19, [x29, #48]
	ldp	x22, x21, [x29, #32]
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
	movz	w19, #0
.L23:
	adrp	x0, glo1
	add	x0, x0, #:lo12:glo1
	ldr	w0, [x0]
	cmp	w19, w0
	bge	.L25
	mov	w1, #4
	bl	calloc
	adrp	x1, glo3
	add	x1, x1, #:lo12:glo3
	ldr	x1, [x1]
	sxtw	x2, w19
	lsl	x2, x2, #3
	add	x1, x1, x2
	str	x0, [x1]
	add	w19, w19, #1
	b	.L23
.L25:
	movz	w0, #0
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
