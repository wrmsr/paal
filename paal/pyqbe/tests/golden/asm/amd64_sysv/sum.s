.text
.balign 16
.globl sum
sum:
	endbr64
	movl $0, %eax
.p2align 4
.Lbb2:
	cmpl $0, %esi
	jle .Lbb4
	subl $1, %esi
	movslq %esi, %rcx
	movl (%rdi, %rcx, 4), %ecx
	addl %ecx, %eax
	jmp .Lbb2
.Lbb4:
	ret
.type sum, @function
.size sum, .-sum
/* end function sum */

.section .note.GNU-stack,"",@progbits
