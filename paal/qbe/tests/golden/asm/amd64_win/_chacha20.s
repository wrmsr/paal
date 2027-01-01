.text
.balign 16
.globl chacha20_rounds_qbe
chacha20_rounds_qbe:
	endbr64
	subq $32, %rsp
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	pushq %r15
	pushq %rsi
	pushq %rdi
	subq $16, %rsp
	movups %xmm15, (%rsp)
	movq %rdx, %rdi
	movq %rcx, 96(%rsp)
	movl (%rdi), %eax
	movl 4(%rdi), %esi
	movl 8(%rdi), %r9d
	movl 12(%rdi), %ecx
	movl 16(%rdi), %r14d
	movl 20(%rdi), %r8d
	movl 24(%rdi), %ebx
	movl 28(%rdi), %r15d
	movl 32(%rdi), %r11d
	movl 36(%rdi), %r13d
	movl 40(%rdi), %edx
	movl 44(%rdi), %r12d
	movl 48(%rdi), %r10d
	movl %r10d, 80(%rsp)
	movl 52(%rdi), %r10d
	movl %r10d, 84(%rsp)
	movl 56(%rdi), %r10d
	movl %r10d, 72(%rsp)
	movl 60(%rdi), %edi
	movl %edi, 76(%rsp)
	movl 84(%rsp), %r10d
	movl 80(%rsp), %edi
	movl %r12d, 80(%rsp)
	movl 72(%rsp), %r12d
	movss 76(%rsp), %xmm15
	movss %xmm15, 72(%rsp)
	movl $10, 84(%rsp)
Lbb1:
	addl %r14d, %eax
	xorl %eax, %edi
	roll $16, %edi
	addl %edi, %r11d
	xorl %r11d, %r14d
	roll $12, %r14d
	addl %r14d, %eax
	xorl %eax, %edi
	roll $8, %edi
	addl %edi, %r11d
	xorl %r11d, %r14d
	roll $7, %r14d
	addl %r8d, %esi
	xorl %esi, %r10d
	roll $16, %r10d
	addl %r10d, %r13d
	xorl %r13d, %r8d
	roll $12, %r8d
	addl %r8d, %esi
	xorl %esi, %r10d
	roll $8, %r10d
	addl %r10d, %r13d
	xorl %r13d, %r8d
	roll $7, %r8d
	addl %ebx, %r9d
	xorl %r9d, %r12d
	roll $16, %r12d
	addl %r12d, %edx
	xorl %edx, %ebx
	roll $12, %ebx
	addl %ebx, %r9d
	xorl %r9d, %r12d
	roll $8, %r12d
	addl %r12d, %edx
	xorl %edx, %ebx
	roll $7, %ebx
	addl %r15d, %ecx
	movl %ecx, 88(%rsp)
	xorl 72(%rsp), %ecx
	roll $16, %ecx
	movl %ecx, 72(%rsp)
	addl 80(%rsp), %ecx
	movl %ecx, 80(%rsp)
	xorl %r15d, %ecx
	movl %ecx, %r15d
	roll $12, %r15d
	movl %r15d, 76(%rsp)
	movl 72(%rsp), %r15d
	movl 88(%rsp), %ecx
	addl 76(%rsp), %ecx
	movl %ecx, 88(%rsp)
	xorl %r15d, %ecx
	roll $8, %ecx
	movl %ecx, 72(%rsp)
	movl 76(%rsp), %r15d
	movl 80(%rsp), %ecx
	addl 72(%rsp), %ecx
	movl %ecx, 80(%rsp)
	xorl %r15d, %ecx
	roll $7, %ecx
	movl %ecx, 76(%rsp)
	movl 72(%rsp), %ecx
	addl %r8d, %eax
	xorl %eax, %ecx
	roll $16, %ecx
	addl %ecx, %edx
	xorl %edx, %r8d
	roll $12, %r8d
	addl %r8d, %eax
	xorl %eax, %ecx
	roll $8, %ecx
	addl %ecx, %edx
	xorl %edx, %r8d
	roll $7, %r8d
	movl %r8d, 92(%rsp)
	movl 80(%rsp), %r8d
	addl %ebx, %esi
	xorl %esi, %edi
	roll $16, %edi
	addl %edi, %r8d
	xorl %r8d, %ebx
	roll $12, %ebx
	addl %ebx, %esi
	xorl %esi, %edi
	roll $8, %edi
	addl %edi, %r8d
	xorl %r8d, %ebx
	movl %ebx, %r15d
	roll $7, %r15d
	movl %r15d, 80(%rsp)
	movl 76(%rsp), %ebx
	addl %ebx, %r9d
	xorl %r9d, %r10d
	roll $16, %r10d
	addl %r10d, %r11d
	xorl %r11d, %ebx
	roll $12, %ebx
	addl %ebx, %r9d
	xorl %r9d, %r10d
	roll $8, %r10d
	addl %r10d, %r11d
	xorl %r11d, %ebx
	roll $7, %ebx
	movl %ebx, 76(%rsp)
	movl 88(%rsp), %ebx
	addl %r14d, %ebx
	xorl %ebx, %r12d
	roll $16, %r12d
	addl %r12d, %r13d
	xorl %r13d, %r14d
	roll $12, %r14d
	addl %r14d, %ebx
	xorl %ebx, %r12d
	roll $8, %r12d
	addl %r12d, %r13d
	xorl %r13d, %r14d
	roll $7, %r14d
	movl %r14d, 72(%rsp)
	movl 84(%rsp), %r14d
	subl $10, %r14d
	movl %r14d, 88(%rsp)
	movl 80(%rsp), %r15d
	movl 92(%rsp), %r14d
	jz Lbb3
	movl %r8d, 80(%rsp)
	movl %r14d, %r8d
	movl 72(%rsp), %r14d
	movl %ecx, 72(%rsp)
	movl %ebx, %ecx
	movl %r15d, %ebx
	movl 76(%rsp), %r15d
	movss 88(%rsp), %xmm15
	movss %xmm15, 84(%rsp)
	jmp Lbb1
Lbb3:
	xchgl %r9d, %esi
	xchgl %ebx, %r9d
	movl %eax, %r15d
	movl %ecx, %eax
	movq 96(%rsp), %rcx
	movl %r15d, (%rcx)
	movl 80(%rsp), %r15d
	movl %ebx, 4(%rcx)
	movl 76(%rsp), %ebx
	movl %esi, 8(%rcx)
	movl 72(%rsp), %esi
	movl %r9d, 12(%rcx)
	movl %esi, 16(%rcx)
	movl %r14d, 20(%rcx)
	movl %r15d, 24(%rcx)
	movl %ebx, 28(%rcx)
	movl %r11d, 32(%rcx)
	movl %r13d, 36(%rcx)
	movl %edx, 40(%rcx)
	movl %r8d, 44(%rcx)
	movl %edi, 48(%rcx)
	movl %r10d, 52(%rcx)
	movl %r12d, 56(%rcx)
	movl %eax, 60(%rcx)
	movups (%rsp), %xmm15
	addq $16, %rsp
	popq %rdi
	popq %rsi
	popq %r15
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	addq $32, %rsp
	ret
/* end function chacha20_rounds_qbe */

