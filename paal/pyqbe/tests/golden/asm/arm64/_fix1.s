.text
.balign 16
test:
	hint	#34
	mov	w0, #1
.L1:
	cbnz	w0, .L3
	mov	w0, #1
	b	.L1
.L3:
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
