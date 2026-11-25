.text
.balign 16
func:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	mov	w0, #1
	str	w0, [x29, 24]
	ldr	w0, [x29, 24]
	str	w0, [x29, 28]
	mov	w0, #2
	str	w0, [x29, 24]
	ldr	x0, [x29, 24]
	ldp	x29, x30, [sp], 32
	ret
.type func, @function
.size func, .-func
/* end function func */

.text
.balign 16
.globl main
main:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	bl	func
	str	x0, [x29, 24]
	ldr	w0, [x29, 28]
	cmp	w0, #1
	beq	.L3
	bl	abort
.L3:
	movz	w0, #0
	ldp	x29, x30, [sp], 32
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
