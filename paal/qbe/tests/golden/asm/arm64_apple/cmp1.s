.text
.balign 4
.globl _test
_test:
	hint	#34
	cmp	w0, #1
	cset	w0, hi
	ret
/* end function test */

