.text
.balign 16
.globl qbeprint0
qbeprint0:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -80]!
	mov	x29, sp
	str	x19, [x29, 72]
	movz	w1, #25637
	movk	w1, #0x20, lsl #16
	str	w1, [x29, 24]
	movz	w1, #26405
	movk	w1, #0x20, lsl #16
	str	w1, [x29, 20]
	str	wzr, [x29, 28]
	add	x19, x0, #1
	mov	w0, #-128
	str	w0, [x29, 60]
	mov	w0, #-56
	str	w0, [x29, 56]
	add	x0, x29, #80
	add	x1, x0, #192
	str	x1, [x29, 48]
	add	x1, x0, #64
	str	x1, [x29, 40]
	add	x0, x0, #192
	str	x0, [x29, 32]
.L1:
	ldrsb	w0, [x19]
	cbz	w0, .L11
	add	x19, x19, #3
	cmp	w0, #103
	beq	.L7
	ldrsw	x1, [x29, 56]
	tbnz	w1, #31, .L5
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L6
.L5:
	ldr	x0, [x29, 40]
	add	x0, x0, x1
	add	w1, w1, #8
	str	w1, [x29, 56]
.L6:
	ldr	w1, [x0]
	add	x0, x29, #24
	bl	printf
	b	.L1
.L7:
	ldrsw	x1, [x29, 60]
	tbnz	w1, #31, .L9
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L10
.L9:
	ldr	x0, [x29, 48]
	add	x0, x0, x1
	add	w1, w1, #16
	str	w1, [x29, 60]
.L10:
	ldr	d0, [x0]
	add	x0, x29, #20
	bl	printf
	b	.L1
.L11:
	add	x0, x29, #28
	bl	puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 272
	ret
.type qbeprint0, @function
.size qbeprint0, .-qbeprint0
/* end function qbeprint0 */

.text
.balign 16
.globl qbecall0
qbecall0:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	mov	w1, #-128
	str	w1, [x29, 44]
	mov	w1, #-56
	str	w1, [x29, 40]
	add	x1, x29, #48
	add	x2, x1, #192
	str	x2, [x29, 32]
	add	x2, x1, #64
	str	x2, [x29, 24]
	add	x1, x1, #192
	str	x1, [x29, 16]
	add	x1, x29, #16
	bl	print
	ldp	x29, x30, [sp], 240
	ret
.type qbecall0, @function
.size qbecall0, .-qbecall0
/* end function qbecall0 */

.text
.balign 16
.globl qbeprint1
qbeprint1:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -80]!
	mov	x29, sp
	str	x19, [x29, 72]
	movz	w0, #25637
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 24]
	movz	w0, #26405
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 20]
	str	wzr, [x29, 28]
	add	x19, x1, #1
	mov	w0, #-128
	str	w0, [x29, 60]
	mov	w0, #-48
	str	w0, [x29, 56]
	add	x0, x29, #80
	add	x1, x0, #192
	str	x1, [x29, 48]
	add	x1, x0, #64
	str	x1, [x29, 40]
	add	x0, x0, #192
	str	x0, [x29, 32]
.L14:
	ldrsb	w0, [x19]
	cbz	w0, .L24
	add	x19, x19, #3
	cmp	w0, #103
	beq	.L20
	ldrsw	x1, [x29, 56]
	tbnz	w1, #31, .L18
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L19
.L18:
	ldr	x0, [x29, 40]
	add	x0, x0, x1
	add	w1, w1, #8
	str	w1, [x29, 56]
.L19:
	ldr	w1, [x0]
	add	x0, x29, #24
	bl	printf
	b	.L14
.L20:
	ldrsw	x1, [x29, 60]
	tbnz	w1, #31, .L22
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L23
.L22:
	ldr	x0, [x29, 48]
	add	x0, x0, x1
	add	w1, w1, #16
	str	w1, [x29, 60]
.L23:
	ldr	d0, [x0]
	add	x0, x29, #20
	bl	printf
	b	.L14
