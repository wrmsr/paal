.text
.balign 16
mandel:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	adrp	x0, ".Lfp1"
	add	x0, x0, #:lo12:".Lfp1"
	ldr	d2, [x0]
	fsub	d3, d1, d2
	adrp	x0, ".Lfp0"
	add	x0, x0, #:lo12:".Lfp0"
	ldr	d2, [x0]
	adrp	x0, ".Lfp0"
	add	x0, x0, #:lo12:".Lfp0"
	ldr	d1, [x0]
	mov	w0, #0
.L2:
	mov	w1, w0
	mov	w0, #1
	add	w0, w1, w0
	fmov	d4, d1
	fmul	d1, d1, d1
	fmul	d5, d2, d2
	fadd	d6, d1, d5
	adrp	x2, ".Lfp2"
	add	x2, x2, #:lo12:".Lfp2"
	ldr	d7, [x2]
	fcmpe	d6, d7
	bgt	.L5
	fsub	d1, d1, d5
	fadd	d1, d3, d1
	fmul	d2, d4, d2
	fadd	d2, d2, d2
	fadd	d2, d0, d2
	cmp	w0, #1000
	ble	.L2
	mov	w0, #0
	b	.L7
.L5:
	mov	w0, w1
	mov	w1, #1
	add	w0, w0, w1
.L7:
	ldp	x29, x30, [sp], 16
	ret
.type mandel, @function
.size mandel, .-mandel
/* end function mandel */

.text
.balign 16
.globl main
main:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	str	d8, [x29, 24]
	str	d9, [x29, 16]
	adrp	x0, ".Lfp3"
	add	x0, x0, #:lo12:".Lfp3"
	ldr	d0, [x0]
	fmov	d9, d0
.L10:
	adrp	x0, ".Lfp3"
	add	x0, x0, #:lo12:".Lfp3"
	ldr	d0, [x0]
	fmov	d8, d0
.L12:
	fmov	d1, d9
	fmov	d0, d8
	bl	mandel
	cmp	w0, #0
	bne	.L14
	mov	w0, #42
	bl	putchar
	b	.L15
.L14:
	mov	w0, #32
	bl	putchar
.L15:
	adrp	x0, ".Lfp5"
	add	x0, x0, #:lo12:".Lfp5"
	ldr	d0, [x0]
	fadd	d8, d8, d0
	adrp	x0, ".Lfp4"
	add	x0, x0, #:lo12:".Lfp4"
	ldr	d0, [x0]
	fcmpe	d8, d0
	ble	.L12
	mov	w0, #10
	bl	putchar
	adrp	x0, ".Lfp5"
	add	x0, x0, #:lo12:".Lfp5"
	ldr	d0, [x0]
	fadd	d9, d9, d0
	adrp	x0, ".Lfp4"
	add	x0, x0, #:lo12:".Lfp4"
	ldr	d0, [x0]
	fcmpe	d9, d0
	ble	.L10
	mov	w0, #0
	ldr	d8, [x29, 24]
	ldr	d9, [x29, 16]
	ldp	x29, x30, [sp], 32
	ret
.type main, @function
.size main, .-main
/* end function main */

/* floating point constants */
.section .rodata
.p2align 3
.Lfp0:
	.quad 0 /* 0.000000 */

.section .rodata
.p2align 3
.Lfp1:
	.quad 4602678819172646912 /* 0.500000 */

.section .rodata
.p2align 3
.Lfp2:
	.quad 4625196817309499392 /* 16.000000 */

.section .rodata
.p2align 3
.Lfp3:
	.quad -4616189618054758400 /* -1.000000 */

.section .rodata
.p2align 3
.Lfp4:
	.quad 4607182418800017408 /* 1.000000 */

.section .rodata
.p2align 3
.Lfp5:
	.quad 4584772507054221820 /* 0.032000 */

.section .note.GNU-stack,"",@progbits
