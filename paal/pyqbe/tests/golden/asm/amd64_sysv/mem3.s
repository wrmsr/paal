.text
.balign 16
func:
	endbr64
	subq $32, %rsp
	movq %rdi, %rax
	movq $1, 0(%rsp)
	movq $2, 8(%rsp)
	movq 8(%rsp), %rcx
	movq %rcx, 16(%rsp)
	movq 0(%rsp), %rcx
	movq %rcx, 8(%rsp)
	movq 0(%rsp), %rcx
	movq %rcx, (%rax)
	movq 8(%rsp), %rcx
	movq %rcx, 8(%rax)
	movq 16(%rsp), %rcx
	movq %rcx, 16(%rax)
	addq $32, %rsp
	ret
.type func, @function
.size func, .-func
/* end function func */

.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	leaq -24(%rbp), %rdi
	callq func
	movq 16(%rax), %rax
	cmpq $2, %rax
	jz .Lbb3
	callq abort
.Lbb3:
	xorl %eax, %eax
	leave
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
