.text
.balign 16
.globl sum
sum:
	endbr64
	xorl %eax, %eax
.p2align 4
.Lbb1:
	testl %esi, %esi
	jle .Lbb3
	subl $1, %esi
	movslq %esi, %rcx
	movl (%rdi, %rcx, 4), %ecx
	addl %ecx, %eax
	jmp .Lbb1
.Lbb3:
	ret
.type sum, @function
.size sum, .-sum
/* end function sum */

.section .note.GNU-stack,"",@progbits
