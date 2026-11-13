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
	subq $8, %rsp
	pushq %rsi
	movq 80(%rbp), %rsi
	subq $32, %rsp
	movl $0, %edx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	movq %rsi, %xmm0
	subq $-32, %rsp
	subq $32, %rsp
	callq ps
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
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
	subq $40, %rsp
	pushq %rsi
	movq %r8, -24(%rbp)
	movss %xmm1, -16(%rbp)
	subq $32, %rsp
	movl $1, %edx
	movl %ecx, %esi
	leaq ctoqbestr(%rip), %rcx
	callq printf
	movl %esi, %ecx
	subq $-32, %rsp
	subq $32, %rsp
	callq pw
	movss -16(%rbp), %xmm0
	subq $-32, %rsp
	subq $32, %rsp
	callq ps
	subq $-32, %rsp
	subq $32, %rsp
	leaq -24(%rbp), %rcx
	callq pfi1
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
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
	subq $40, %rsp
	pushq %rsi
	movss %xmm2, -16(%rbp)
	movq %rdx, -24(%rbp)
	subq $32, %rsp
	movl $2, %edx
	movl %ecx, %esi
	leaq ctoqbestr(%rip), %rcx
	callq printf
	movl %esi, %ecx
	subq $-32, %rsp
	subq $32, %rsp
	callq pw
	subq $-32, %rsp
	subq $32, %rsp
	leaq -24(%rbp), %rcx
	callq pfi2
	movss -16(%rbp), %xmm0
	subq $-32, %rsp
	subq $32, %rsp
	callq ps
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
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
	subq $40, %rsp
	pushq %rsi
	movq %r8, -24(%rbp)
	movss %xmm1, -16(%rbp)
	subq $32, %rsp
	movl $3, %edx
	movl %ecx, %esi
	leaq ctoqbestr(%rip), %rcx
	callq printf
	movl %esi, %ecx
	subq $-32, %rsp
	subq $32, %rsp
	callq pw
	movss -16(%rbp), %xmm0
	subq $-32, %rsp
	subq $32, %rsp
	callq ps
	subq $-32, %rsp
	subq $32, %rsp
	leaq -24(%rbp), %rcx
	callq pfi3
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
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
	subq $16, %rsp
	pushq %rsi
	pushq %rdi
	movq 88(%rbp), %rcx
	movq 80(%rbp), %rdi
	movq 72(%rbp), %rax
	movq %rax, -8(%rbp)
	subq $32, %rsp
	movl $5, %edx
	movq %rcx, %rsi
	leaq ctoqbestr(%rip), %rcx
	callq printf
	movq %rsi, %rcx
	subq $-32, %rsp
	subq $32, %rsp
	movq %rcx, %rsi
	leaq -8(%rbp), %rcx
	callq pss
	movq %rdi, %xmm0
	subq $-32, %rsp
	subq $32, %rsp
	callq ps
	movq %rsi, %rcx
	subq $-32, %rsp
	subq $32, %rsp
	callq pl
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	popq %rdi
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
	subq $32, %rsp
	movl $6, %edx
	movq %rcx, %rsi
	leaq ctoqbestr(%rip), %rcx
	callq printf
	movq %rsi, %rcx
	subq $-32, %rsp
	subq $32, %rsp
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
	movq %rsi, %rcx
	subq $32, %rsp
	movl $7, %edx
	movq %rcx, %rsi
	leaq ctoqbestr(%rip), %rcx
	callq printf
	movq %rsi, %rcx
	subq $-32, %rsp
	subq $32, %rsp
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
	movq %rsi, %rcx
	subq $32, %rsp
	movl $8, %edx
	movq %rcx, %rsi
	leaq ctoqbestr(%rip), %rcx
	callq printf
	movq %rsi, %rcx
	subq $-32, %rsp
	subq $32, %rsp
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
	subq $32, %rsp
	movl $9, %edx
	movq %rcx, %rsi
	leaq ctoqbestr(%rip), %rcx
	callq printf
	movq %rsi, %rcx
	subq $-32, %rsp
	subq $32, %rsp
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
	subq $8, %rsp
	pushq %rbx
	pushq %rsi
	pushq %rdi
	movq 96(%rbp), %rsi
	movq 88(%rbp), %rdi
	movq 80(%rbp), %rbx
	movq %rbx, %rcx
	subq $32, %rsp
	movl $10, %edx
	movq %rcx, %rbx
	leaq ctoqbestr(%rip), %rcx
	callq printf
	movq %rbx, %rcx
	subq $-32, %rsp
	subq $32, %rsp
	callq pbig
	movq %rdi, %xmm0
	subq $-32, %rsp
	subq $32, %rsp
	callq ps
	movq %rsi, %rcx
	subq $-32, %rsp
	subq $32, %rsp
	callq pl
	subq $-32, %rsp
	subq $32, %rsp
	leaq emptystr(%rip), %rcx
	callq puts
	subq $-32, %rsp
	popq %rdi
	popq %rsi
	popq %rbx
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
	subq $32, %rsp
	movl $11, %edx
	movq %rcx, %rsi
	leaq ctoqbestr(%rip), %rcx
	callq printf
	movq %rsi, %rcx
	subq $-32, %rsp
	subq $32, %rsp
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
	movq $1092511334, 64(%rax)
	movq $0, 56(%rax)
	movq $0, 48(%rax)
	movq $0, 40(%rax)
	movq $0, 32(%rax)
	movss "Lfp0"(%rip), %xmm3
	movss "Lfp0"(%rip), %xmm2
	movss "Lfp0"(%rip), %xmm1
	movss "Lfp0"(%rip), %xmm0
	callq cfn0
	subq $-80, %rsp
	subq $32, %rsp
	movq fi1(%rip), %r8
	movss "Lfp1"(%rip), %xmm1
	movl $1, %ecx
	callq cfn1
	subq $-32, %rsp
	subq $32, %rsp
	movss "Lfp2"(%rip), %xmm2
	movq fi2(%rip), %rdx
	movl $1, %ecx
	callq cfn2
	subq $-32, %rsp
	subq $32, %rsp
	movq fi3(%rip), %r8
	movss "Lfp1"(%rip), %xmm1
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
	movq $1092511334, 64(%rax)
	movq ss(%rip), %rcx
	movq %rcx, 56(%rax)
	movq $0, 48(%rax)
	movq $0, 40(%rax)
	movq $0, 32(%rax)
	movsd "Lfp0"(%rip), %xmm3
	movsd "Lfp0"(%rip), %xmm2
	movsd "Lfp0"(%rip), %xmm1
	movsd "Lfp0"(%rip), %xmm0
	callq cfn5
	subq $-80, %rsp
	subq $32, %rsp
	leaq -16(%rbp), %rcx
	leaq lb(%rip), %rax
	addq $0, %rax
	movq (%rax), %rax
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
	leaq lb(%rip), %rcx
	addq $0, %rcx
	movq (%rcx), %rcx
	movq %rcx, -32(%rbp)
	leaq lb(%rip), %rcx
	addq $8, %rcx
	movq (%rcx), %rcx
	movq %rcx, -24(%rbp)
	movq $0, 48(%rax)
	movq $0, 40(%rax)
	movq $0, 32(%rax)
	movl $0, %r9d
	movl $0, %r8d
	movl $0, %edx
	movl $0, %ecx
	callq cfn7
	subq $-64, %rsp
	subq $80, %rsp
	movq %rsp, %rax
	leaq -48(%rbp), %rcx
	movq %rcx, 64(%rax)
	leaq lb(%rip), %rcx
	addq $0, %rcx
	movq (%rcx), %rcx
	movq %rcx, -48(%rbp)
	leaq lb(%rip), %rcx
	addq $8, %rcx
	movq (%rcx), %rcx
	movq %rcx, -40(%rbp)
	movq $0, 56(%rax)
	movq $0, 48(%rax)
	movq $0, 40(%rax)
	movq $0, 32(%rax)
	movl $0, %r9d
	movl $0, %r8d
	movl $0, %edx
	movl $0, %ecx
	callq cfn8
	subq $-80, %rsp
	subq $32, %rsp
	leaq -72(%rbp), %rcx
	leaq big(%rip), %rax
	addq $0, %rax
	movzbl (%rax), %eax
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
	movq $1092721050, 72(%rax)
	leaq -96(%rbp), %rcx
	movq %rcx, 64(%rax)
	leaq big(%rip), %rcx
	addq $0, %rcx
	movzbl (%rcx), %ecx
	movb %cl, -96(%rbp)
	leaq big(%rip), %rcx
	addq $1, %rcx
	movq (%rcx), %rcx
	movq %rcx, -95(%rbp)
	leaq big(%rip), %rcx
	addq $9, %rcx
	movq (%rcx), %rcx
	movq %rcx, -87(%rbp)
	movq $0, 56(%rax)
	movq $0, 48(%rax)
	movq $0, 40(%rax)
	movq $0, 32(%rax)
	movl $0, %r9d
	movl $0, %r8d
	movl $0, %edx
	movl $0, %ecx
	callq cfn10
	subq $-96, %rsp
	subq $32, %rsp
	leaq -120(%rbp), %rcx
	leaq ddd(%rip), %rax
	addq $0, %rax
	movq (%rax), %rax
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
	movl $0, %eax
	leave
	ret
/* end function main */

/* floating point constants */
.section .rodata
.p2align 3
Lfp0:
	.quad 0 /* 0.000000 */

.section .rodata
.p2align 2
Lfp1:
	.int 1074580685 /* 2.200000 */

.section .rodata
.p2align 2
Lfp2:
	.int 1079194419 /* 3.300000 */

