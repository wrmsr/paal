.text
.balign 16
.globl test
test:
	hint	#34
	cbnz	w0, .L2
	movz	w0, #0
	b	.L3
.L2:
	mov	w0, #1
.L3:
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
