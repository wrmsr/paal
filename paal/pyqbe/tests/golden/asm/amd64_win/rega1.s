.text
.balign 16
.globl f
f:
	endbr64
	movq %rcx, %rax
	movq %rax, %rdx
	movl $42, %ecx
Lbb2:
	movq %rcx, %rax
	movq %rdx, %rcx
	subq $1, %rcx
	cmpl $0, %eax
	jnz Lbb5
	subq $1, %rdx
	jz Lbb7
	movq %rcx, %rdx
	jmp Lbb2
Lbb5:
	subq $1, %rdx
	jz Lbb7
	movq %rcx, %rdx
	jmp Lbb2
Lbb7:
	ret
/* end function f */

