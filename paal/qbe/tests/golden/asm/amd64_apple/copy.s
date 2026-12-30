.text
.balign 16
.globl _f
_f:
	endbr64
	movsbq _a(%rip), %rax
	cmpq $-1, %rax
	movl $0, %eax
	setz %al
	ret
/* end function f */

.text
.balign 16
.globl _g
_g:
	endbr64
.p2align 4
Lbb2:
	testl %edi, %edi
	jz Lbb2
	movzwl %di, %ecx
	movl %ecx, %eax
	orl $65536, %eax
	shrl $1, %eax
	orl $65537, %ecx
	orl %ecx, %eax
	movzwl %ax, %eax
	ret
/* end function g */

