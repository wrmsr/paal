.text
.balign 4
.globl _f
_f:
	hint	#34
	mov	x2, x0
	movz	x0, #42
L1:
	mov	x1, x0
	sub	x0, x2, #1
	cbnz	w1, L4
	sub	x2, x2, #1
	cbz	w2, L6
	mov	x2, x0
	b	L1
L4:
	sub	x2, x2, #1
	cbz	w2, L6
	mov	x2, x0
	b	L1
L6:
	mov	x0, x1
	ret
/* end function f */

