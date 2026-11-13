.text
.balign 16
.globl f
f:
	endbr64
	movq %rdi, %rax
	movq %rax, %rcx
	movl $42, %edi
.p2align 4
.Lbb2:
	movq %rdi, %rax
	movq %rcx, %rdi
	subq $1, %rdi
	cmpl $0, %eax
	jnz .Lbb5
	subq $1, %rcx
	jz .Lbb7
	movq %rdi, %rcx
	jmp .Lbb2
.Lbb5:
	subq $1, %rcx
	jz .Lbb7
	movq %rdi, %rcx
	jmp .Lbb2
.Lbb7:
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
