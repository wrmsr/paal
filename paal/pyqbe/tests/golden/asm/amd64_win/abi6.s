.data
.balign 8
dfmt:
	.ascii "double: %g\n"
	.byte 0
/* end data */

.text
.balign 16
.globl f
f:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $72, %rsp
	pushq %rbx
	pushq %rsi
	pushq %rdi
	movq 48(%rbp), %rsi
	movq %r9, %rdi
	movsd %xmm2, -16(%rbp)
	movq %rdx, %rbx
	movq %rcx, %rax
	subq $32, %rsp
	leaq -32(%rbp), %rcx
	movl 0(%rax), %edx
	movl %edx, -32(%rbp)
	movq 4(%rax), %rax
	movq %rax, -28(%rbp)
	callq phfa3
	subq $-32, %rsp
	subq $32, %rsp
	leaq -48(%rbp), %rcx
	movl 0(%rbx), %eax
	movl %eax, -48(%rbp)
	movq 4(%rbx), %rax
	movq %rax, -44(%rbp)
	callq phfa3
	subq $-32, %rsp
	subq $32, %rsp
	leaq -64(%rbp), %rcx
	movl 0(%rdi), %eax
	movl %eax, -64(%rbp)
	movq 4(%rdi), %rax
	movq %rax, -60(%rbp)
	callq phfa3
	movq %rsi, %xmm1
	movq %xmm1, %rsi
	movsd -16(%rbp), %xmm1
	subq $-32, %rsp
	subq $32, %rsp
	leaq dfmt(%rip), %rcx
	movq %xmm1, %rdx
	callq printf
	movq %rsi, %xmm1
	subq $-32, %rsp
	subq $32, %rsp
	leaq dfmt(%rip), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	popq %rdi
	popq %rsi
	popq %rbx
	leave
	ret
/* end function f */

