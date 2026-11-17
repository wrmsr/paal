.text
.balign 4
.globl _main
_main:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	str	x19, [x29, 40]
	str	x20, [x29, 32]
	add	x3, x29, #24
	mov	x2, #29477
	movk	x2, #0x6325, lsl #16
	str	x2, [x3]
	add	x19, x1, #8
	sub	w20, w0, #1
L1:
	cbz	w20, L6
	cmp	w20, #1
	beq	L4
	mov	w1, #32
	b	L5
L4:
	mov	w1, #10
L5:
	ldr	x0, [x19]
	sub	sp, sp, #16
	add	x2, sp, #8
	str	w1, [x2]
	add	x1, sp, #0
	str	x0, [x1]
	add	x0, x29, #24
	bl	_printf
	add	sp, sp, #16
	add	x19, x19, #8
	sub	w20, w20, #1
	b	L1
L6:
	mov	w0, #0
	ldr	x19, [x29, 40]
	ldr	x20, [x29, 32]
	ldp	x29, x30, [sp], 48
	ret
/* end function main */

