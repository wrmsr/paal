.text
.balign 4
.globl _test
_test:
	hint	#34
	cmp	w0, #1
	cset	w0, hi
	cbz	w0, L2
	mov	w0, #1
L2:
	ret
/* end function test */

