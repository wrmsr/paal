.text
.balign 16
.globl _f
_f:
	endbr64
	movq %rdi, %rcx
	movl $42, %edi
.p2align 4
Lbb1:
	movq %rdi, %rax
	leaq -1(%rcx), %rdi
	testl %eax, %eax
	jnz Lbb4
	subq $1, %rcx
	testl %ecx, %ecx
	jz Lbb6
	movq %rdi, %rcx
	jmp Lbb1
Lbb4:
	subq $1, %rcx
	testl %ecx, %ecx
	jz Lbb6
	movq %rdi, %rcx
	jmp Lbb1
Lbb6:
	ret
/* end function f */

