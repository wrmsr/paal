.text
.balign 16
.globl _test
_test:
	endbr64
	xorl %eax, %eax
	movsd "Lfp0"(%rip), %xmm0
.p2align 4
Lbb1:
	addsd %xmm0, %xmm0
	addl $1, %eax
	movsd "Lfp1"(%rip), %xmm1
	ucomisd %xmm0, %xmm1
	jae Lbb1
	movl %eax, _a(%rip)
	ret
/* end function test */

/* floating point constants */
.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp0:
	.quad 4363988038922010624 /* 0.000000 */

.section __TEXT,__literal8,8byte_literals
.p2align 3
Lfp1:
	.quad 4607182418800017408 /* 1.000000 */

