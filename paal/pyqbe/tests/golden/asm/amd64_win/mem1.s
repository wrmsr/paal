.text
.balign 16
.globl blit
blit:
	endbr64
	subq $16, %rsp
	movq %rcx, %rax
	movl $287454020, 0(%rsp)
	movl $1432778632, 4(%rsp)
	movl $2578103244, 8(%rsp)
	movzbl 10(%rsp), %ecx
	movb %cl, 11(%rsp)
	movzwl 8(%rsp), %ecx
	movw %cx, 9(%rsp)
	movq 0(%rsp), %rcx
	movq %rcx, 1(%rsp)
	movb $221, 0(%rsp)
	movl 0(%rsp), %ecx
	movl %ecx, 0(%rax)
	movq 4(%rsp), %rcx
	movq %rcx, 4(%rax)
	addq $16, %rsp
	ret
/* end function blit */

