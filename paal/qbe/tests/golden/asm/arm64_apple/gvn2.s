.text
.balign 4
.globl _test
_test:
	hint	#34
	mov	w1, w0
	mov	w0, #1
	cmp	w1, #0
	csel	w0, w0, wzr, ne
	ret
/* end function test */

