.text
.balign 4
.globl _qbeprint0
_qbeprint0:
	hint	#34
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
	add	x0, x29, #80
	add	x0, x0, #0
	str	x0, [x29, 32]
L1:
	ldrsb	w0, [x19]
	cbz	w0, L5
	add	x19, x19, #3
	cmp	w0, #103
	beq	L4
	ldr	x1, [x29, 32]
	ldr	w0, [x1]
	add	x1, x1, #8
	str	x1, [x29, 32]
	sub	sp, sp, #16
	add	x1, sp, #0
	str	w0, [x1]
	add	x0, x29, #24
	bl	_printf
	add	sp, sp, #16
	b	L1
L4:
	ldr	x0, [x29, 32]
	ldr	d0, [x0]
	add	x0, x0, #8
	str	x0, [x29, 32]
	sub	sp, sp, #16
	add	x0, sp, #0
	str	d0, [x0]
	add	x0, x29, #20
	bl	_printf
	add	sp, sp, #16
	b	L1
L5:
	add	x0, x29, #28
	bl	_puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 80
	ret
/* end function qbeprint0 */

.text
.balign 4
.globl _qbecall0
_qbecall0:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	add	x1, x29, #48
	add	x1, x1, #0
	str	x1, [x29, 16]
	add	x1, x29, #16
	bl	_print
	ldp	x29, x30, [sp], 48
	ret
/* end function qbecall0 */

.text
.balign 4
.globl _qbeprint1
_qbeprint1:
	hint	#34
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
	add	x0, x29, #80
	add	x0, x0, #0
	str	x0, [x29, 32]
L8:
	ldrsb	w0, [x19]
	cbz	w0, L12
	add	x19, x19, #3
	cmp	w0, #103
	beq	L11
	ldr	x1, [x29, 32]
	ldr	w0, [x1]
	add	x1, x1, #8
	str	x1, [x29, 32]
	sub	sp, sp, #16
	add	x1, sp, #0
	str	w0, [x1]
	add	x0, x29, #24
	bl	_printf
	add	sp, sp, #16
	b	L8
L11:
	ldr	x0, [x29, 32]
	ldr	d0, [x0]
	add	x0, x0, #8
	str	x0, [x29, 32]
	sub	sp, sp, #16
	add	x0, sp, #0
	str	d0, [x0]
	add	x0, x29, #20
	bl	_printf
	add	sp, sp, #16
	b	L8
L12:
	add	x0, x29, #28
	bl	_puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 80
	ret
/* end function qbeprint1 */

.text
.balign 4
.globl _qbecall1
_qbecall1:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	mov	x0, x1
	add	x1, x29, #48
	add	x1, x1, #0
	str	x1, [x29, 16]
	add	x1, x29, #16
	bl	_print
	ldp	x29, x30, [sp], 48
	ret
/* end function qbecall1 */

.text
.balign 4
.globl _qbeprint2
_qbeprint2:
	hint	#34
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
	add	x0, x29, #80
	add	x0, x0, #0
	str	x0, [x29, 32]
L15:
	ldrsb	w0, [x19]
	cbz	w0, L19
	add	x19, x19, #3
	cmp	w0, #103
	beq	L18
	ldr	x1, [x29, 32]
	ldr	w0, [x1]
	add	x1, x1, #8
	str	x1, [x29, 32]
	sub	sp, sp, #16
	add	x1, sp, #0
	str	w0, [x1]
	add	x0, x29, #24
	bl	_printf
	add	sp, sp, #16
	b	L15
L18:
	ldr	x0, [x29, 32]
	ldr	d0, [x0]
	add	x0, x0, #8
	str	x0, [x29, 32]
	sub	sp, sp, #16
	add	x0, sp, #0
	str	d0, [x0]
	add	x0, x29, #20
	bl	_printf
	add	sp, sp, #16
	b	L15
L19:
	add	x0, x29, #28
	bl	_puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 80
	ret
/* end function qbeprint2 */

