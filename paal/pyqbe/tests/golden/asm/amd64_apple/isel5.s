.text
.balign 16
.globl _main
_main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	movsd "Lfp0"(%rip), %xmm0
	leaq _fmt(%rip), %rdi
	movl $1, %eax
	callq _printf
	xorl %eax, %eax
	leave
	ret
/* end function main */

.data
.balign 8
_fmt:
	.ascii "%.06f\n"
	.byte 0
/* end data */

/* floating point constants */
.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp0:
	.quad 4608083138725491507 /* 1.200000 */

