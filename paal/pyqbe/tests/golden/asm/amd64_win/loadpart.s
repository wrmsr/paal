.text
.balign 16
.globl one
one:
	endbr64
	movq %rdx, (%rcx)
	movl %edx, %eax
	shrl $16, %eax
	movl %eax, %eax
	movswq %ax, %rax
	ret
/* end function one */

.text
.balign 16
.globl two
two:
	endbr64
	movq %rdx, (%rcx)
	movl %edx, %eax
	shrl $8, %eax
	movl %eax, %eax
	movswq %ax, %rax
	movl %eax, %ecx
	shrl $8, %ecx
	andl $255, %ecx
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
.globl three
three:
	endbr64
	movq %rdx, (%rcx)
	movw %r8w, 1(%rcx)
	movl %r8d, %eax
	shrl $8, %eax
	andl $255, %eax
	movl %edx, %ecx
	shrl $16, %ecx
	andl $65280, %ecx
	orl %ecx, %eax
	movl %eax, %eax
	movzwq %ax, %rax
	ret
/* end function three */

.text
.balign 16
.globl four
four:
	endbr64
	pushq %rsi
	movq %rdx, %rsi
	movq %rsi, (%rcx)
	movl %esi, %eax
	shrl $8, %eax
	movl %eax, %eax
	movswq %ax, %rax
	movb %r8b, 4(%rcx)
	movl %r8d, %ecx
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
	popq %rsi
	ret
/* end function four */

