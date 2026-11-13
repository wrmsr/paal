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
	movl %esi, -96(%rbp)
	movl $0, %r13d
	movl $0, %ebx
.p2align 4
.Lbb2:
	movq %r13, %r12
	movl $0, %esi
	movq %rdi, %r13
	callq makel
	movq %r13, %rdi
	movq %rax, -88(%rbp)
	movq %rdi, %r13
	movl $0, %edi
	callq makew
	movq %r13, %rdi
	movl %eax, -92(%rbp)
	movl $1, %esi
	movq %rdi, %r13
	callq makel
	movq %r13, %rdi
	movq %rax, -80(%rbp)
	movq %rdi, %r13
	movl $1, %edi
	callq makew
	movq %r13, %rdi
	movl %eax, -72(%rbp)
	movl $2, %esi
	movq %rdi, %r13
	callq makel
	movq %r13, %rdi
	movq %rax, -64(%rbp)
	movq %rdi, %r13
	movl $2, %edi
	callq makew
	movq %r13, %rdi
	movl %eax, -68(%rbp)
	movl $3, %esi
	movq %rdi, %r13
	callq makel
	movq %r13, %rdi
	movq %rax, -56(%rbp)
	movq %rdi, %r13
	movl $3, %edi
	callq makew
	movq %r13, %rdi
	movl %eax, %r14d
	movl $4, %esi
	movq %rdi, %r13
	callq makel
	movq %r13, %rdi
	movq %rax, %r15
	movq %rdi, %r13
	movl $4, %edi
	callq makew
	movq %r13, %rdi
	movl %eax, -48(%rbp)
	movl $5, %esi
	movq %rdi, %r13
	callq makel
	movq %r13, %rdi
	movq %rax, -40(%rbp)
	movq %rdi, %r13
	movl $5, %edi
	callq makew
	movq %r13, %rdi
	movl %eax, -44(%rbp)
	movl $6, %esi
	movq %rdi, %r13
	callq makel
	movq %r13, %rdi
	movq %rax, -32(%rbp)
	movq %rdi, %r13
	movl $6, %edi
	callq makew
	movq %r13, %rdi
	movl %eax, -24(%rbp)
	movl $7, %esi
	movq %rdi, %r13
	callq makel
	movq %r13, %rdi
	movq %rax, -16(%rbp)
	movq %rdi, %r13
	movl $7, %edi
	callq makew
	movq %r13, %rdi
	movl %eax, %r11d
	movq -56(%rbp), %rax
	movl -68(%rbp), %r9d
	movq -64(%rbp), %r8
	movl -72(%rbp), %ecx
	movq -80(%rbp), %rdx
	movl -92(%rbp), %esi
	movq %rdi, %r13
	movq -88(%rbp), %rdi
	subq $80, %rsp
	movq %rsp, %r10
	movq %r11, 72(%r10)
	movq -16(%rbp), %r11
	movq %r11, 64(%r10)
	movl -24(%rbp), %r11d
	movq %r11, 56(%r10)
	movq -32(%rbp), %r11
	movq %r11, 48(%r10)
	movl -44(%rbp), %r11d
	movq %r11, 40(%r10)
	movq -40(%rbp), %r11
	movq %r11, 32(%r10)
	movl -48(%rbp), %r11d
	movq %r11, 24(%r10)
	movq %r15, 16(%r10)
	movq %r14, 8(%r10)
	movq %rax, 0(%r10)
	callq consume
	movq %r13, %rdi
	movq %rax, -88(%rbp)
	subq $-80, %rsp
	movl $8, %esi
	movq %rdi, %r13
	callq makel
	movq %r13, %rdi
	movq %rax, -80(%rbp)
	movq %rdi, %r13
	movl $8, %edi
	callq makew
	movq %r13, %rdi
	movl %eax, -92(%rbp)
	movl $9, %esi
	movq %rdi, %r13
	callq makel
	movq %r13, %rdi
	movq %rax, -72(%rbp)
	movq %rdi, %r13
	movl $9, %edi
	callq makew
	movq %r13, %rdi
	movl %eax, -64(%rbp)
	movl $10, %esi
	movq %rdi, %r13
	callq makel
	movq %r13, %rdi
	movq %rax, -56(%rbp)
	movq %rdi, %r13
	movl $10, %edi
	callq makew
	movq %r13, %rdi
	movl %eax, -60(%rbp)
	movl $11, %esi
	movq %rdi, %r13
	callq makel
	movq %r13, %rdi
	movq %rax, %r13
	movq %rdi, %r14
	movl $11, %edi
	callq makew
	movq %r14, %rdi
	movl %eax, %r15d
	movl $12, %esi
	movq %rdi, %r14
	callq makel
	movq %r14, %rdi
	movq %rax, -48(%rbp)
	movq %rdi, %r14
	movl $12, %edi
	callq makew
	movq %r14, %rdi
	movl %eax, -40(%rbp)
	movl $13, %esi
	movq %rdi, %r14
	callq makel
	movq %r14, %rdi
	movq %rax, -32(%rbp)
	movq %rdi, %r14
	movl $13, %edi
	callq makew
	movq %r14, %rdi
	movl %eax, -36(%rbp)
	movl $14, %esi
	movq %rdi, %r14
	callq makel
	movq %r14, %rdi
	movq %rax, -24(%rbp)
	movq %rdi, %r14
	movl $14, %edi
	callq makew
	movq %r14, %rdi
	movl %eax, -16(%rbp)
	movl $15, %esi
	movq %rdi, %r14
	callq makel
	movq %r14, %rdi
	movq %rax, -8(%rbp)
	movq %rdi, %r14
	movl $15, %edi
	callq makew
	movl %r15d, %r11d
	movq %r14, %rdi
	movl %eax, %r15d
	movq %r13, %rax
	movl -60(%rbp), %r9d
	movq -56(%rbp), %r8
	movl -64(%rbp), %ecx
	movq -72(%rbp), %rdx
	movl -92(%rbp), %esi
	movq %rdi, %r14
	movq -80(%rbp), %rdi
	movq -88(%rbp), %r13
	subq $80, %rsp
	movq %rsp, %r10
	movq %r15, 72(%r10)
	movq -8(%rbp), %r15
	movq %r15, 64(%r10)
	movl -16(%rbp), %r15d
	movq %r15, 56(%r10)
	movq -24(%rbp), %r15
	movq %r15, 48(%r10)
	movl -36(%rbp), %r15d
	movq %r15, 40(%r10)
	movq -32(%rbp), %r15
	movq %r15, 32(%r10)
	movl -40(%rbp), %r15d
	movq %r15, 24(%r10)
	movq -48(%rbp), %r15
	movq %r15, 16(%r10)
	movl -96(%rbp), %r15d
	movq %r11, 8(%r10)
	movq %rax, 0(%r10)
	callq consume
	movl %r15d, %esi
	movq %r14, %rdi
	subq $-80, %rsp
	addq %r13, %rax
	movq %r12, %r13
	addq %rax, %r13
	addl $1, %ebx
	cmpl %esi, %ebx
	jb .Lbb2
	addq %r12, %rax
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
