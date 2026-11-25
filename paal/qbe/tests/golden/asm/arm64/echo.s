.text
.balign 16
.globl main
main:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	stp	x20, x19, [x29, #32]
	movz	x2, #29477
	movk	x2, #0x6325, lsl #16
	str	x2, [x29, 24]
	add	x19, x1, #8
	sub	w20, w0, #1
.L1:
	cbz	w20, .L3
	mov	w1, #32
	movz	w0, #10
	cmp	w20, #1
	csel	w2, w0, w1, eq
	ldr	x1, [x19]
	add	x0, x29, #24
	bl	printf
	add	x19, x19, #8
	sub	w20, w20, #1
	b	.L1
.L3:
	movz	w0, #0
	ldp	x20, x19, [x29, #32]
	ldp	x29, x30, [sp], 48
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
