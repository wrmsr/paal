.text
.balign 4
.globl _test
_test:
	hint	#34
	mov	x0, #-1988
L1:
	add	x0, x0, #1
	cmp	x0, #1991
	blt	L1
	ret
/* end function test */

