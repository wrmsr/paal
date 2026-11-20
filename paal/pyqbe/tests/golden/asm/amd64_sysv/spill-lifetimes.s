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
	movl %esi, -92(%rbp)
	movq %rdi, %rbx
	xorl %r15d, %r15d
	xorl %r13d, %r13d
.p2align 4
.Lbb1:
	movq %r15, %r14
	xorl %esi, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -80(%rbp)
	xorl %edi, %edi
	callq makew
	movl %eax, -56(%rbp)
	movl $1, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -72(%rbp)
	movl $1, %edi
	callq makew
	movl %eax, -52(%rbp)
	movl $2, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -64(%rbp)
	movl $2, %edi
	callq makew
	movl %eax, -24(%rbp)
	movl $3, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -48(%rbp)
	movl $3, %edi
	callq makew
	movl %eax, %r12d
	movl $4, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, %r15
	movl $4, %edi
	callq makew
	movl %eax, -4(%rbp)
	movl $5, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -16(%rbp)
	movl $5, %edi
	callq makew
	movl %eax, -8(%rbp)
	movl $6, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -32(%rbp)
	movl $6, %edi
	callq makew
	movl %eax, -20(%rbp)
	movl $7, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -40(%rbp)
	movl $7, %edi
	callq makew
	movl %eax, %r11d
	movq -48(%rbp), %rax
	movl -24(%rbp), %r9d
	movq -64(%rbp), %r8
	movl -52(%rbp), %ecx
	movq -72(%rbp), %rdx
	movl -56(%rbp), %esi
	movq -80(%rbp), %rdi
	subq $80, %rsp
	movq %rsp, %r10
	movq %r11, 72(%r10)
	movq -40(%rbp), %r11
	movq %r11, 64(%r10)
	movl -20(%rbp), %r11d
	movq %r11, 56(%r10)
	movq -32(%rbp), %r11
	movq %r11, 48(%r10)
	movl -8(%rbp), %r11d
	movq %r11, 40(%r10)
	movq -16(%rbp), %r11
	movq %r11, 32(%r10)
	movl -4(%rbp), %r11d
	movq %r11, 24(%r10)
	movq %r15, 16(%r10)
	movq %r12, 8(%r10)
	movq %rax, 0(%r10)
	callq consume
	movq %rax, -88(%rbp)
	subq $-80, %rsp
	movl $8, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -80(%rbp)
	movl $8, %edi
	callq makew
	movl %eax, -56(%rbp)
	movl $9, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -72(%rbp)
	movl $9, %edi
	callq makew
	movl %eax, -52(%rbp)
	movl $10, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -64(%rbp)
	movl $10, %edi
	callq makew
	movl %eax, -32(%rbp)
	movl $11, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, %r12
	movl $11, %edi
	callq makew
	movl %eax, %r15d
	movl $12, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -16(%rbp)
	movl $12, %edi
	callq makew
	movl %eax, -4(%rbp)
	movl $13, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -24(%rbp)
	movl $13, %edi
	callq makew
	movl %eax, -8(%rbp)
	movl $14, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -40(%rbp)
	movl $14, %edi
	callq makew
	movl %eax, -28(%rbp)
	movl $15, %esi
	movq %rbx, %rdi
	callq makel
	movq %rax, -48(%rbp)
	movl $15, %edi
	callq makew
	movl %r15d, %r11d
	xchgq %rax, %r12
	movl -32(%rbp), %r9d
	movq -64(%rbp), %r8
	movl -52(%rbp), %ecx
	movq -72(%rbp), %rdx
	movl -56(%rbp), %esi
	movq -80(%rbp), %rdi
	movq -88(%rbp), %r15
	subq $80, %rsp
	movq %rsp, %r10
	movq %r12, 72(%r10)
	movq -48(%rbp), %r12
	movq %r12, 64(%r10)
	movl -28(%rbp), %r12d
	movq %r12, 56(%r10)
	movq -40(%rbp), %r12
	movq %r12, 48(%r10)
	movl -8(%rbp), %r12d
	movq %r12, 40(%r10)
	movq -24(%rbp), %r12
	movq %r12, 32(%r10)
	movl -4(%rbp), %r12d
	movq %r12, 24(%r10)
	movq -16(%rbp), %r12
	movq %r12, 16(%r10)
	movl -92(%rbp), %r12d
	movq %r11, 8(%r10)
	movq %rax, 0(%r10)
	callq consume
	subq $-80, %rsp
	addq %r15, %rax
	leaq (%r14, %rax, 1), %r15
	addl $1, %r13d
	cmpl %r12d, %r13d
	jb .Lbb1
	addq %r14, %rax
	popq %r15
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	leave
	ret
.type spill_lifetimes, @function
.size spill_lifetimes, .-spill_lifetimes
/* end function spill_lifetimes */

.section .note.GNU-stack,"",@progbits
