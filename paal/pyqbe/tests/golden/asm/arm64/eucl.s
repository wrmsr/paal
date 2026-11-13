.text
.balign 16
.globl test
test:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	w1, #747
	mov	w0, #380
.L2:
	sdiv	w17, w1, w0
	msub	w1, w17, w0, w1
	cmp	w1, #0
	beq	.L4
	mov	w17, w0
	mov	w0, w1
	mov	w1, w17
	b	.L2
.L4:
	adrp	x1, a
	add	x1, x1, #:lo12:a
	str	w0, [x1]
	ldp	x29, x30, [sp], 16
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
