.text
.balign 16
test:
	endbr64
	movl $1, %eax
Lbb1:
	testl %eax, %eax
	jnz Lbb3
	movl $1, %eax
	jmp Lbb1
Lbb3:
	ret
/* end function test */

