.text
.balign 16
g:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	ldp	x29, x30, [sp], 16
	ret
.type g, @function
.size g, .-g
/* end function g */

.text
.balign 16
f:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	str	x19, [x29, 40]
	mov	w19, w0
	bl	g
	add	x1, x29, #16
	mov	x0, #42
	movk	x0, #0x0, lsl #16
	movk	x0, #0x2a, lsl #32
	str	x0, [x1]
	mov	x1, #8
	add	x0, x29, #16
	add	x1, x0, x1
	mov	x0, #42
	movk	x0, #0x0, lsl #16
	movk	x0, #0x2a, lsl #32
	str	x0, [x1]
	mov	w0, w19
	ldr	x19, [x29, 40]
	ldp	x29, x30, [sp], 48
	ret
.type f, @function
.size f, .-f
/* end function f */

.text
.balign 16
.globl main
main:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	str	x19, [x29, 24]
	mov	w0, #0
	bl	f
	mov	w19, w0
	mov	w0, #0
	bl	f
	mov	w0, w19
	ldr	x19, [x29, 24]
	ldp	x29, x30, [sp], 32
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
