.text
.balign 16
.globl test
test:
	hint	#34
	movz	w1, #747
	movz	w0, #380
.L1:
	cbz	w0, .L3
	sdiv	w17, w1, w0
	msub	w1, w17, w0, w1
	mov	w17, w0
	mov	w0, w1
	mov	w1, w17
	b	.L1
.L3:
	mov	w0, w1
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
