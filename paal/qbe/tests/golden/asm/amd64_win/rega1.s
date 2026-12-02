.text
.balign 16
.globl f
f:
	endbr64
	movq %rcx, %rdx
	movl $42, %ecx
Lbb1:
	movq %rcx, %rax
	leaq -1(%rdx), %rcx
	testl %eax, %eax
	jnz Lbb4
	subq $1, %rdx
	testl %edx, %edx
	jz Lbb6
	movq %rcx, %rdx
	jmp Lbb1
Lbb4:
	subq $1, %rdx
	testl %edx, %edx
	jz Lbb6
	movq %rcx, %rdx
	jmp Lbb1
Lbb6:
	ret
/* end function f */

