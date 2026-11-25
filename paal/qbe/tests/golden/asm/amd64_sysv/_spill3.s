.text
.balign 16
test:
	endbr64
	xorl %edx, %edx
	xorl %ecx, %ecx
	xorl %eax, %eax
.p2align 4
.Lbb1:
	movl %ecx, %esi
	movl %eax, %ecx
	addl %esi, %eax
	addl %edx, %ecx
	addl %esi, %edx
	jmp .Lbb1
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
