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
	movq %rdi, 64(%rsp)
	movq %rsi, %rdi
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
	movl %r10d, 48(%rsp)
	movl 52(%rdi), %r10d
	movl %r10d, 52(%rsp)
	movl 56(%rdi), %r10d
	movl %r10d, 40(%rsp)
	movl 60(%rdi), %edi
	movl %edi, 44(%rsp)
	movl 52(%rsp), %r10d
	movl 48(%rsp), %edi
	movl %r12d, 48(%rsp)
	movl 40(%rsp), %r12d
	movss 44(%rsp), %xmm15
	movss %xmm15, 40(%rsp)
	movl $10, 52(%rsp)
.p2align 4
.Lbb1:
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
	movl %ecx, 56(%rsp)
	xorl 40(%rsp), %ecx
	roll $16, %ecx
	movl %ecx, 40(%rsp)
	addl 48(%rsp), %ecx
	movl %ecx, 48(%rsp)
	xorl %r15d, %ecx
	movl %ecx, %r15d
	roll $12, %r15d
	movl %r15d, 44(%rsp)
	movl 40(%rsp), %r15d
	movl 56(%rsp), %ecx
	addl 44(%rsp), %ecx
	movl %ecx, 56(%rsp)
	xorl %r15d, %ecx
	roll $8, %ecx
	movl %ecx, 40(%rsp)
	movl 44(%rsp), %r15d
	movl 48(%rsp), %ecx
	addl 40(%rsp), %ecx
	movl %ecx, 48(%rsp)
	xorl %r15d, %ecx
	roll $7, %ecx
	movl %ecx, 44(%rsp)
	movl 40(%rsp), %ecx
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
	movl %r8d, 60(%rsp)
	movl 48(%rsp), %r8d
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
	movl %r15d, 48(%rsp)
	movl 44(%rsp), %ebx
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
	movl %ebx, 44(%rsp)
	movl 56(%rsp), %ebx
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
	movl %r14d, 40(%rsp)
	movl 52(%rsp), %r14d
	subl $10, %r14d
	movl %r14d, 56(%rsp)
	movl 48(%rsp), %r15d
	movl 60(%rsp), %r14d
	jz .Lbb3
	movl %r8d, 48(%rsp)
	movl %r14d, %r8d
	movl 40(%rsp), %r14d
	movl %ecx, 40(%rsp)
	movl %ebx, %ecx
	movl %r15d, %ebx
	movl 44(%rsp), %r15d
	movss 56(%rsp), %xmm15
	movss %xmm15, 52(%rsp)
	jmp .Lbb1
.Lbb3:
	xchgl %r9d, %esi
	xchgl %ebx, %r9d
	movl %eax, %r15d
	movl %edi, %eax
	movq 64(%rsp), %rdi
	movl %r15d, (%rdi)
	movl 48(%rsp), %r15d
	movl %ebx, 4(%rdi)
	movl 44(%rsp), %ebx
	movl %esi, 8(%rdi)
	movl 40(%rsp), %esi
	movl %r9d, 12(%rdi)
	movl %esi, 16(%rdi)
	movl %r14d, 20(%rdi)
	movl %r15d, 24(%rdi)
	movl %ebx, 28(%rdi)
	movl %r11d, 32(%rdi)
	movl %r13d, 36(%rdi)
	movl %edx, 40(%rdi)
	movl %r8d, 44(%rdi)
	movl %eax, 48(%rdi)
	movl %r10d, 52(%rdi)
	movl %r12d, 56(%rdi)
	movl %ecx, 60(%rdi)
	popq %r15
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	addq $32, %rsp
	ret
.type chacha20_rounds_qbe, @function
.size chacha20_rounds_qbe, .-chacha20_rounds_qbe
/* end function chacha20_rounds_qbe */

.section .note.GNU-stack,"",@progbits
