.text
.balign 16
.globl f
f:
	endbr64
	movsbl a(%rip), %eax
	movsbq %al, %rax
	cmpq $-1, %rax
	setz %al
	movzbl %al, %eax
	ret
/* end function f */

.text
.balign 16
.globl g
g:
	endbr64
Lbb2:
	testl %ecx, %ecx
	jz Lbb2
	movzwl %cx, %ecx
	movl %ecx, %eax
	orl $65536, %eax
	shrl $1, %eax
	orl $65537, %ecx
	orl %ecx, %eax
	movzwl %ax, %eax
	ret
/* end function g */