.L24:
	add	x0, x29, #28
	bl	puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 272
	ret
.type qbeprint1, @function
.size qbeprint1, .-qbeprint1
/* end function qbeprint1 */

.text
.balign 16
.globl qbecall1
qbecall1:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	mov	x0, x1
	mov	w1, #-128
	str	w1, [x29, 44]
	mov	w1, #-48
	str	w1, [x29, 40]
	add	x1, x29, #48
	add	x2, x1, #192
	str	x2, [x29, 32]
	add	x2, x1, #64
	str	x2, [x29, 24]
	add	x1, x1, #192
	str	x1, [x29, 16]
	add	x1, x29, #16
	bl	print
	ldp	x29, x30, [sp], 240
	ret
.type qbecall1, @function
.size qbecall1, .-qbecall1
/* end function qbecall1 */

.text
.balign 16
.globl qbeprint2
qbeprint2:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -80]!
	mov	x29, sp
	str	x19, [x29, 72]
	movz	w1, #25637
	movk	w1, #0x20, lsl #16
	str	w1, [x29, 24]
	movz	w1, #26405
	movk	w1, #0x20, lsl #16
	str	w1, [x29, 20]
	str	wzr, [x29, 28]
	add	x19, x0, #1
	mov	w0, #-112
	str	w0, [x29, 60]
	mov	w0, #-56
	str	w0, [x29, 56]
	add	x0, x29, #80
	add	x1, x0, #192
	str	x1, [x29, 48]
	add	x1, x0, #64
	str	x1, [x29, 40]
	add	x0, x0, #192
	str	x0, [x29, 32]
.L27:
	ldrsb	w0, [x19]
	cbz	w0, .L37
	add	x19, x19, #3
	cmp	w0, #103
	beq	.L33
	ldrsw	x1, [x29, 56]
	tbnz	w1, #31, .L31
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L32
.L31:
	ldr	x0, [x29, 40]
	add	x0, x0, x1
	add	w1, w1, #8
	str	w1, [x29, 56]
.L32:
	ldr	w1, [x0]
	add	x0, x29, #24
	bl	printf
	b	.L27
.L33:
	ldrsw	x1, [x29, 60]
	tbnz	w1, #31, .L35
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L36
.L35:
	ldr	x0, [x29, 48]
	add	x0, x0, x1
	add	w1, w1, #16
	str	w1, [x29, 60]
.L36:
	ldr	d0, [x0]
	add	x0, x29, #20
	bl	printf
	b	.L27
.L37:
	add	x0, x29, #28
	bl	puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 272
	ret
.type qbeprint2, @function
.size qbeprint2, .-qbeprint2
/* end function qbeprint2 */

.text
.balign 16
.globl qbecall2
qbecall2:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	mov	w1, #-112
	str	w1, [x29, 44]
	mov	w1, #-56
	str	w1, [x29, 40]
	add	x1, x29, #48
	add	x2, x1, #192
	str	x2, [x29, 32]
	add	x2, x1, #64
	str	x2, [x29, 24]
	add	x1, x1, #192
	str	x1, [x29, 16]
	add	x1, x29, #16
	bl	print
	ldp	x29, x30, [sp], 240
	ret
.type qbecall2, @function
.size qbecall2, .-qbecall2
/* end function qbecall2 */

.text
.balign 16
.globl qbeprint3
qbeprint3:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -80]!
	mov	x29, sp
	str	x19, [x29, 72]
	movz	w0, #25637
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 24]
	movz	w0, #26405
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 20]
	str	wzr, [x29, 28]
	add	x19, x4, #1
	mov	w0, #-128
	str	w0, [x29, 60]
	mov	w0, #-24
	str	w0, [x29, 56]
	add	x0, x29, #80
	add	x1, x0, #192
	str	x1, [x29, 48]
	add	x1, x0, #64
	str	x1, [x29, 40]
	add	x0, x0, #192
	str	x0, [x29, 32]
