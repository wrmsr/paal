.data
.balign 8
arr:
	.byte 10
	.byte 196
	.byte 10
	.byte 100
	.byte 200
	.byte 0
/* end data */

.text
.balign 16
.globl test
test:
	hint	#34
	adrp	x1, arr
	add	x1, x1, #:lo12:arr
	mov	w0, #-1
.L1:
	mov	w2, w0
	ldrb	w0, [x1]
	cbz	w0, .L4
	add	x1, x1, #1
	cmp	w2, w0
	ble	.L1
	mov	w0, w2
	b	.L1
.L4:
	adrp	x0, a
	add	x0, x0, #:lo12:a
	str	w2, [x0]
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
