.text
.balign 16
.globl shr
shr:
	endbr64
	pushq %rsi
	pushq %rdi
	movq 56(%rsp), %rsi
	movl %r9d, %eax
	movl %r8d, %edi
	xchgq %rdx, %rcx
	subl %edi, %ecx
	movl %ecx, (%rdx)
	movl %esi, %ecx
	shrl %cl, %eax
	testl %eax, %eax
	jnz Lbb2
	movl $2, %eax
	jmp Lbb3
Lbb2:
	movl $1, %eax
Lbb3:
	popq %rdi
	popq %rsi
	ret
/* end function shr */

.text
.balign 16
.globl sar
sar:
	endbr64
	pushq %rsi
	pushq %rdi
	movq 56(%rsp), %rsi
	movl %r9d, %eax
	movl %r8d, %edi
	xchgq %rdx, %rcx
	subl %edi, %ecx
	movl %ecx, (%rdx)
	movl %esi, %ecx
	sarl %cl, %eax
	testl %eax, %eax
	jnz Lbb6
	movl $2, %eax
	jmp Lbb7
Lbb6:
	movl $1, %eax
Lbb7:
	popq %rdi
	popq %rsi
	ret
/* end function sar */

.text
.balign 16
.globl shll
shll:
	endbr64
	pushq %rsi
	pushq %rdi
	movq 56(%rsp), %rsi
	movq %r9, %rax
	movq %r8, %rdi
	xchgq %rdx, %rcx
	subq %rdi, %rcx
	movq %rcx, (%rdx)
	movl %esi, %ecx
	shlq %cl, %rax
	testq %rax, %rax
	jnz Lbb10
	movl $2, %eax
	jmp Lbb11
Lbb10:
	movl $1, %eax
Lbb11:
	popq %rdi
	popq %rsi
	ret
/* end function shll */

.text
.balign 16
.globl zero
zero:
	endbr64
	pushq %rsi
	pushq %rdi
	movq 56(%rsp), %rsi
	movl %r9d, %eax
	movl %r8d, %edi
	xchgq %rdx, %rcx
	subl %edi, %ecx
	movl %ecx, (%rdx)
	movl %esi, %ecx
	shrl %cl, %eax
	testl %eax, %eax
	jnz Lbb14
	movl $2, %eax
	jmp Lbb15
Lbb14:
	movl $1, %eax
Lbb15:
	popq %rdi
	popq %rsi
	ret
/* end function zero */

.text
.balign 16
.globl con
con:
	endbr64
	movl %edx, %eax
	subl %r8d, %eax
	movl %eax, (%rcx)
	movl %r9d, %eax
	shrl $3, %eax
	jnz Lbb18
	movl $2, %eax
	jmp Lbb19
Lbb18:
	movl $1, %eax
Lbb19:
	ret
/* end function con */

