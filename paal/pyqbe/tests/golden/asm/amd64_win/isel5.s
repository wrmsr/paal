.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movsd "Lfp0"(%rip), %xmm1
	leaq fmt(%rip), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	xorl %eax, %eax
	leave
	ret
/* end function main */

.data
.balign 8
fmt:
	.ascii "%.06f\n"
	.byte 0
/* end data */

/* floating point constants */
.section .rodata
.p2align 3
Lfp0:
	.quad 4608083138725491507 /* 1.200000 */

