.text
.balign 16
_alpha:
	endbr64
	leaq (%rdi, %rdx, 1), %rax
.p2align 4
Lbb1:
	movb %sil, (%rdi)
	movq %rdi, %rcx
	addq $1, %rdi
	addl $1, %esi
	cmpq %rcx, %rax
	jnz Lbb1
	movb $0, (%rax)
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
	movzbl -20(%rbp), %eax
	movb %al, (%rbx)
	movq -19(%rbp), %rax
	movq %rax, 1(%rbx)
	movq -11(%rbp), %rax
	movq %rax, 9(%rbx)
	movq %rbx, %rax
	popq %rbx
	leave
	ret
/* end function test */

