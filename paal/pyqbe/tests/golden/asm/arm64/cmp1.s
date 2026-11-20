.text
.balign 16
.globl test
test:
	hint	#34
	cmp	w0, #1
	cset	w0, hi
	cbz	w0, .L2
	mov	w0, #1
.L2:
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
