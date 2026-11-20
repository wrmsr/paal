.text
.balign 16
mandel:
	endbr64
	movsd %xmm1, %xmm3
	subsd "Lfp1"(%rip), %xmm3
	movsd "Lfp0"(%rip), %xmm2
	movsd "Lfp0"(%rip), %xmm1
	xorl %eax, %eax
Lbb1:
	movsd %xmm1, %xmm4
	movl %eax, %ecx
	addl $1, %eax
	movsd %xmm4, %xmm1
	mulsd %xmm4, %xmm1
	movsd %xmm2, %xmm5
	mulsd %xmm2, %xmm5
	movsd %xmm1, %xmm6
	addsd %xmm5, %xmm6
	ucomisd "Lfp2"(%rip), %xmm6
	ja Lbb4
	subsd %xmm5, %xmm1
	addsd %xmm3, %xmm1
	mulsd %xmm4, %xmm2
	addsd %xmm2, %xmm2
	addsd %xmm0, %xmm2
	cmpl $1000, %eax
	jle Lbb1
	xorl %eax, %eax
	jmp Lbb5
Lbb4:
	movl %ecx, %eax
	addl $1, %eax
Lbb5:
	ret
/* end function mandel */

.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $16, %rsp
	movsd "Lfp3"(%rip), %xmm1
Lbb7:
	movsd %xmm1, -16(%rbp)
	movsd "Lfp3"(%rip), %xmm0
Lbb8:
	movsd %xmm0, -8(%rbp)
	subq $32, %rsp
	callq mandel
	subq $-32, %rsp
	testl %eax, %eax
	jnz Lbb10
	subq $32, %rsp
	movl $42, %ecx
	callq putchar
	movsd -8(%rbp), %xmm0
	movsd -16(%rbp), %xmm1
	subq $-32, %rsp
	jmp Lbb11
Lbb10:
	subq $32, %rsp
	movl $32, %ecx
	callq putchar
	movsd -8(%rbp), %xmm0
	movsd -16(%rbp), %xmm1
	subq $-32, %rsp
Lbb11:
	addsd "Lfp5"(%rip), %xmm0
	ucomisd "Lfp4"(%rip), %xmm0
	ja Lbb12
	jmp Lbb8
Lbb12:
	subq $32, %rsp
	movl $10, %ecx
	callq putchar
	movsd -16(%rbp), %xmm1
	subq $-32, %rsp
	addsd "Lfp5"(%rip), %xmm1
	ucomisd "Lfp4"(%rip), %xmm1
	ja Lbb13
	jmp Lbb7
Lbb13:
	xorl %eax, %eax
	leave
	ret
/* end function main */

/* floating point constants */
.section .rodata
.p2align 3
Lfp0:
	.quad 0 /* 0.000000 */

.section .rodata
.p2align 3
Lfp1:
	.quad 4602678819172646912 /* 0.500000 */

.section .rodata
.p2align 3
Lfp2:
	.quad 4625196817309499392 /* 16.000000 */

.section .rodata
.p2align 3
Lfp3:
	.quad -4616189618054758400 /* -1.000000 */

.section .rodata
.p2align 3
Lfp4:
	.quad 4607182418800017408 /* 1.000000 */

.section .rodata
.p2align 3
Lfp5:
	.quad 4584772507054221820 /* 0.032000 */