.L40:
	ldrsb	w0, [x19]
	cbz	w0, .L50
	add	x19, x19, #3
	cmp	w0, #103
	beq	.L46
	ldrsw	x1, [x29, 56]
	tbnz	w1, #31, .L44
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L45
.L44:
	ldr	x0, [x29, 40]
	add	x0, x0, x1
	add	w1, w1, #8
	str	w1, [x29, 56]
.L45:
	ldr	w1, [x0]
	add	x0, x29, #24
	bl	printf
	b	.L40
.L46:
	ldrsw	x1, [x29, 60]
	tbnz	w1, #31, .L48
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L49
.L48:
	ldr	x0, [x29, 48]
	add	x0, x0, x1
	add	w1, w1, #16
	str	w1, [x29, 60]
.L49:
	ldr	d0, [x0]
	add	x0, x29, #20
	bl	printf
	b	.L40
.L50:
	add	x0, x29, #28
	bl	puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 272
	ret
.type qbeprint3, @function
.size qbeprint3, .-qbeprint3
/* end function qbeprint3 */

.text
.balign 16
.globl qbecall3
qbecall3:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	mov	x0, x4
	mov	w1, #-128
	str	w1, [x29, 44]
	mov	w1, #-24
	str	w1, [x29, 40]
	add	x1, x29, #48
	add	x2, x1, #192
	str	x2, [x29, 32]
	add	x2, x1, #64
	str	x2, [x29, 24]
	add	x1, x1, #192
	str	x1, [x29, 16]
	add	x1, x29, #16
	bl	print
	ldp	x29, x30, [sp], 240
	ret
.type qbecall3, @function
.size qbecall3, .-qbecall3
/* end function qbecall3 */

.text
.balign 16
.globl qbeprint4
qbeprint4:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -80]!
	mov	x29, sp
	str	x19, [x29, 72]
	movz	w1, #25637
	movk	w1, #0x20, lsl #16
	str	w1, [x29, 24]
	movz	w1, #26405
	movk	w1, #0x20, lsl #16
	str	w1, [x29, 20]
	str	wzr, [x29, 28]
	add	x19, x0, #1
	mov	w0, #-32
	str	w0, [x29, 60]
	mov	w0, #-56
	str	w0, [x29, 56]
	add	x0, x29, #80
	add	x1, x0, #192
	str	x1, [x29, 48]
	add	x1, x0, #64
	str	x1, [x29, 40]
	add	x0, x0, #192
	str	x0, [x29, 32]
.L53:
	ldrsb	w0, [x19]
	cbz	w0, .L63
	add	x19, x19, #3
	cmp	w0, #103
	beq	.L59
	ldrsw	x1, [x29, 56]
	tbnz	w1, #31, .L57
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L58
.L57:
	ldr	x0, [x29, 40]
	add	x0, x0, x1
	add	w1, w1, #8
	str	w1, [x29, 56]
.L58:
	ldr	w1, [x0]
	add	x0, x29, #24
	bl	printf
	b	.L53
.L59:
	ldrsw	x1, [x29, 60]
	tbnz	w1, #31, .L61
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L62
.L61:
	ldr	x0, [x29, 48]
	add	x0, x0, x1
	add	w1, w1, #16
	str	w1, [x29, 60]
.L62:
	ldr	d0, [x0]
	add	x0, x29, #20
	bl	printf
	b	.L53
.L63:
	add	x0, x29, #28
	bl	puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 272
	ret
.type qbeprint4, @function
.size qbeprint4, .-qbeprint4
/* end function qbeprint4 */

.text
.balign 16
.globl qbecall4
qbecall4:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	mov	w1, #-32
	str	w1, [x29, 44]
	mov	w1, #-56
	str	w1, [x29, 40]
	add	x1, x29, #48
	add	x2, x1, #192
	str	x2, [x29, 32]
	add	x2, x1, #64
	str	x2, [x29, 24]
	add	x1, x1, #192
	str	x1, [x29, 16]
	add	x1, x29, #16
	bl	print
	ldp	x29, x30, [sp], 240
	ret
