.text
.balign 16
.globl f
f:
	endbr64
	subq $48, %rsp
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	pushq %r15
	movl %edi, %r14d
	movl $0, 64(%rsp)
	movl $0, 68(%rsp)
	movl $0, 72(%rsp)
	movl $0, 76(%rsp)
	movl $0, %r13d
	movl $0, %r12d
	movl $0, %ebx
	movl $0, %r11d
	movl $0, %r10d
	movl $0, %r9d
	movl $0, %r8d
	movl $0, %edi
	movl $0, %esi
	movl $0, %edx
	movl $0, %ecx
	movl $0, %eax
.p2align 4
.Lbb2:
	addl $1, %eax
	addl $2, %ecx
	addl $3, %edx
	addl $4, %esi
	addl $5, %edi
	addl $6, %r8d
	addl $7, %r9d
	addl $8, %r10d
	addl $9, %r11d
	addl $10, %ebx
	addl $11, %r12d
	addl $12, %r13d
	movl 76(%rsp), %r15d
	addl $13, %r15d
	movl %r15d, 60(%rsp)
	movl 72(%rsp), %r15d
	addl $14, %r15d
	movl %r15d, 44(%rsp)
	movl 68(%rsp), %r15d
	addl $15, %r15d
	movl %r15d, 48(%rsp)
	movl 64(%rsp), %r15d
	addl $16, %r15d
	movl %r15d, 52(%rsp)
	subl $1, %r14d
	movl %r14d, 56(%rsp)
	movl 44(%rsp), %r15d
	movl 60(%rsp), %r14d
	jz .Lbb4
	movss 52(%rsp), %xmm15
	movss %xmm15, 64(%rsp)
	movss 48(%rsp), %xmm15
	movss %xmm15, 68(%rsp)
	movl %r15d, 72(%rsp)
	movl %r14d, 76(%rsp)
	movl 56(%rsp), %r14d
	jmp .Lbb2
.Lbb4:
	addl %ecx, %eax
	movl %eax, 40(%rsp)
	movl 52(%rsp), %r15d
	movl 48(%rsp), %eax
	movl 44(%rsp), %ecx
	addl 40(%rsp), %edx
	addl %esi, %edx
	addl %edi, %edx
	addl %r8d, %edx
	addl %r9d, %edx
	addl %r10d, %edx
	addl %r11d, %edx
	addl %ebx, %edx
	addl %r12d, %edx
	addl %r13d, %edx
	addl %r14d, %edx
	addl %edx, %ecx
	addl %ecx, %eax
	addl %r15d, %eax
	popq %r15
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	addq $48, %rsp
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
