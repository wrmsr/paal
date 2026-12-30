.text
.balign 16
.globl f
f:
	endbr64
	movl $42, %eax
Lbb1:
	subq $1, %rcx
	testl %eax, %eax
	jnz Lbb4
	testl %ecx, %ecx
	jz Lbb6
	movq %rcx, %rax
	jmp Lbb1
Lbb4:
	testl %ecx, %ecx
	jz Lbb6
	movq %rcx, %rax
	jmp Lbb1
Lbb6:
	ret
/* end function f */

