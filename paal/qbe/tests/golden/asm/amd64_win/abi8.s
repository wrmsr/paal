.data
.balign 8
ctoqbestr:
	.ascii "c->qbe(%d)"
	.byte 0
/* end data */

.data
.balign 8
emptystr:
	.byte 0
/* end data */

.text
.balign 16
.globl qfn0
qfn0:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $16, %rsp
	movups %xmm6, (%rsp)
	movss 80(%rbp), %xmm6
	subq $32, %rsp
	xorl %edx, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	movss %xmm6, %xmm0
	callq ps
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	movups (%rsp), %xmm6
	addq $16, %rsp
	leave
	ret
/* end function qfn0 */

.text
.balign 16
.globl qfn1
qfn1:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $24, %rsp
	pushq %rsi
	subq $16, %rsp
	movups %xmm6, (%rsp)
	movq %r8, -8(%rbp)
	movss %xmm1, %xmm6
	movl %ecx, %esi
	subq $32, %rsp
	movl $1, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	movl %esi, %ecx
	callq pw
	subq $-32, %rsp
	subq $32, %rsp
	movss %xmm6, %xmm0
	callq ps
	subq $-32, %rsp
	subq $32, %rsp
	leaq -8(%rbp), %rcx
	callq pfi1
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	movups (%rsp), %xmm6
	addq $16, %rsp
	popq %rsi
	leave
	ret
/* end function qfn1 */

.text
.balign 16
.globl qfn2
qfn2:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $24, %rsp
	pushq %rsi
	subq $16, %rsp
	movups %xmm6, (%rsp)
	movss %xmm2, %xmm6
	movq %rdx, -8(%rbp)
	movl %ecx, %esi
	subq $32, %rsp
	movl $2, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	movl %esi, %ecx
	callq pw
	subq $-32, %rsp
	subq $32, %rsp
	leaq -8(%rbp), %rcx
	callq pfi2
	subq $-32, %rsp
	subq $32, %rsp
	movss %xmm6, %xmm0
	callq ps
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	movups (%rsp), %xmm6
	addq $16, %rsp
	popq %rsi
	leave
	ret
/* end function qfn2 */

.text
.balign 16
.globl qfn3
qfn3:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $24, %rsp
	pushq %rsi
	subq $16, %rsp
	movups %xmm6, (%rsp)
	movq %r8, -8(%rbp)
	movss %xmm1, %xmm6
	movl %ecx, %esi
	subq $32, %rsp
	movl $3, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	movl %esi, %ecx
	callq pw
	subq $-32, %rsp
	subq $32, %rsp
	movss %xmm6, %xmm0
	callq ps
	subq $-32, %rsp
	subq $32, %rsp
	leaq -8(%rbp), %rcx
	callq pfi3
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	movups (%rsp), %xmm6
	addq $16, %rsp
	popq %rsi
	leave
	ret
/* end function qfn3 */

.text
.balign 16
.globl qfn4
qfn4:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $16, %rsp
	movq %rcx, -8(%rbp)
	subq $32, %rsp
	movl $4, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	leaq -8(%rbp), %rcx
	callq pss
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	leave
	ret
/* end function qfn4 */

.text
.balign 16
.globl qfn5
qfn5:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $24, %rsp
	pushq %rsi
	subq $16, %rsp
	movups %xmm6, (%rsp)
	movq 88(%rbp), %rsi
	movss 80(%rbp), %xmm6
	movq 72(%rbp), %rax
	movq %rax, -8(%rbp)
	subq $32, %rsp
	movl $5, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	leaq -8(%rbp), %rcx
	callq pss
	subq $-32, %rsp
	subq $32, %rsp
	movss %xmm6, %xmm0
	callq ps
	subq $-32, %rsp
	subq $32, %rsp
	movq %rsi, %rcx
	callq pl
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	movups (%rsp), %xmm6
	addq $16, %rsp
	popq %rsi
	leave
	ret
/* end function qfn5 */

.text
.balign 16
.globl qfn6
qfn6:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $8, %rsp
	pushq %rsi
	movq %rcx, %rsi
	subq $32, %rsp
	movl $6, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	movq %rsi, %rcx
	callq plb
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qfn6 */

.text
.balign 16
.globl qfn7
qfn7:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $8, %rsp
	pushq %rsi
	movq 72(%rbp), %rsi
	subq $32, %rsp
	movl $7, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	movq %rsi, %rcx
	callq plb
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qfn7 */

.text
.balign 16
.globl qfn8
qfn8:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $8, %rsp
	pushq %rsi
	movq 80(%rbp), %rsi
	subq $32, %rsp
	movl $8, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	movq %rsi, %rcx
	callq plb
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qfn8 */

.text
.balign 16
.globl qfn9
qfn9:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $8, %rsp
	pushq %rsi
	movq %rcx, %rsi
	subq $32, %rsp
	movl $9, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	movq %rsi, %rcx
	callq pbig
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qfn9 */

.text
.balign 16
.globl qfn10
qfn10:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	pushq %rsi
	pushq %rdi
	subq $16, %rsp
	movups %xmm6, (%rsp)
	movq 96(%rbp), %rsi
	movss 88(%rbp), %xmm6
	movq 80(%rbp), %rdi
	subq $32, %rsp
	movl $10, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	movq %rdi, %rcx
	callq pbig
	subq $-32, %rsp
	subq $32, %rsp
	movss %xmm6, %xmm0
	callq ps
	subq $-32, %rsp
	subq $32, %rsp
	movq %rsi, %rcx
	callq pl
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	movups (%rsp), %xmm6
	addq $16, %rsp
	popq %rdi
	popq %rsi
	leave
	ret
/* end function qfn10 */

