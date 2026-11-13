.text
.balign 16
.globl test
test:
	endbr64
	movq %rcx, %rax
	leaq s(%rip), %rcx
	addq $0, %rcx
	movq (%rcx), %rcx
	movq %rcx, 0(%rax)
	leaq s(%rip), %rcx
	addq $8, %rcx
	movq (%rcx), %rcx
	movq %rcx, 8(%rax)
	ret
/* end function test */

