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
	leaq _arr(%rip), %rcx
	movl $-1, %eax
.p2align 4
Lbb1:
	movl %eax, %edx
	movzbl (%rcx), %eax
	testl %eax, %eax
	jz Lbb4
	addq $1, %rcx
	cmpl %eax, %edx
	jle Lbb1
	movl %edx, %eax
	jmp Lbb1
Lbb4:
	movl %edx, _a(%rip)
	ret
/* end function test */

