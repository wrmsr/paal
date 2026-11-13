.text
.balign 16
_mandel:
	endbr64
	movsd %xmm1, %xmm3
	subsd "Lfp1"(%rip), %xmm3
	movsd "Lfp0"(%rip), %xmm2
	movsd "Lfp0"(%rip), %xmm1
	movl $0, %eax
.p2align 4
Lbb2:
	movl %eax, %ecx
	addl $1, %eax
	movsd %xmm1, %xmm4
	mulsd %xmm1, %xmm1
	movsd %xmm2, %xmm5
	mulsd %xmm2, %xmm5
	movsd %xmm1, %xmm6
	addsd %xmm5, %xmm6
	ucomisd "Lfp2"(%rip), %xmm6
	ja Lbb5
	cmpl $1000, %eax
	setg %cl
	movzbl %cl, %ecx
	subsd %xmm5, %xmm1
	addsd %xmm3, %xmm1
	mulsd %xmm4, %xmm2
	addsd %xmm2, %xmm2
	addsd %xmm0, %xmm2
	cmpl $0, %ecx
	jz Lbb2
	movl $0, %eax
	jmp Lbb7
Lbb5:
	movl %ecx, %eax
	addl $1, %eax
Lbb7:
	ret
/* end function mandel */

.text
.balign 16
.globl _main
_main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $16, %rsp
	movsd "Lfp3"(%rip), %xmm1
.p2align 4
Lbb10:
	movsd %xmm1, -16(%rbp)
	movsd "Lfp3"(%rip), %xmm0
.p2align 4
Lbb12:
	movsd %xmm0, -8(%rbp)
	callq _mandel
	cmpl $0, %eax
	jnz Lbb14
	movl $42, %edi
	callq _putchar
	movsd -8(%rbp), %xmm0
	movsd -16(%rbp), %xmm1
	jmp Lbb15
Lbb14:
	movl $32, %edi
	callq _putchar
	movsd -8(%rbp), %xmm0
	movsd -16(%rbp), %xmm1
Lbb15:
	addsd "Lfp5"(%rip), %xmm0
	ucomisd "Lfp4"(%rip), %xmm0
	jbe Lbb12
	movl $10, %edi
	callq _putchar
	movsd -16(%rbp), %xmm1
	addsd "Lfp5"(%rip), %xmm1
	ucomisd "Lfp4"(%rip), %xmm1
	jbe Lbb10
	movl $0, %eax
	leave
	ret
/* end function main */

/* floating point constants */
.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp0:
	.quad 0 /* 0.000000 */

.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp1:
	.quad 4602678819172646912 /* 0.500000 */

.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp2:
	.quad 4625196817309499392 /* 16.000000 */

.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp3:
	.quad -4616189618054758400 /* -1.000000 */

.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp4:
	.quad 4607182418800017408 /* 1.000000 */

.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp5:
	.quad 4584772507054221820 /* 0.032000 */

