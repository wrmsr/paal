.text
.balign 16
.globl test
test:
	hint	#34
	movz	w0, #100
	movz	w1, #0
.L1:
	add	w1, w1, w0
	sub	w0, w0, #1
	cbnz	w0, .L1
	adrp	x0, a
	add	x0, x0, #:lo12:a
	str	w1, [x0]
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
