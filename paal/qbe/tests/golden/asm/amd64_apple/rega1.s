.text
.balign 16
.globl _f
_f:
	endbr64
	movl $42, %eax
.p2align 4
Lbb1:
	subq $1, %rdi
	testl %eax, %eax
	jnz Lbb4
	testl %edi, %edi
	jz Lbb6
	movq %rdi, %rax
	jmp Lbb1
Lbb4:
	testl %edi, %edi
	jz Lbb6
	movq %rdi, %rax
	jmp Lbb1
Lbb6:
	ret
/* end function f */