.type qbecall4, @function
.size qbecall4, .-qbecall4
/* end function qbecall4 */

.text
.balign 16
.globl qbeprint5
qbeprint5:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -80]!
	mov	x29, sp
	str	x19, [x29, 72]
	movz	w0, #25637
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 24]
	movz	w0, #26405
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 20]
	str	wzr, [x29, 28]
	add	x19, x5, #1
	mov	w0, #-16
	str	w0, [x29, 60]
	mov	w0, #-16
	str	w0, [x29, 56]
	add	x0, x29, #80
	add	x1, x0, #192
	str	x1, [x29, 48]
	add	x1, x0, #64
	str	x1, [x29, 40]
	add	x0, x0, #192
	str	x0, [x29, 32]
.L66:
	ldrsb	w0, [x19]
	cbz	w0, .L76
	add	x19, x19, #3
	cmp	w0, #103
	beq	.L72
	ldrsw	x1, [x29, 56]
	tbnz	w1, #31, .L70
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L71
.L70:
	ldr	x0, [x29, 40]
	add	x0, x0, x1
	add	w1, w1, #8
	str	w1, [x29, 56]
.L71:
	ldr	w1, [x0]
	add	x0, x29, #24
	bl	printf
	b	.L66
.L72:
	ldrsw	x1, [x29, 60]
	tbnz	w1, #31, .L74
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L75
.L74:
	ldr	x0, [x29, 48]
	add	x0, x0, x1
	add	w1, w1, #16
	str	w1, [x29, 60]
.L75:
	ldr	d0, [x0]
	add	x0, x29, #20
	bl	printf
	b	.L66
.L76:
	add	x0, x29, #28
	bl	puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 272
	ret
.type qbeprint5, @function
.size qbeprint5, .-qbeprint5
/* end function qbeprint5 */

.text
.balign 16
.globl qbecall5
qbecall5:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	mov	x0, x5
	mov	w1, #-16
	str	w1, [x29, 44]
	mov	w1, #-16
	str	w1, [x29, 40]
	add	x1, x29, #48
	add	x2, x1, #192
	str	x2, [x29, 32]
	add	x2, x1, #64
	str	x2, [x29, 24]
	add	x1, x1, #192
	str	x1, [x29, 16]
	add	x1, x29, #16
	bl	print
	ldp	x29, x30, [sp], 240
	ret
.type qbecall5, @function
.size qbecall5, .-qbecall5
/* end function qbecall5 */

.text
.balign 16
.globl qbeprint6
qbeprint6:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -80]!
	mov	x29, sp
	str	x19, [x29, 72]
	ldr	x8, [x29, 304]
	movz	w0, #25637
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 24]
	movz	w0, #26405
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 20]
	str	wzr, [x29, 28]
	add	x19, x8, #1
	str	wzr, [x29, 60]
	str	wzr, [x29, 56]
	add	x0, x29, #80
	add	x1, x0, #192
	str	x1, [x29, 48]
	add	x1, x0, #64
	str	x1, [x29, 40]
	add	x0, x0, #232
	str	x0, [x29, 32]
.L79:
	ldrsb	w0, [x19]
	cbz	w0, .L89
	add	x19, x19, #3
	cmp	w0, #103
	beq	.L85
	ldrsw	x1, [x29, 56]
	tbnz	w1, #31, .L83
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L84
.L83:
	ldr	x0, [x29, 40]
	add	x0, x0, x1
	add	w1, w1, #8
	str	w1, [x29, 56]
.L84:
	ldr	w1, [x0]
	add	x0, x29, #24
	bl	printf
	b	.L79
.L85:
	ldrsw	x1, [x29, 60]
	tbnz	w1, #31, .L87
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L88
.L87:
	ldr	x0, [x29, 48]
	add	x0, x0, x1
	add	w1, w1, #16
	str	w1, [x29, 60]
