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
	subq $96, %rsp
	subq $32, %rsp
	movl $16, %r8d
	movl $65, %edx
	leaq -88(%rbp), %rcx
	callq alpha
	subq $-32, %rsp
	subq $32, %rsp
	movl $16, %r8d
	movl $97, %edx
	leaq -68(%rbp), %rcx
	callq alpha
	subq $-32, %rsp
	subq $96, %rsp
	movq %rsp, %rax
	leaq -24(%rbp), %rcx
	movq %rcx, 80(%rax)
	movzbl -68(%rbp), %ecx
	movb %cl, -24(%rbp)
	movq -67(%rbp), %rcx
	movq %rcx, -23(%rbp)
	movq -59(%rbp), %rcx
	movq %rcx, -15(%rbp)
	movl $9, 72(%rax)
	movl $8, 64(%rax)
	movl $7, 56(%rax)
	movl $6, 48(%rax)
	movl $5, 40(%rax)
	movl $4, 32(%rax)
	movl $3, %r9d
	movl $2, %r8d
	movl $1, %edx
	leaq -48(%rbp), %rcx
	movzbl -88(%rbp), %eax
	movb %al, -48(%rbp)
	movq -87(%rbp), %rax
	movq %rax, -47(%rbp)
	movq -79(%rbp), %rax
	movq %rax, -39(%rbp)
	callq fcb
	subq $-96, %rsp
	leave
	ret
/* end function test */

