.text
.balign 16
.globl test
test:
	endbr64
	leal (%rdi, %rsi, 1), %eax
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
