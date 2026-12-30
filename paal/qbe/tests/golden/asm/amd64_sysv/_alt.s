.text
.balign 16
test:
	endbr64
	movl $100, %eax
	xorl %edx, %edx
.p2align 4
.Lbb1:
	negl %edx
	addl $1, %edx
	jnz .Lbb4
	movl $10, %ecx
.p2align 4
.Lbb3:
	movl %ecx, %esi
	subl $1, %ecx
	testl %esi, %esi
	jnz .Lbb3
	jmp .Lbb1
.Lbb4:
	subl $10, %eax
	jnz .Lbb1
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
