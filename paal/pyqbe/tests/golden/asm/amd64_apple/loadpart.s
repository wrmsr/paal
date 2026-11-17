.text
.balign 16
.globl _one
_one:
	endbr64
	movq %rsi, (%rdi)
	movl %esi, %eax
	shrl $16, %eax
	movl %eax, %eax
	movswq %ax, %rax
	ret
/* end function one */

.text
.balign 16
.globl _two
_two:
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
/* end function two */

.text
.balign 16
.globl _three
_three:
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
/* end function three */

.text
.balign 16
.globl _four
_four:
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
/* end function four */

