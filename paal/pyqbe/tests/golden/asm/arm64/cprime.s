.text
.balign 16
.globl main
main:
	hint	#34
	movz	w3, #5
	movz	w4, #11
	mov	w1, #12
.L1:
	mov	w0, w1
	cmp	w3, #201
	beq	.L14
	mov	w1, #2
	sdiv	w17, w0, w1
	msub	w1, w17, w1, w0
	cbz	w1, .L4
	mov	w2, #1
	b	.L5
.L4:
	movz	w2, #0
.L5:
	mov	w1, #3
.L6:
	cmp	w1, w0
	bge	.L10
	sdiv	w17, w0, w1
	msub	w5, w17, w1, w0
	cbz	w5, .L9
	add	w1, w1, #2
	b	.L6
.L9:
	movz	w2, #0
.L10:
	cbnz	w2, .L12
	mov	w1, w0
	mov	w0, w4
	b	.L13
.L12:
	add	w3, w3, #1
	mov	w1, w0
.L13:
	add	w1, w1, #1
	mov	w4, w0
	b	.L1
.L14:
	cmp	w4, #1229
	bne	.L16
	movz	w0, #0
	b	.L17
.L16:
	mov	w0, #1
.L17:
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
