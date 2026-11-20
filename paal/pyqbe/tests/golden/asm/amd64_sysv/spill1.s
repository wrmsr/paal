.text
.balign 16
.globl f
f:
	endbr64
	subq $32, %rsp
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	pushq %r15
	movl %edi, %r14d
	movl $0, 52(%rsp)
	movl $0, 48(%rsp)
	movl $0, 40(%rsp)
	movl $0, 44(%rsp)
	xorl %r13d, %r13d
	xorl %r12d, %r12d
	xorl %ebx, %ebx
	xorl %r11d, %r11d
	xorl %r10d, %r10d
	xorl %r9d, %r9d
	xorl %r8d, %r8d
	xorl %edi, %edi
	xorl %esi, %esi
	xorl %edx, %edx
	xorl %ecx, %ecx
	xorl %eax, %eax
.p2align 4
.Lbb1:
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
	movl 44(%rsp), %r15d
	addl $13, %r15d
	movl %r15d, 60(%rsp)
	movl 40(%rsp), %r15d
	addl $14, %r15d
	movl %r15d, 40(%rsp)
	movl 48(%rsp), %r15d
	addl $15, %r15d
	movl %r15d, 44(%rsp)
	movl 52(%rsp), %r15d
	addl $16, %r15d
	movl %r15d, 48(%rsp)
	subl $1, %r14d
	movl %r14d, 56(%rsp)
	movl 40(%rsp), %r15d
	movl 60(%rsp), %r14d
	jz .Lbb3
	movss 48(%rsp), %xmm15
	movss %xmm15, 52(%rsp)
	movss 44(%rsp), %xmm15
	movss %xmm15, 48(%rsp)
	movl %r15d, 40(%rsp)
	movl %r14d, 44(%rsp)
	movl 56(%rsp), %r14d
	jmp .Lbb1
.Lbb3:
	addl %ecx, %eax
	movl %eax, 52(%rsp)
	movl 48(%rsp), %r15d
	movl 44(%rsp), %eax
	movl 40(%rsp), %ecx
	addl 52(%rsp), %edx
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
	addq $32, %rsp
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
