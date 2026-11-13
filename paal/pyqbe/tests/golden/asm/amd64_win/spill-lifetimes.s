.text
.balign 16
.globl spill_lifetimes
spill_lifetimes:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $88, %rsp
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	pushq %r15
	pushq %rsi
	pushq %rdi
	movl %edx, -80(%rbp)
	movl $0, %ebx
	movl $0, %esi
Lbb2:
	movq %rbx, %rdi
	subq $32, %rsp
	movl $0, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, -72(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $0, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, -76(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $1, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, -64(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $1, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, -56(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $2, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, -48(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $2, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, %r12d
	subq $-32, %rsp
	subq $32, %rsp
	movl $3, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, %r13
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $3, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, %r14d
	subq $-32, %rsp
	subq $32, %rsp
	movl $4, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, %r15
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $4, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, -52(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $5, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, -40(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $5, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, -32(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $6, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, -24(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $6, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, -28(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $7, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, -16(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $7, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, %r11d
	movq -48(%rbp), %rax
	movl -56(%rbp), %r9d
	movq -64(%rbp), %r8
	movl -76(%rbp), %edx
	movq %rcx, %rbx
	movq -72(%rbp), %rcx
	subq $-32, %rsp
	subq $128, %rsp
	movq %rsp, %r10
	movq %r11, 120(%r10)
	movq -16(%rbp), %r11
	movq %r11, 112(%r10)
	movl -28(%rbp), %r11d
	movq %r11, 104(%r10)
	movq -24(%rbp), %r11
	movq %r11, 96(%r10)
	movl -32(%rbp), %r11d
	movq %r11, 88(%r10)
	movq -40(%rbp), %r11
	movq %r11, 80(%r10)
	movl -52(%rbp), %r11d
	movq %r11, 72(%r10)
	movq %r15, 64(%r10)
	movq %r14, 56(%r10)
	movq %r13, 48(%r10)
	movq %r12, 40(%r10)
	movq %rax, 32(%r10)
	callq consume
	movq %rbx, %rcx
	movq %rax, -72(%rbp)
	subq $-128, %rsp
	subq $32, %rsp
	movl $8, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, -64(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $8, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, -76(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $9, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, -56(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $9, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, -48(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $10, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, %r14
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $10, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, %r15d
	subq $-32, %rsp
	subq $32, %rsp
	movl $11, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, %r12
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $11, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, %r13d
	subq $-32, %rsp
	subq $32, %rsp
	movl $12, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, -40(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $12, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, -44(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $13, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, -32(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $13, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, -24(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $14, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, -16(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $14, %ecx
	callq makew
	movq %rbx, %rcx
	movl %eax, -20(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movl $15, %edx
	movq %rcx, %rbx
	callq makel
	movq %rbx, %rcx
	movq %rax, -8(%rbp)
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rbx
	movl $15, %ecx
	callq makew
	movl %r13d, %r11d
	movq %r12, %r10
	movq %rbx, %rcx
	movl %eax, %r13d
	movl -48(%rbp), %r9d
	movq -56(%rbp), %r8
	movl -76(%rbp), %edx
	movq %rcx, %r12
	movq -64(%rbp), %rcx
	movq -72(%rbp), %rbx
	subq $-32, %rsp
	subq $128, %rsp
	movq %rsp, %rax
	movq %r13, 120(%rax)
	movq -8(%rbp), %r13
	movq %r13, 112(%rax)
	movl -20(%rbp), %r13d
	movq %r13, 104(%rax)
	movq -16(%rbp), %r13
	movq %r13, 96(%rax)
	movl -24(%rbp), %r13d
	movq %r13, 88(%rax)
	movq -32(%rbp), %r13
	movq %r13, 80(%rax)
	movl -44(%rbp), %r13d
	movq %r13, 72(%rax)
	movq -40(%rbp), %r13
	movq %r13, 64(%rax)
	movl -80(%rbp), %r13d
	movq %r11, 56(%rax)
	movq %r10, 48(%rax)
	movq %r15, 40(%rax)
	movq %r14, 32(%rax)
	callq consume
	movl %r13d, %edx
	movq %r12, %rcx
	subq $-128, %rsp
	addq %rbx, %rax
	movq %rdi, %rbx
	addq %rax, %rbx
	addl $1, %esi
	cmpl %edx, %esi
	jb Lbb2
	addq %rdi, %rax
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

