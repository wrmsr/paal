.text
.balign 4
.globl _f
_f:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	movz	w0, #30600
	movk	w0, #0x5566, lsl #16
	str	w0, [x29, 20]
	movz	w0, #34884
	movk	w0, #0x1122, lsl #16
	bl	_px
	movz	w0, #30600
	movk	w0, #0x5566, lsl #16
	str	w0, [x29, 20]
	movz	w0, #34884
	movk	w0, #0x1177, lsl #16
	bl	_px
	movz	w0, #30600
	movk	w0, #0x5566, lsl #16
	str	w0, [x29, 20]
	movz	w0, #34884
	movk	w0, #0x6677, lsl #16
	bl	_px
	movz	w0, #30600
	movk	w0, #0x5566, lsl #16
	str	w0, [x29, 20]
	movz	w0, #21862
	movk	w0, #0x1122, lsl #16
	bl	_px
	str	wzr, [x29, 20]
	movz	w0, #30600
	movk	w0, #0x5566, lsl #16
	str	w0, [x29, 24]
	movz	w0, #34816
	movk	w0, #0x6677, lsl #16
	bl	_px
	ldp	x29, x30, [sp], 32
	ret
/* end function f */

