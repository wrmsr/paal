.text
.balign 16
.globl tests
tests:
	hint	#34
	adrp	x1, a
	add	x1, x1, #:lo12:a
	mov	w0, #1
	str	w0, [x1]
	adrp	x1, a
	add	x1, x1, #:lo12:a
	mov	w0, #2
	str	w0, [x1]
	adrp	x1, a
	add	x1, x1, #:lo12:a
	mov	w0, #3
	str	w0, [x1]
	adrp	x0, a
	add	x0, x0, #:lo12:a
	str	wzr, [x0]
	ret
.type tests, @function
.size tests, .-tests
/* end function tests */

.section .note.GNU-stack,"",@progbits
