.text
.balign 4
.globl _f
_f:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x2, #8
	mul	x0, x0, x2
	adrp	x2, _a@page
	add	x2, x2, _a@pageoff
	add	x0, x0, x2
	mov	x2, #4
	mul	x1, x1, x2
	add	x0, x0, x1
	ldr	w0, [x0]
	ldp	x29, x30, [sp], 16
	ret
/* end function f */

