.text
.balign 16
.globl _test
_test:
	endbr64
	movq _s(%rip), %rax
	leaq _s(%rip), %rcx
	addq $8, %rcx
	movq (%rcx), %rdx
	ret
/* end function test */

