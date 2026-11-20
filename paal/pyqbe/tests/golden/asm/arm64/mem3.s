.text
.balign 16
func:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	mov	x0, #1
	str	x0, [x29, 24]
	add	x0, x29, #24
	add	x1, x0, #8
	mov	x0, #2
	str	x0, [x1]
	ldr	x0, [x29, 32]
	str	x0, [x1, #8]
	ldr	x0, [x29, 24]
	str	x0, [x1]
	ldr	x0, [x29, 24]
	str	x0, [x8]
	ldr	x0, [x29, 32]
	str	x0, [x8, #8]
	ldr	x0, [x29, 40]
	str	x0, [x8, #16]
	ldp	x29, x30, [sp], 48
	ret
.type func, @function
.size func, .-func
/* end function func */

.text
.balign 16
.globl main
main:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	add	x8, x29, #24
	bl	func
	ldr	x0, [x29, 40]
	cmp	x0, #2
	beq	.L3
	bl	abort
.L3:
	movz	w0, #0
	ldp	x29, x30, [sp], 48
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
