.data
.balign 8
arr:
	.byte 10
	.byte 196
	.byte 10
	.byte 100
	.byte 200
	.byte 0
/* end data */

.text
.balign 16
.globl test
test:
	endbr64
	leaq arr(%rip), %rcx
	movl $-1, %eax
.p2align 4
.Lbb2:
	movl %eax, %edx
	movzbl (%rcx), %eax
	cmpl $0, %eax
	jz .Lbb5
	addq $1, %rcx
	cmpl %eax, %edx
	jle .Lbb2
	movl %edx, %eax
	jmp .Lbb2
.Lbb5:
	movl %edx, a(%rip)
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
