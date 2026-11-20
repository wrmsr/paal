.text
.balign 16
test:
	hint	#34
	mov	w0, #3
	mov	w1, #2
.L1:
	movz	w2, #10000
	cmp	w1, w2
	beq	.L7
	add	w0, w0, #2
	mov	w2, #3
.L3:
	mul	w3, w2, w2
	cmp	w3, w0
	bgt	.L6
	sdiv	w17, w0, w2
	msub	w3, w17, w2, w0
	cbz	w3, .L1
	add	w2, w2, #2
	b	.L3
.L6:
	add	w1, w1, #1
	b	.L1
.L7:
	adrp	x1, a
	add	x1, x1, #:lo12:a
	str	w0, [x1]
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