.text
.balign 4
.globl _qbecall2
_qbecall2:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	add	x1, x29, #48
	add	x1, x1, #0
	str	x1, [x29, 16]
	add	x1, x29, #16
	bl	_print
	ldp	x29, x30, [sp], 48
	ret
/* end function qbecall2 */

.text
.balign 4
.globl _qbeprint3
_qbeprint3:
	hint	#34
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
	add	x0, x29, #80
	add	x0, x0, #0
	str	x0, [x29, 32]
L22:
	ldrsb	w0, [x19]
	cbz	w0, L26
	add	x19, x19, #3
	cmp	w0, #103
	beq	L25
	ldr	x1, [x29, 32]
	ldr	w0, [x1]
	add	x1, x1, #8
	str	x1, [x29, 32]
	sub	sp, sp, #16
	add	x1, sp, #0
	str	w0, [x1]
	add	x0, x29, #24
	bl	_printf
	add	sp, sp, #16
	b	L22
L25:
	ldr	x0, [x29, 32]
	ldr	d0, [x0]
	add	x0, x0, #8
	str	x0, [x29, 32]
	sub	sp, sp, #16
	add	x0, sp, #0
	str	d0, [x0]
	add	x0, x29, #20
	bl	_printf
	add	sp, sp, #16
	b	L22
L26:
	add	x0, x29, #28
	bl	_puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 80
	ret
/* end function qbeprint3 */

.text
.balign 4
.globl _qbecall3
_qbecall3:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	mov	x0, x4
	add	x1, x29, #48
	add	x1, x1, #0
	str	x1, [x29, 16]
	add	x1, x29, #16
	bl	_print
	ldp	x29, x30, [sp], 48
	ret
/* end function qbecall3 */

.text
.balign 4
.globl _qbeprint4
_qbeprint4:
	hint	#34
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
	add	x0, x29, #80
	add	x0, x0, #0
	str	x0, [x29, 32]
L29:
	ldrsb	w0, [x19]
	cbz	w0, L33
	add	x19, x19, #3
	cmp	w0, #103
	beq	L32
	ldr	x1, [x29, 32]
	ldr	w0, [x1]
	add	x1, x1, #8
	str	x1, [x29, 32]
	sub	sp, sp, #16
	add	x1, sp, #0
	str	w0, [x1]
	add	x0, x29, #24
	bl	_printf
	add	sp, sp, #16
	b	L29
L32:
	ldr	x0, [x29, 32]
	ldr	d0, [x0]
	add	x0, x0, #8
	str	x0, [x29, 32]
	sub	sp, sp, #16
	add	x0, sp, #0
	str	d0, [x0]
	add	x0, x29, #20
	bl	_printf
	add	sp, sp, #16
	b	L29
L33:
	add	x0, x29, #28
	bl	_puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 80
	ret
/* end function qbeprint4 */

.text
.balign 4
.globl _qbecall4
_qbecall4:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	add	x1, x29, #48
	add	x1, x1, #0
	str	x1, [x29, 16]
	add	x1, x29, #16
	bl	_print
	ldp	x29, x30, [sp], 48
	ret
/* end function qbecall4 */

.text
.balign 4
.globl _qbeprint5
_qbeprint5:
	hint	#34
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
	add	x0, x29, #80
	add	x0, x0, #0
	str	x0, [x29, 32]
L36:
	ldrsb	w0, [x19]
	cbz	w0, L40
	add	x19, x19, #3
	cmp	w0, #103
	beq	L39
	ldr	x1, [x29, 32]
	ldr	w0, [x1]
	add	x1, x1, #8
	str	x1, [x29, 32]
	sub	sp, sp, #16
	add	x1, sp, #0
	str	w0, [x1]
	add	x0, x29, #24
	bl	_printf
	add	sp, sp, #16
	b	L36
L39:
	ldr	x0, [x29, 32]
	ldr	d0, [x0]
	add	x0, x0, #8
	str	x0, [x29, 32]
	sub	sp, sp, #16
	add	x0, sp, #0
	str	d0, [x0]
	add	x0, x29, #20
	bl	_printf
	add	sp, sp, #16
	b	L36
L40:
	add	x0, x29, #28
	bl	_puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 80
	ret
