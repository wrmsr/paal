.data
.balign 8
_arr:
	.byte 10
	.byte 196
	.byte 10
	.byte 100
	.byte 200
	.byte 0
/* end data */

.text
.balign 16
.globl _test
_test:
	endbr64
	leaq _arr(%rip), %rax
	movq %rax, %rcx
	movl $-1, %eax
.p2align 4
Lbb2:
	movzbl (%rcx), %edx
	cmpl $0, %edx
	jz Lbb5
	cmpl %edx, %eax
	setle %sil
	movzbl %sil, %esi
	addq $1, %rcx
	cmpl $0, %esi
	jz Lbb2
	movl %edx, %eax
	jmp Lbb2
Lbb5:
	movl %eax, _a(%rip)
	ret
/* end function test */

