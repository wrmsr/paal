.text
.balign 16
.globl spill_lifetimes
spill_lifetimes:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $104, %rsp
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	pushq %r15
	pushq %rsi
	pushq %rdi
	movl %edx, -84(%rbp)
	movq %rcx, %rsi
	xorl %r13d, %r13d
	xorl %ebx, %ebx
Lbb1:
	movq %r13, %r12
	subq $32, %rsp
	xorl %edx, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, -72(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	xorl %ecx, %ecx
	callq makew
	movl %eax, -60(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $1, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, -56(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $1, %ecx
	callq makew
	movl %eax, -32(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $2, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, -48(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $2, %ecx
	callq makew
	movl %eax, %r13d
	subq $-32, %rsp
	subq $32, %rsp
	movl $3, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, %r14
	subq $-32, %rsp
	subq $32, %rsp
	movl $3, %ecx
	callq makew
	movl %eax, %r15d
	subq $-32, %rsp
	subq $32, %rsp
	movl $4, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, %rdi
	subq $-32, %rsp
	subq $32, %rsp
	movl $4, %ecx
	callq makew
	movl %eax, -4(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $5, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, -16(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $5, %ecx
	callq makew
	movl %eax, -8(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $6, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, -24(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $6, %ecx
	callq makew
	movl %eax, -28(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $7, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, -40(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $7, %ecx
	callq makew
	movq %rdi, %r10
	movl %eax, %r11d
	movq -48(%rbp), %rax
	movl -32(%rbp), %r9d
	movq -56(%rbp), %r8
	movl -60(%rbp), %edx
	movq -72(%rbp), %rcx
	subq $-32, %rsp
	subq $128, %rsp
	movq %rsp, %rdi
	movq %r11, 120(%rdi)
	movq -40(%rbp), %r11
	movq %r11, 112(%rdi)
	movl -28(%rbp), %r11d
	movq %r11, 104(%rdi)
	movq -24(%rbp), %r11
	movq %r11, 96(%rdi)
	movl -8(%rbp), %r11d
	movq %r11, 88(%rdi)
	movq -16(%rbp), %r11
	movq %r11, 80(%rdi)
	movl -4(%rbp), %r11d
	movq %r11, 72(%rdi)
	movq %r10, 64(%rdi)
	movq %r15, 56(%rdi)
	movq %r14, 48(%rdi)
	movq %r13, 40(%rdi)
	movq %rax, 32(%rdi)
	callq consume
	movq %rax, -80(%rbp)
	subq $-128, %rsp
	subq $32, %rsp
	movl $8, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, -72(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $8, %ecx
	callq makew
	movl %eax, -52(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $9, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, -64(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $9, %ecx
	callq makew
	movl %eax, -32(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $10, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, %r14
	subq $-32, %rsp
	subq $32, %rsp
	movl $10, %ecx
	callq makew
	movl %eax, %r15d
	subq $-32, %rsp
	subq $32, %rsp
	movl $11, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, %rdi
	subq $-32, %rsp
	subq $32, %rsp
	movl $11, %ecx
	callq makew
	movl %eax, %r13d
	subq $-32, %rsp
	subq $32, %rsp
	movl $12, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, -16(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $12, %ecx
	callq makew
	movl %eax, -4(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $13, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, -24(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $13, %ecx
	callq makew
	movl %eax, -8(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $14, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, -40(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $14, %ecx
	callq makew
	movl %eax, -28(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $15, %edx
	movq %rsi, %rcx
	callq makel
	movq %rax, -48(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $15, %ecx
	callq makew
	movl %r13d, %r11d
	movq %rdi, %r10
	movl %eax, %edi
	movl -32(%rbp), %r9d
	movq -64(%rbp), %r8
	movl -52(%rbp), %edx
	movq -72(%rbp), %rcx
	movq -80(%rbp), %r13
	subq $-32, %rsp
	subq $128, %rsp
	movq %rsp, %rax
	movq %rdi, 120(%rax)
	movq -48(%rbp), %rdi
	movq %rdi, 112(%rax)
	movl -28(%rbp), %edi
	movq %rdi, 104(%rax)
	movq -40(%rbp), %rdi
	movq %rdi, 96(%rax)
	movl -8(%rbp), %edi
	movq %rdi, 88(%rax)
	movq -24(%rbp), %rdi
	movq %rdi, 80(%rax)
	movl -4(%rbp), %edi
	movq %rdi, 72(%rax)
	movq -16(%rbp), %rdi
	movq %rdi, 64(%rax)
	movl -84(%rbp), %edi
	movq %r11, 56(%rax)
	movq %r10, 48(%rax)
	movq %r15, 40(%rax)
	movq %r14, 32(%rax)
	callq consume
	subq $-128, %rsp
	addq %r13, %rax
	leaq (%r12, %rax, 1), %r13
	addl $1, %ebx
	cmpl %edi, %ebx
	jb Lbb1
	addq %r12, %rax
	popq %rdi
	popq %rsi
	popq %r15
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	leave
	ret
/* end function spill_lifetimes */

