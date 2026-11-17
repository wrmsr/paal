.text
.balign 16
.globl one
one:
	endbr64
	movq %rsi, (%rdi)
	movl %esi, %eax
	shrl $16, %eax
	movl %eax, %eax
	movswq %ax, %rax
	ret
.type one, @function
.size one, .-one
/* end function one */

.text
.balign 16
.globl two
two:
	endbr64
	movq %rsi, (%rdi)
	movl %esi, %eax
	shrl $8, %eax
	movl %eax, %eax
	movswq %ax, %rax
	movl %eax, %ecx
	shrl $8, %ecx
	andl $255, %ecx
	movl %esi, %edx
	shrl $16, %edx
	andl $65280, %edx
	orl %edx, %ecx
	movl %ecx, %ecx
	movswq %cx, %rcx
	xorq %rcx, %rax
	ret
.type two, @function
.size two, .-two
/* end function two */

.text
.balign 16
.globl three
three:
	endbr64
	movq %rsi, (%rdi)
	movw %dx, 1(%rdi)
	movl %edx, %eax
	shrl $8, %eax
	andl $255, %eax
	movl %esi, %ecx
	shrl $16, %ecx
	andl $65280, %ecx
	orl %ecx, %eax
	movl %eax, %eax
	movzwq %ax, %rax
	ret
.type three, @function
.size three, .-three
/* end function three */

.text
.balign 16
.globl four
four:
	endbr64
	movq %rsi, (%rdi)
	movl %esi, %eax
	shrl $8, %eax
	movl %eax, %eax
	movswq %ax, %rax
	movb %dl, 4(%rdi)
	movl %edx, %ecx
	shll $16, %ecx
	andl $16711680, %ecx
	movq %rax, %rdx
	shrq $8, %rdx
	andl $255, %edx
	shrq $16, %rsi
	andl $4278255360, %esi
	orl %esi, %edx
	orl %edx, %ecx
	movl %ecx, %ecx
	addq %rcx, %rax
	ret
.type four, @function
.size four, .-four
/* end function four */

.section .note.GNU-stack,"",@progbits