.text
.balign 16
.globl qfn11
qfn11:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $8, %rsp
	pushq %rsi
	movq %rcx, %rsi
	subq $32, %rsp
	movl $11, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	movq %rsi, %rcx
	callq pddd
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qfn11 */

.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $128, %rsp
	subq $80, %rsp
	movq %rsp, %rax
	movl $1092511334, 64(%rax)
	movl $0, 56(%rax)
	movl $0, 48(%rax)
	movl $0, 40(%rax)
	movl $0, 32(%rax)
	xorps %xmm3, %xmm3
	xorps %xmm2, %xmm2
	xorps %xmm1, %xmm1
	xorps %xmm0, %xmm0
	callq cfn0
	subq $-80, %rsp
	subq $32, %rsp
	movq fi1(%rip), %r8
	movss "Lfp0"(%rip), %xmm1
	movl $1, %ecx
	callq cfn1
	subq $-32, %rsp
	subq $32, %rsp
	movss "Lfp1"(%rip), %xmm2
	movq fi2(%rip), %rdx
	movl $1, %ecx
	callq cfn2
	subq $-32, %rsp
	subq $32, %rsp
	movq fi3(%rip), %r8
	movss "Lfp0"(%rip), %xmm1
	movl $1, %ecx
	callq cfn3
	subq $-32, %rsp
	subq $32, %rsp
	movq ss(%rip), %rcx
	callq cfn4
	subq $-32, %rsp
	subq $80, %rsp
	movq %rsp, %rax
	movq $10, 72(%rax)
	movl $1092511334, 64(%rax)
	movq ss(%rip), %rcx
	movq %rcx, 56(%rax)
	movq $0, 48(%rax)
	movq $0, 40(%rax)
	movq $0, 32(%rax)
	xorpd %xmm3, %xmm3
	xorpd %xmm2, %xmm2
	xorpd %xmm1, %xmm1
	xorpd %xmm0, %xmm0
	callq cfn5
	subq $-80, %rsp
	subq $32, %rsp
	leaq -16(%rbp), %rcx
	movq lb(%rip), %rax
	movq %rax, -16(%rbp)
	leaq lb(%rip), %rax
	addq $8, %rax
	movq (%rax), %rax
	movq %rax, -8(%rbp)
	callq cfn6
	subq $-32, %rsp
	subq $64, %rsp
	movq %rsp, %rax
	leaq -32(%rbp), %rcx
	movq %rcx, 56(%rax)
	movq lb(%rip), %rcx
	movq %rcx, -32(%rbp)
	leaq lb(%rip), %rcx
	addq $8, %rcx
	movq (%rcx), %rcx
	movq %rcx, -24(%rbp)
	movl $0, 48(%rax)
	movl $0, 40(%rax)
	movl $0, 32(%rax)
	xorl %r9d, %r9d
	xorl %r8d, %r8d
	xorl %edx, %edx
	xorl %ecx, %ecx
	callq cfn7
	subq $-64, %rsp
	subq $80, %rsp
	movq %rsp, %rax
	leaq -48(%rbp), %rcx
	movq %rcx, 64(%rax)
	movq lb(%rip), %rcx
	movq %rcx, -48(%rbp)
	leaq lb(%rip), %rcx
	addq $8, %rcx
	movq (%rcx), %rcx
	movq %rcx, -40(%rbp)
	movl $0, 56(%rax)
	movl $0, 48(%rax)
	movl $0, 40(%rax)
	movl $0, 32(%rax)
	xorl %r9d, %r9d
	xorl %r8d, %r8d
	xorl %edx, %edx
	xorl %ecx, %ecx
	callq cfn8
	subq $-80, %rsp
	subq $32, %rsp
	leaq -72(%rbp), %rcx
	movzbl big(%rip), %eax
	movb %al, -72(%rbp)
	leaq big(%rip), %rax
	addq $1, %rax
	movq (%rax), %rax
	movq %rax, -71(%rbp)
	leaq big(%rip), %rax
	addq $9, %rax
	movq (%rax), %rax
	movq %rax, -63(%rbp)
	callq cfn9
	subq $-32, %rsp
	subq $96, %rsp
	movq %rsp, %rax
	movq $11, 80(%rax)
	movl $1092721050, 72(%rax)
	leaq -96(%rbp), %rcx
	movq %rcx, 64(%rax)
	movzbl big(%rip), %ecx
	movb %cl, -96(%rbp)
	leaq big(%rip), %rcx
	addq $1, %rcx
	movq (%rcx), %rcx
	movq %rcx, -95(%rbp)
	leaq big(%rip), %rcx
	addq $9, %rcx
	movq (%rcx), %rcx
	movq %rcx, -87(%rbp)
	movl $0, 56(%rax)
	movl $0, 48(%rax)
	movl $0, 40(%rax)
	movl $0, 32(%rax)
	xorl %r9d, %r9d
	xorl %r8d, %r8d
	xorl %edx, %edx
	xorl %ecx, %ecx
	callq cfn10
	subq $-96, %rsp
	subq $32, %rsp
	leaq -120(%rbp), %rcx
	movq ddd(%rip), %rax
	movq %rax, -120(%rbp)
	leaq ddd(%rip), %rax
	addq $8, %rax
	movq (%rax), %rax
	movq %rax, -112(%rbp)
	leaq ddd(%rip), %rax
	addq $16, %rax
	movq (%rax), %rax
	movq %rax, -104(%rbp)
	callq cfn11
	subq $-32, %rsp
	xorl %eax, %eax
	leave
	ret
/* end function main */

/* floating point constants */
.section .rodata
.p2align 2
Lfp0:
	.int 1074580685 /* 2.200000 */

.section .rodata
.p2align 2
Lfp1:
	.int 1079194419 /* 3.300000 */

