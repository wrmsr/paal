.text
.balign 16
.globl test
test:
	endbr64
	pushq %rsi
	pushq %rdi
	movl $13, %r8d
	movl $5, %edi
Lbb1:
	movl %r8d, %esi
	leal 2(%rsi), %r8d
	movl $3, %ecx
Lbb2:
	movl %esi, %eax
	cltd
	idivl %ecx
	movl %edx, %eax
	testl %eax, %eax
	jz Lbb1
	addl $2, %ecx
	movl %ecx, %eax
	imull %ecx, %eax
	cmpl %esi, %eax
	jle Lbb2
	addl $1, %edi
	cmpl $10001, %edi
	jnz Lbb1
	movl %esi, a(%rip)
	popq %rdi
	popq %rsi
	ret
/* end function test */

