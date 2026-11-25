.text
.balign 16
test:
	endbr64
	movl $1, %eax
.p2align 4
.Lbb1:
	testl %eax, %eax
	jnz .Lbb3
	movl $1, %eax
	jmp .Lbb1
.Lbb3:
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
