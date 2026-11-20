.text
.balign 4
.globl _test
_test:
	hint	#34
	cbnz	w0, L2
	movz	w0, #0
	b	L3
L2:
	mov	w0, #1
L3:
	ret
/* end function test */

