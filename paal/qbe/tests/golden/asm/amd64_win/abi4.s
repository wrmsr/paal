.text
.balign 16
alpha:
	endbr64
	pushq %rsi
	leaq (%rcx, %r8, 1), %rax
Lbb1:
	movb %dl, (%rcx)
	movq %rcx, %rsi
	addq $1, %rcx
	addl $1, %edx
	cmpq %rsi, %rax
	jnz Lbb1
	movb $0, (%rax)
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
	movb %al, (%rsi)
	movq -19(%rbp), %rax
	movq %rax, 1(%rsi)
	movq -11(%rbp), %rax
	movq %rax, 9(%rsi)
	movq %rsi, %rax
	popq %rsi
	leave
	ret
/* end function test */

