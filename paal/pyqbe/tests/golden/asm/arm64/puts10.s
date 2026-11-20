.text
.balign 16
.globl main
main:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	str	x19, [x29, 40]
	add	x0, x29, #28
	add	x0, x0, #1
	strb	wzr, [x0]
	movz	w19, #0
.L1:
	add	w0, w19, #48
	strb	w0, [x29, 28]
	add	x0, x29, #28
	bl	puts
	add	w19, w19, #1
	cmp	w19, #9
	ble	.L1
	ldr	x19, [x29, 40]
	ldp	x29, x30, [sp], 48
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
