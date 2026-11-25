.text
.balign 16
.globl f
f:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $16, %rsp
	movl $1432778632, -12(%rbp)
	movl $287475780, %edi
	callq px
	movl $1432778632, -12(%rbp)
	movl $293046340, %edi
	callq px
	movl $1432778632, -12(%rbp)
	movl $1719109700, %edi
	callq px
	movl $1432778632, -12(%rbp)
	movl $287462758, %edi
	callq px
	movl $0, -12(%rbp)
	movl $1432778632, -8(%rbp)
	movl $1719109632, %edi
	callq px
	leave
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
