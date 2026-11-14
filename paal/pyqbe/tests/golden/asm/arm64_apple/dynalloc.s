.text
.balign 4
_g:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	ldp	x29, x30, [sp], 16
	ret
/* end function g */

.text
.balign 4
_f:
	hint	#34
	stp	x29, x30, [sp, -48]!
	mov	x29, sp
	str	x19, [x29, 40]
	mov	w19, w0
	bl	_g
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
/* end function f */

.text
.balign 4
.globl _main
_main:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	str	x19, [x29, 24]
	mov	w0, #0
	bl	_f
	mov	w19, w0
	mov	w0, #0
	bl	_f
	mov	w0, w19
	ldr	x19, [x29, 24]
	ldp	x29, x30, [sp], 32
	ret
/* end function main */

