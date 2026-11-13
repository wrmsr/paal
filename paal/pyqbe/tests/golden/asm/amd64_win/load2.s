.text
.balign 16
.globl f
f:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $16, %rsp
	movl $1432778632, -12(%rbp)
	subq $32, %rsp
	movl $287475780, %ecx
	callq px
	subq $-32, %rsp
	movl $1432778632, -12(%rbp)
	subq $32, %rsp
	movl $293046340, %ecx
	callq px
	subq $-32, %rsp
	movl $1432778632, -12(%rbp)
	subq $32, %rsp
	movl $1719109700, %ecx
	callq px
	subq $-32, %rsp
	movl $1432778632, -12(%rbp)
	subq $32, %rsp
	movl $287462758, %ecx
	callq px
	subq $-32, %rsp
	movl $0, -12(%rbp)
	movl $1432778632, -8(%rbp)
	subq $32, %rsp
	movl $1719109632, %ecx
	callq px
	subq $-32, %rsp
	leave
	ret
/* end function f */

