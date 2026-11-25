.text
.balign 16
.globl test
test:
	hint	#34
	adrp	x0, s
	add	x0, x0, #:lo12:s
	add	x0, x0, #8
	ldr	x1, [x0]
	adrp	x0, s
	add	x0, x0, #:lo12:s
	add	x0, x0, #0
	ldr	x0, [x0]
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
