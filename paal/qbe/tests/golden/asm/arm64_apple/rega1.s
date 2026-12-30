.text
.balign 4
.globl _f
_f:
	hint	#34
	movz	x1, #42
L1:
	sub	x0, x0, #1
	cbnz	w1, L4
	cbz	w0, L6
	mov	x1, x0
	b	L1
L4:
	cbz	w0, L6
	mov	x1, x0
	b	L1
L6:
	mov	x0, x1
	ret
/* end function f */

