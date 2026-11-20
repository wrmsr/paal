.text
.balign 16
.globl blit
blit:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	movz	w0, #13124
	movk	w0, #0x1122, lsl #16
	str	w0, [x29, 20]
	movz	w0, #30600
	movk	w0, #0x5566, lsl #16
	str	w0, [x29, 24]
	movz	w0, #48076
	movk	w0, #0x99aa, lsl #16
	str	w0, [x29, 28]
	add	x0, x29, #20
	add	x1, x0, #1
	add	x0, x29, #20
	add	x0, x0, #10
	ldrb	w0, [x0]
	strb	w0, [x1, #10]
	ldrh	w0, [x29, 28]
	strh	w0, [x1, #8]
	add	x17, x29, #20
	ldr	x0, [x17]
	str	x0, [x1]
	movz	w0, #221
	strb	w0, [x29, 20]
	add	x17, x29, #28
	ldr	x1, [x17]
	add	x17, x29, #20
	ldr	x0, [x17]
	ldp	x29, x30, [sp], 32
	ret
.type blit, @function
.size blit, .-blit
/* end function blit */

.section .note.GNU-stack,"",@progbits
