.text
.balign 16
epar:
	endbr64
	addq %rcx, %rax
	ret
/* end function epar */

.text
.balign 16
.globl earg
earg:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	movq %rcx, %rax
	movq %rdx, %rcx
	subq $32, %rsp
	callq epar
	movq %rax, %rcx
	subq $-32, %rsp
	subq $32, %rsp
	movl $113, %eax
	callq labs
	subq $-32, %rsp
	leave
	ret
/* end function earg */

