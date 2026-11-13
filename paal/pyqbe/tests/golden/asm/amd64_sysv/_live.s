.text
.balign 16
test:
	endbr64
.p2align 4
.Lbb1:
	jmp .Lbb1
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
