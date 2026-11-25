.text
.balign 16
.globl test
test:
	endbr64
	subq $4000, %rsp
	xorl %esi, %esi
	movl $1, %ecx
.p2align 4
.Lbb1:
	cmpl $1000, %ecx
	jge .Lbb12
	movl %ecx, %edx
	xorl %eax, %eax
.p2align 4
.Lbb3:
	cmpl $1, %ecx
	jz .Lbb9
	cmpl %edx, %ecx
	jl .Lbb8
	addl $1, %eax
	testb $1, %cl
	jnz .Lbb7
	shrl $1, %ecx
	jmp .Lbb3
.Lbb7:
	imull $3, %ecx, %ecx
	addl $1, %ecx
	jmp .Lbb3
.Lbb8:
	xchgl %ecx, %edx
	movslq %edx, %rdx
	movl 0(%rsp, %rdx, 4), %edx
	addl %edx, %eax
	jmp .Lbb10
.Lbb9:
	movl %edx, %ecx
.Lbb10:
	movslq %ecx, %rdx
	movl %eax, 0(%rsp, %rdx, 4)
	movl %ecx, %edx
	addl $1, %ecx
	cmpl %eax, %esi
	jg .Lbb1
	movl %eax, %esi
	jmp .Lbb1
.Lbb12:
	movl %esi, a(%rip)
	addq $4000, %rsp
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
