.text
.balign 16
mandel:
	endbr64
	subq $16, %rsp
	movups %xmm6, (%rsp)
	movsd %xmm1, %xmm3
	subsd "Lfp0"(%rip), %xmm3
	xorpd %xmm2, %xmm2
	xorpd %xmm1, %xmm1
	xorl %eax, %eax
Lbb1:
	movsd %xmm1, %xmm4
	addl $1, %eax
	movsd %xmm4, %xmm1
	mulsd %xmm4, %xmm1
	movsd %xmm2, %xmm5
	mulsd %xmm2, %xmm5
	movsd %xmm1, %xmm6
	addsd %xmm5, %xmm6
	ucomisd "Lfp1"(%rip), %xmm6
	ja Lbb4
	subsd %xmm5, %xmm1
	addsd %xmm3, %xmm1
	mulsd %xmm4, %xmm2
	addsd %xmm2, %xmm2
	addsd %xmm0, %xmm2
	cmpl $1000, %eax
	jle Lbb1
	xorl %eax, %eax
Lbb4:
	movups (%rsp), %xmm6
	addq $16, %rsp
	ret
/* end function mandel */

.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movups %xmm6, (%rsp)
	movups %xmm7, 16(%rsp)
	movsd "Lfp2"(%rip), %xmm7
Lbb6:
	movsd "Lfp2"(%rip), %xmm6
Lbb7:
	subq $32, %rsp
	movsd %xmm7, %xmm1
	movsd %xmm6, %xmm0
	callq mandel
	subq $-32, %rsp
	testl %eax, %eax
	jnz Lbb9
	subq $32, %rsp
	movl $42, %ecx
	callq putchar
	subq $-32, %rsp
	jmp Lbb10
Lbb9:
	subq $32, %rsp
	movl $32, %ecx
	callq putchar
	subq $-32, %rsp
Lbb10:
	addsd "Lfp4"(%rip), %xmm6
	ucomisd "Lfp3"(%rip), %xmm6
	ja Lbb11
	jmp Lbb7
Lbb11:
	subq $32, %rsp
	movl $10, %ecx
	callq putchar
	subq $-32, %rsp
	addsd "Lfp4"(%rip), %xmm7
	ucomisd "Lfp3"(%rip), %xmm7
	ja Lbb12
	jmp Lbb6
Lbb12:
	xorl %eax, %eax
	movups (%rsp), %xmm6
	movups 16(%rsp), %xmm7
	addq $32, %rsp
	leave
	ret
/* end function main */

/* floating point constants */
.section .rodata
.p2align 3
Lfp0:
	.quad 4602678819172646912 /* 0.500000 */

.section .rodata
.p2align 3
Lfp1:
	.quad 4625196817309499392 /* 16.000000 */

.section .rodata
.p2align 3
Lfp2:
	.quad -4616189618054758400 /* -1.000000 */

.section .rodata
.p2align 3
Lfp3:
	.quad 4607182418800017408 /* 1.000000 */

.section .rodata
.p2align 3
Lfp4:
	.quad 4584772507054221820 /* 0.032000 */