.L88:
	ldr	d0, [x0]
	add	x0, x29, #20
	bl	printf
	b	.L79
.L89:
	add	x0, x29, #28
	bl	puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 272
	ret
.type qbeprint6, @function
.size qbeprint6, .-qbeprint6
/* end function qbeprint6 */

.text
.balign 16
.globl qbecall6
qbecall6:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	ldr	x8, [x29, 272]
	str	wzr, [x29, 44]
	str	wzr, [x29, 40]
	add	x0, x29, #48
	add	x1, x0, #192
	str	x1, [x29, 32]
	add	x1, x0, #64
	str	x1, [x29, 24]
	add	x0, x0, #232
	str	x0, [x29, 16]
	add	x1, x29, #16
	mov	x0, x8
	bl	print
	ldp	x29, x30, [sp], 240
	ret
.type qbecall6, @function
.size qbecall6, .-qbecall6
/* end function qbecall6 */

.text
.balign 16
.globl qbeprint7
qbeprint7:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -80]!
	mov	x29, sp
	str	x19, [x29, 72]
	ldr	x8, [x29, 280]
	movz	w0, #25637
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 24]
	movz	w0, #26405
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 20]
	str	wzr, [x29, 28]
	add	x19, x8, #1
	mov	w0, #-128
	str	w0, [x29, 60]
	str	wzr, [x29, 56]
	add	x0, x29, #80
	add	x1, x0, #192
	str	x1, [x29, 48]
	add	x1, x0, #64
	str	x1, [x29, 40]
	add	x0, x0, #208
	str	x0, [x29, 32]
.L92:
	ldrsb	w0, [x19]
	cbz	w0, .L102
	add	x19, x19, #3
	cmp	w0, #103
	beq	.L98
	ldrsw	x1, [x29, 56]
	tbnz	w1, #31, .L96
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L97
.L96:
	ldr	x0, [x29, 40]
	add	x0, x0, x1
	add	w1, w1, #8
	str	w1, [x29, 56]
.L97:
	ldr	w1, [x0]
	add	x0, x29, #24
	bl	printf
	b	.L92
.L98:
	ldrsw	x1, [x29, 60]
	tbnz	w1, #31, .L100
	ldr	x0, [x29, 32]
	add	x1, x0, #8
	str	x1, [x29, 32]
	b	.L101
.L100:
	ldr	x0, [x29, 48]
	add	x0, x0, x1
	add	w1, w1, #16
	str	w1, [x29, 60]
.L101:
	ldr	d0, [x0]
	add	x0, x29, #20
	bl	printf
	b	.L92
.L102:
	add	x0, x29, #28
	bl	puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 272
	ret
.type qbeprint7, @function
.size qbeprint7, .-qbeprint7
/* end function qbeprint7 */

.text
.balign 16
.globl qbecall7
qbecall7:
	hint	#34
	str	q7, [sp, -16]!
	str	q6, [sp, -16]!
	str	q5, [sp, -16]!
	str	q4, [sp, -16]!
	str	q3, [sp, -16]!
	str	q2, [sp, -16]!
	str	q1, [sp, -16]!
	str	q0, [sp, -16]!
	stp	x6, x7, [sp, -16]!
	stp	x4, x5, [sp, -16]!
	stp	x2, x3, [sp, -16]!
	stp	x0, x1, [sp, -16]!
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	ldr	x8, [x29, 248]
	mov	w0, #-128
	str	w0, [x29, 44]
	str	wzr, [x29, 40]
	add	x0, x29, #48
	add	x1, x0, #192
	str	x1, [x29, 32]
	add	x1, x0, #64
	str	x1, [x29, 24]
	add	x0, x0, #208
	str	x0, [x29, 16]
	add	x1, x29, #16
	mov	x0, x8
	bl	print
	ldp	x29, x30, [sp], 240
	ret
.type qbecall7, @function
.size qbecall7, .-qbecall7
/* end function qbecall7 */

.section .note.GNU-stack,"",@progbits
