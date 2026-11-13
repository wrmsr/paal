.text
.balign 16
alpha:
	endbr64
	pushq %rsi
	pushq %rdi
	movq %rcx, %rax
	movq %rax, %rsi
	addq %r8, %rsi
	movq %rax, %rcx
Lbb2:
	movb %dl, (%rcx)
	movq %rcx, %rdi
	addq $1, %rcx
	addl $1, %edx
	cmpq %rdi, %rsi
	jnz Lbb2
	movb $0, (%rax, %r8, 1)
	popq %rdi
	popq %rsi
	ret
/* end function alpha */

.text
.balign 16
.globl test
test:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $40, %rsp
	pushq %rsi
	movq %rcx, %rsi
	subq $32, %rsp
	movl $16, %r8d
	movl $65, %edx
	leaq -20(%rbp), %rcx
	callq alpha
	movq %rsi, %rax
	subq $-32, %rsp
	movzbl -20(%rbp), %ecx
	movb %cl, 0(%rax)
	movq -19(%rbp), %rcx
	movq %rcx, 1(%rax)
	movq -11(%rbp), %rcx
	movq %rcx, 9(%rax)
	popq %rsi
	leave
	ret
/* end function test */

