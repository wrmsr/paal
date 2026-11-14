.text
.balign 16
alpha:
	endbr64
	leaq (%rdi, %rdx, 1), %rcx
	movq %rdi, %rax
.p2align 4
.Lbb2:
	movb %sil, (%rdi)
	movq %rdi, %r8
	addq $1, %rdi
	addl $1, %esi
	cmpq %r8, %rcx
	jnz .Lbb2
	movb $0, (%rax, %rdx, 1)
	ret
.type alpha, @function
.size alpha, .-alpha
/* end function alpha */

.text
.balign 16
.globl test
test:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $40, %rsp
	pushq %rbx
	movq %rdi, %rbx
	movl $16, %edx
	movl $65, %esi
	leaq -20(%rbp), %rdi
	callq alpha
	movzbl -20(%rbp), %eax
	movb %al, 0(%rbx)
	movq -19(%rbp), %rax
	movq %rax, 1(%rbx)
	movq -11(%rbp), %rax
	movq %rax, 9(%rbx)
	movq %rbx, %rax
	popq %rbx
	leave
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
