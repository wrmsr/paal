.text
.balign 16
.globl test
test:
	endbr64
	movl $13, %r8d
	movl $5, %edi
.p2align 4
.Lbb1:
	movl %r8d, %esi
	leal 2(%rsi), %r8d
	movl $3, %ecx
.p2align 4
.Lbb2:
	movl %esi, %eax
	cltd
	idivl %ecx
	movl %edx, %eax
	testl %eax, %eax
	jz .Lbb1
	addl $2, %ecx
	movl %ecx, %eax
	imull %ecx, %eax
	cmpl %esi, %eax
	jle .Lbb2
	addl $1, %edi
	cmpl $10001, %edi
	jnz .Lbb1
	movl %esi, a(%rip)
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
