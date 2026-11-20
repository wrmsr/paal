.text
.balign 16
.globl test
test:
	endbr64
	subq $4000, %rsp
	pushq %rsi
	xorl %esi, %esi
	movl $1, %ecx
Lbb1:
	cmpl $1000, %ecx
	jge Lbb12
	movl %ecx, %edx
	xorl %eax, %eax
Lbb3:
	cmpl $1, %ecx
	jz Lbb9
	cmpl %edx, %ecx
	jl Lbb8
	addl $1, %eax
	testb $1, %cl
	jnz Lbb7
	shrl $1, %ecx
	jmp Lbb3
Lbb7:
	imull $3, %ecx, %ecx
	addl $1, %ecx
	jmp Lbb3
Lbb8:
	xchgl %ecx, %edx
	movslq %edx, %rdx
	movl 8(%rsp, %rdx, 4), %edx
	addl %edx, %eax
	jmp Lbb10
Lbb9:
	movl %edx, %ecx
Lbb10:
	movslq %ecx, %rdx
	movl %eax, 8(%rsp, %rdx, 4)
	movl %ecx, %edx
	addl $1, %ecx
	cmpl %eax, %esi
	jg Lbb1
	movl %eax, %esi
	jmp Lbb1
Lbb12:
	movl %esi, a(%rip)
	popq %rsi
	addq $4000, %rsp
	ret
/* end function test */

