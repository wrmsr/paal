.text
.balign 16
.globl f
f:
	endbr64
	movsbq a(%rip), %rax
	cmpq $-1, %rax
	movl $0, %eax
	setz %al
	ret
.type f, @function
.size f, .-f
/* end function f */

.text
.balign 16
.globl g
g:
	endbr64
.p2align 4
.Lbb2:
	testl %edi, %edi
	jz .Lbb2
	movzwl %di, %ecx
	movl %ecx, %eax
	orl $65536, %eax
	shrl $1, %eax
	orl $65537, %ecx
	orl %ecx, %eax
	movzwl %ax, %eax
	ret
.type g, @function
.size g, .-g
/* end function g */

.section .note.GNU-stack,"",@progbits
