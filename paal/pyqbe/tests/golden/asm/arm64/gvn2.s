.text
.balign 16
.globl test
test:
	hint	#34
	mov	w1, w0
	mov	w0, #1
	cmp	w1, #0
	csel	w0, w0, wzr, ne
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
