.text
.balign 16
_g:
	endbr64
	ret
/* end function g */

.text
.balign 16
_f:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $24, %rsp
	pushq %rbx
	movl %edi, %ebx
	callq _g
	movq $180388626474, %rax
	movq %rax, -16(%rbp)
	movq $180388626474, %rax
	movq %rax, -8(%rbp)
	movl %ebx, %eax
	popq %rbx
	leave
	ret
/* end function f */

.text
.balign 16
.globl _main
_main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $8, %rsp
	pushq %rbx
	xorl %edi, %edi
	callq _f
	movl %eax, %ebx
	xorl %edi, %edi
	callq _f
	movl %ebx, %eax
	popq %rbx
	leave
	ret
/* end function main */

