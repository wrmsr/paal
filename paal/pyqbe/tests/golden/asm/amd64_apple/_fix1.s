.text
.balign 16
_test:
	endbr64
	movl $1, %eax
.p2align 4
Lbb2:
	cmpl $0, %eax
	jnz Lbb4
	movl $1, %eax
	jmp Lbb2
Lbb4:
	ret
/* end function test */

