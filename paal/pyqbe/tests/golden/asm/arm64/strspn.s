.text
.balign 16
.globl strspn_
strspn_:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	w4, #0
.L2:
	ldrsb	w3, [x0]
	cbz	w3, .L11
	mov	x2, x1
.L4:
	ldrsb	w5, [x1]
	cbz	w5, .L7
	cmp	w5, w3
	beq	.L7
	add	x1, x1, #1
	b	.L4
.L7:
	cbz	w5, .L10
	add	w4, w4, #1
	add	x0, x0, #1
	mov	x1, x2
	b	.L2
.L10:
	mov	w0, w4
	b	.L12
.L11:
	mov	w0, w4
.L12:
	ldp	x29, x30, [sp], 16
	ret
.type strspn_, @function
.size strspn_, .-strspn_
/* end function strspn_ */

.section .note.GNU-stack,"",@progbits
