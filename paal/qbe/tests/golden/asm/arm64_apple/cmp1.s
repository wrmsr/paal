.text
.balign 4
.globl _test
_test:
	hint	#34
	cmp	w0, #1
	cset	w1, hi
	mov	w0, #1
	cmp	w1, #0
	csel	w0, w0, w1, ne
	ret
/* end function test */

