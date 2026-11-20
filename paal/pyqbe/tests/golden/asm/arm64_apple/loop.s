.text
.balign 4
.globl _test
_test:
	hint	#34
	movz	w0, #100
	movz	w1, #0
L1:
	add	w1, w1, w0
	sub	w0, w0, #1
	cbnz	w0, L1
	adrp	x0, _a@page
	add	x0, x0, _a@pageoff
	str	w1, [x0]
	ret
/* end function test */

