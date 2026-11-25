.text
.balign 4
.globl _f
_f:
	hint	#34
	movz	w2, #0
L1:
	sub	w0, w0, #1
	tbnz	w0, #31, L3
	ldr	w2, [x1]
	b	L1
L3:
	mov	w0, w2
	ret
/* end function f */

