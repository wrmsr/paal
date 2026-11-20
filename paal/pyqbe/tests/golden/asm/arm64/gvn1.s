.text
.balign 16
.globl test
test:
	hint	#34
	add	w0, w0, w1
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
