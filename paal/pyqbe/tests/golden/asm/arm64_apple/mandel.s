.text
.balign 4
_mandel:
	hint	#34
	adrp	x0, "Lfp0"@page
	add	x0, x0, "Lfp0"@pageoff
	ldr	d2, [x0]
	fsub	d3, d1, d2
	fmov	d2, xzr
	fmov	d4, xzr
	movz	w0, #0
L1:
	mov	w1, w0
	add	w0, w0, #1
	fmul	d1, d4, d4
	fmul	d5, d2, d2
	fadd	d6, d1, d5
	adrp	x2, "Lfp1"@page
	add	x2, x2, "Lfp1"@pageoff
	ldr	d7, [x2]
	fcmpe	d6, d7
	bgt	L5
	fsub	d1, d1, d5
	fadd	d1, d3, d1
	fmul	d2, d4, d2
	fadd	d2, d2, d2
	fadd	d2, d0, d2
	cmp	w0, #1000
	bgt	L4
	fmov	d4, d1
	b	L1
L4:
	movz	w0, #0
	b	L6
L5:
	mov	w0, w1
	add	w0, w0, #1
L6:
	ret
/* end function mandel */

.text
.balign 4
.globl _main
_main:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	stp	d9, d8, [x29, #16]
	adrp	x0, "Lfp2"@page
	add	x0, x0, "Lfp2"@pageoff
	ldr	d9, [x0]
L8:
	adrp	x0, "Lfp2"@page
	add	x0, x0, "Lfp2"@pageoff
	ldr	d8, [x0]
L9:
	fmov	d1, d9
	fmov	d0, d8
	bl	_mandel
	cbnz	w0, L11
	movz	w0, #42
	bl	_putchar
	b	L12
L11:
	mov	w0, #32
	bl	_putchar
L12:
	adrp	x0, "Lfp4"@page
	add	x0, x0, "Lfp4"@pageoff
	ldr	d0, [x0]
	fadd	d8, d8, d0
	adrp	x0, "Lfp3"@page
	add	x0, x0, "Lfp3"@pageoff
	ldr	d0, [x0]
	fcmpe	d8, d0
	ble	L9
	movz	w0, #10
	bl	_putchar
	adrp	x0, "Lfp4"@page
	add	x0, x0, "Lfp4"@pageoff
	ldr	d0, [x0]
	fadd	d9, d9, d0
	adrp	x0, "Lfp3"@page
	add	x0, x0, "Lfp3"@pageoff
	ldr	d0, [x0]
	fcmpe	d9, d0
	ble	L8
	movz	w0, #0
	ldp	d9, d8, [x29, #16]
	ldp	x29, x30, [sp], 32
	ret
/* end function main */

/* floating point constants */
.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp0:
	.quad 4602678819172646912 /* 0.500000 */

.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp1:
	.quad 4625196817309499392 /* 16.000000 */

.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp2:
	.quad -4616189618054758400 /* -1.000000 */

.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp3:
	.quad 4607182418800017408 /* 1.000000 */

.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp4:
	.quad 4584772507054221820 /* 0.032000 */

