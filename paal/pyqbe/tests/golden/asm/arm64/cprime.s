.text
.balign 16
.globl main
main:
	hint	#34
	movz	w3, #5
	movz	w4, #11
	mov	w0, #12
.L1:
	cmp	w3, #201
	beq	.L9
	mov	w1, #2
	sdiv	w17, w0, w1
	msub	w2, w17, w1, w0
	mov	w1, #1
	cmp	w2, #0
	csel	w2, wzr, w1, eq
	mov	w1, #3
.L4:
	cmp	w1, w0
	bge	.L8
	sdiv	w17, w0, w1
	msub	w5, w17, w1, w0
	cbz	w5, .L7
	add	w1, w1, #2
	b	.L4
.L7:
	movz	w2, #0
.L8:
	add	w1, w3, #1
	cmp	w2, #0
	csel	w4, w0, w4, ne
	csel	w3, w1, w3, ne
	add	w0, w0, #1
	b	.L1
.L9:
	cmp	w4, #1229
	bne	.L11
	movz	w0, #0
	b	.L12
.L11:
	mov	w0, #1
.L12:
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
