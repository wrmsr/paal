.text
.balign 4
_func:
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
/* end function func */

.text
.balign 4
.globl _main
_main:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	bl	_func
	str	x0, [x29, 24]
	ldr	w0, [x29, 28]
	cmp	w0, #1
	beq	L3
	bl	_abort
L3:
	movz	w0, #0
	ldp	x29, x30, [sp], 32
	ret
/* end function main */