/* end function qbeprint5 */

.text
.balign 4
.globl _qbecall5
_qbecall5:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	mov	x0, x5
	add	x1, x29, #48
	add	x1, x1, #0
	str	x1, [x29, 16]
	add	x1, x29, #16
	bl	_print
	ldp	x29, x30, [sp], 48
	ret
/* end function qbecall5 */

.text
.balign 4
.globl _qbeprint6
_qbeprint6:
	hint	#34
	stp	x29, x30, [sp, -80]!
	mov	x29, sp
	str	x19, [x29, 72]
	ldr	x8, [x29, 104]
	movz	w0, #25637
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 24]
	movz	w0, #26405
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 20]
	str	wzr, [x29, 28]
	add	x19, x8, #1
	add	x0, x29, #80
	add	x0, x0, #32
	str	x0, [x29, 32]
L43:
	ldrsb	w0, [x19]
	cbz	w0, L47
	add	x19, x19, #3
	cmp	w0, #103
	beq	L46
	ldr	x1, [x29, 32]
	ldr	w0, [x1]
	add	x1, x1, #8
	str	x1, [x29, 32]
	sub	sp, sp, #16
	add	x1, sp, #0
	str	w0, [x1]
	add	x0, x29, #24
	bl	_printf
	add	sp, sp, #16
	b	L43
L46:
	ldr	x0, [x29, 32]
	ldr	d0, [x0]
	add	x0, x0, #8
	str	x0, [x29, 32]
	sub	sp, sp, #16
	add	x0, sp, #0
	str	d0, [x0]
	add	x0, x29, #20
	bl	_printf
	add	sp, sp, #16
	b	L43
L47:
	add	x0, x29, #28
	bl	_puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 80
	ret
/* end function qbeprint6 */

.text
.balign 4
.globl _qbecall6
_qbecall6:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	ldr	x8, [x29, 72]
	add	x0, x29, #48
	add	x0, x0, #32
	str	x0, [x29, 16]
	add	x1, x29, #16
	mov	x0, x8
	bl	_print
	ldp	x29, x30, [sp], 48
	ret
/* end function qbecall6 */

.text
.balign 4
.globl _qbeprint7
_qbeprint7:
	hint	#34
	stp	x29, x30, [sp, -80]!
	mov	x29, sp
	str	x19, [x29, 72]
	ldr	x8, [x29, 88]
	movz	w0, #25637
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 24]
	movz	w0, #26405
	movk	w0, #0x20, lsl #16
	str	w0, [x29, 20]
	str	wzr, [x29, 28]
	add	x19, x8, #1
	add	x0, x29, #80
	add	x0, x0, #16
	str	x0, [x29, 32]
L50:
	ldrsb	w0, [x19]
	cbz	w0, L54
	add	x19, x19, #3
	cmp	w0, #103
	beq	L53
	ldr	x1, [x29, 32]
	ldr	w0, [x1]
	add	x1, x1, #8
	str	x1, [x29, 32]
	sub	sp, sp, #16
	add	x1, sp, #0
	str	w0, [x1]
	add	x0, x29, #24
	bl	_printf
	add	sp, sp, #16
	b	L50
L53:
	ldr	x0, [x29, 32]
	ldr	d0, [x0]
	add	x0, x0, #8
	str	x0, [x29, 32]
	sub	sp, sp, #16
	add	x0, sp, #0
	str	d0, [x0]
	add	x0, x29, #20
	bl	_printf
	add	sp, sp, #16
	b	L50
L54:
	add	x0, x29, #28
	bl	_puts
	ldr	x19, [x29, 72]
	ldp	x29, x30, [sp], 80
	ret
/* end function qbeprint7 */

.text
.balign 4
.globl _qbecall7
_qbecall7:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	ldr	x8, [x29, 56]
	add	x0, x29, #48
	add	x0, x0, #16
	str	x0, [x29, 16]
	add	x1, x29, #16
	mov	x0, x8
	bl	_print
	ldp	x29, x30, [sp], 48
	ret
/* end function qbecall7 */

