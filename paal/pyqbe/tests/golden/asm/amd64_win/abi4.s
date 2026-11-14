.text
.balign 16
alpha:
	endbr64
	pushq %rsi
	pushq %rdi
	leaq (%rcx, %r8, 1), %rsi
	movq %rcx, %rax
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
	subq $-32, %rsp
	movzbl -20(%rbp), %eax
	movb %al, 0(%rsi)
	movq -19(%rbp), %rax
	movq %rax, 1(%rsi)
	movq -11(%rbp), %rax
	movq %rax, 9(%rsi)
	movq %rsi, %rax
	popq %rsi
	leave
	ret
/* end function test */

