.text
.balign 16
.globl test
test:
	hint	#34
	mov	x0, #-1988
.L1:
	add	x0, x0, #1
	cmp	x0, #1991
	blt	.L1
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
