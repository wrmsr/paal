.text
.balign 16
.globl strcmp
strcmp:
	endbr64
	pushq %rsi
Lbb1:
	movsbl (%rcx), %eax
	cmpl $0, %eax
	jz Lbb5
	movsbl (%rdx), %esi
	cmpl $0, %esi
	jz Lbb5
	cmpl %esi, %eax
	jnz Lbb5
	addq $1, %rcx
	addq $1, %rdx
	jmp Lbb1
Lbb5:
	movzbl %al, %eax
	movzbl (%rdx), %ecx
	subl %ecx, %eax
	popq %rsi
	ret
/* end function strcmp */

