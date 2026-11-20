.text
.balign 16
.globl f
f:
	endbr64
	xorl %eax, %eax
.p2align 4
.Lbb1:
	subl $1, %edi
	testl %edi, %edi
	jl .Lbb3
	movl (%rsi), %eax
	jmp .Lbb1
.Lbb3:
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
