.text
.balign 16
.globl f
f:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movq %rbp, %rax
	addq $24, %rax
	movq %rax, -32(%rbp)
	movq -32(%rbp), %rax
	addq $8, %rax
	movq %rax, -32(%rbp)
	movq -32(%rbp), %rax
	movsd (%rax), %xmm0
	addq $8, %rax
	movq %rax, -32(%rbp)
	leave
	ret
/* end function f */

.text
.balign 16
.globl g
g:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movq %rbp, %rax
	addq $24, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	callq print
	subq $-32, %rsp
	leave
	ret
/* end function g */

