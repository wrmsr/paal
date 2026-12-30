.text
.balign 16
.globl test
test:
	hint	#34
	cmp	w0, #1
	cset	w0, hi
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
