.text
.balign 16
.globl f
f:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	movz	w0, #30600
	movk	w0, #0x5566, lsl #16
	str	w0, [x29, 20]
	movz	w0, #34884
	movk	w0, #0x1122, lsl #16
	bl	px
	movz	w0, #30600
	movk	w0, #0x5566, lsl #16
	str	w0, [x29, 20]
	movz	w0, #34884
	movk	w0, #0x1177, lsl #16
	bl	px
	movz	w0, #30600
	movk	w0, #0x5566, lsl #16
	str	w0, [x29, 20]
	movz	w0, #34884
	movk	w0, #0x6677, lsl #16
	bl	px
	movz	w0, #30600
	movk	w0, #0x5566, lsl #16
	str	w0, [x29, 20]
	movz	w0, #21862
	movk	w0, #0x1122, lsl #16
	bl	px
	str	wzr, [x29, 20]
	movz	w0, #30600
	movk	w0, #0x5566, lsl #16
	str	w0, [x29, 24]
	movz	w0, #34816
	movk	w0, #0x6677, lsl #16
	bl	px
	ldp	x29, x30, [sp], 32
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
