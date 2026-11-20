.text
.balign 16
.globl strspn_
strspn_:
	hint	#34
	movz	w4, #0
.L1:
	ldrsb	w3, [x0]
	cbz	w3, .L9
	mov	x2, x1
.L3:
	ldrsb	w5, [x1]
	cbz	w5, .L6
	cmp	w5, w3
	beq	.L6
	add	x1, x1, #1
	b	.L3
.L6:
	cbz	w5, .L8
	add	w4, w4, #1
	add	x0, x0, #1
	mov	x1, x2
	b	.L1
.L8:
	mov	w0, w4
	b	.L10
.L9:
	mov	w0, w4
.L10:
	ret
.type strspn_, @function
.size strspn_, .-strspn_
/* end function strspn_ */

.section .note.GNU-stack,"",@progbits
