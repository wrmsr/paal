.text
.balign 16
_alpha:
	endbr64
	movq %rdi, %rax
	movq %rax, %rcx
	addq %rdx, %rcx
	movq %rax, %rdi
.p2align 4
Lbb2:
	movb %sil, (%rdi)
	movq %rdi, %r8
	addq $1, %rdi
	addl $1, %esi
	cmpq %r8, %rcx
	jnz Lbb2
	movb $0, (%rax, %rdx, 1)
	ret
/* end function alpha */

.text
.balign 16
.globl _test
_test:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $40, %rsp
	pushq %rbx
	movq %rdi, %rbx
	movl $16, %edx
	movl $65, %esi
	leaq -20(%rbp), %rdi
	callq _alpha
	movq %rbx, %rax
	movzbl -20(%rbp), %ecx
	movb %cl, 0(%rax)
	movq -19(%rbp), %rcx
	movq %rcx, 1(%rax)
	movq -11(%rbp), %rcx
	movq %rcx, 9(%rax)
	popq %rbx
	leave
	ret
/* end function test */

