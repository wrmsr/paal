.text
.balign 16
.globl test
test:
	hint	#34
	cmp	w0, #1
	cset	w1, hi
	mov	w0, #1
	cmp	w1, #0
	csel	w0, w0, w1, ne
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
