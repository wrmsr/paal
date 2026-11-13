.text
.balign 16
test:
	endbr64
	movl $1, %eax
Lbb2:
	cmpl $0, %eax
	jnz Lbb4
	movl $1, %eax
	jmp Lbb2
Lbb4:
	ret
/* end function test */

