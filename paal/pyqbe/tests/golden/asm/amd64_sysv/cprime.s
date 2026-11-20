.text
.balign 16
.globl main
main:
	endbr64
	movl $5, %r8d
	movl $11, %r9d
	movl $12, %ecx
.p2align 4
.Lbb1:
	cmpl $201, %r8d
	jz .Lbb9
	movl $2, %esi
	movl %ecx, %eax
	cltd
	idivl %esi
	movl %edx, %eax
	testl %eax, %eax
	movl $1, %edx
	movl $0, %eax
	mov %eax, %edi
	cmovnz %edx, %edi
	movl $3, %esi
.p2align 4
.Lbb4:
	cmpl %ecx, %esi
	jge .Lbb8
	movl %ecx, %eax
	cltd
	idivl %esi
	movl %edx, %eax
	testl %eax, %eax
	jz .Lbb7
	addl $2, %esi
	jmp .Lbb4
.Lbb7:
	xorl %edi, %edi
.Lbb8:
	leal 1(%r8), %eax
	testl %edi, %edi
	cmovnz %ecx, %r9d
	cmovnz %eax, %r8d
	addl $1, %ecx
	jmp .Lbb1
.Lbb9:
	cmpl $1229, %r9d
	jnz .Lbb11
	xorl %eax, %eax
	jmp .Lbb12
.Lbb11:
	movl $1, %eax
.Lbb12:
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
