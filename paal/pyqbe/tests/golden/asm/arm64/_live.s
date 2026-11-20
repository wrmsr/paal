.text
.balign 16
test:
	hint	#34
.L1:
	b	.L1
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
