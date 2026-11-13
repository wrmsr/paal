.text
.balign 16
.globl main
main:
	endbr64
	movl $5, %r8d
	movl $11, %r9d
	movl $12, %ecx
.p2align 4
.Lbb2:
	cmpl $201, %r8d
	jz .Lbb11
	movl $2, %esi
	movl %ecx, %eax
	cltd
	idivl %esi
	movl %edx, %eax
	cmpl $0, %eax
	movl $1, %edx
	movl $0, %eax
	mov %eax, %edi
	cmovnz %edx, %edi
	movl $3, %esi
.p2align 4
.Lbb5:
	cmpl %ecx, %esi
	jge .Lbb9
	movl %ecx, %eax
	cltd
	idivl %esi
	movl %edx, %eax
	cmpl $0, %eax
	jz .Lbb8
	addl $2, %esi
	jmp .Lbb5
.Lbb8:
	movl $0, %edi
.Lbb9:
	movl %r8d, %eax
	addl $1, %eax
	cmpl $0, %edi
	cmovnz %ecx, %r9d
	cmovnz %eax, %r8d
	addl $1, %ecx
	jmp .Lbb2
.Lbb11:
	cmpl $1229, %r9d
	jnz .Lbb13
	movl $0, %eax
	jmp .Lbb14
.Lbb13:
	movl $1, %eax
.Lbb14:
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
