.text
.balign 4
.globl _f
_f:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	cmp	w1, #0
	mov	w0, #0
	ldp	x29, x30, [sp], 16
	ret
/* end function f */

