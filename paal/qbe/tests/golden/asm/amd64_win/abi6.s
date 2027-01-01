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
	subq $48, %rsp
	pushq %rsi
	pushq %rdi
	subq $32, %rsp
	movups %xmm6, (%rsp)
	movups %xmm7, 16(%rsp)
	movsd 48(%rbp), %xmm6
	movq %r9, %rsi
	movsd %xmm2, %xmm7
	movq %rdx, %rdi
	movq %rcx, %rax
	subq $32, %rsp
	leaq -16(%rbp), %rcx
	movl (%rax), %edx
	movl %edx, -16(%rbp)
	movq 4(%rax), %rax
	movq %rax, -12(%rbp)
	callq phfa3
	subq $-32, %rsp
	subq $32, %rsp
	leaq -32(%rbp), %rcx
	movl (%rdi), %eax
	movl %eax, -32(%rbp)
	movq 4(%rdi), %rax
	movq %rax, -28(%rbp)
	callq phfa3
	subq $-32, %rsp
	subq $32, %rsp
	leaq -48(%rbp), %rcx
	movl (%rsi), %eax
	movl %eax, -48(%rbp)
	movq 4(%rsi), %rax
	movq %rax, -44(%rbp)
	callq phfa3
	subq $-32, %rsp
	subq $32, %rsp
	movsd %xmm7, %xmm1
	leaq dfmt(%rip), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	movsd %xmm6, %xmm1
	leaq dfmt(%rip), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	movups (%rsp), %xmm6
	movups 16(%rsp), %xmm7
	addq $32, %rsp
	popq %rdi
	popq %rsi
	leave
	ret
/* end function f */

