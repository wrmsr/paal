.text
.balign 16
func:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	add	x1, x29, #24
	mov	w0, #1
	str	w0, [x1]
	add	x0, x29, #24
	add	x1, x0, #4
	add	x0, x29, #24
	add	x0, x0, #0
	ldr	w0, [x0]
	str	w0, [x1, #0]
	add	x1, x29, #24
	mov	w0, #2
	str	w0, [x1]
	add	x0, x29, #24
	add	x0, x0, #0
	ldr	x0, [x0]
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
	add	x1, x29, #24
	add	x1, x1, #0
	str	x0, [x1]
	add	x0, x29, #24
	add	x0, x0, #4
	ldr	w0, [x0]
	cmp	w0, #1
	beq	.L4
	bl	abort
.L4:
	mov	w0, #0
	ldp	x29, x30, [sp], 32
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
