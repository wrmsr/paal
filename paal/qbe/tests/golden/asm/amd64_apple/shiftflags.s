.text
.balign 16
.globl _shr
_shr:
	endbr64
	movl %ecx, %eax
	movl %r8d, %ecx
	negl %edx
	addl %esi, %edx
	movl %edx, (%rdi)
	shrl %cl, %eax
	testl %eax, %eax
	jnz Lbb2
	movl $2, %eax
	jmp Lbb3
Lbb2:
	movl $1, %eax
Lbb3:
	ret
/* end function shr */

.text
.balign 16
.globl _sar
_sar:
	endbr64
	movl %ecx, %eax
	movl %r8d, %ecx
	negl %edx
	addl %esi, %edx
	movl %edx, (%rdi)
	sarl %cl, %eax
	testl %eax, %eax
	jnz Lbb6
	movl $2, %eax
	jmp Lbb7
Lbb6:
	movl $1, %eax
Lbb7:
	ret
/* end function sar */

.text
.balign 16
.globl _shll
_shll:
	endbr64
	movq %rcx, %rax
	movq %r8, %rcx
	negq %rdx
	addq %rsi, %rdx
	movq %rdx, (%rdi)
	shlq %cl, %rax
	testq %rax, %rax
	jnz Lbb10
	movl $2, %eax
	jmp Lbb11
Lbb10:
	movl $1, %eax
Lbb11:
	ret
/* end function shll */

.text
.balign 16
.globl _zero
_zero:
	endbr64
	movl %ecx, %eax
	movl %r8d, %ecx
	negl %edx
	addl %esi, %edx
	movl %edx, (%rdi)
	shrl %cl, %eax
	testl %eax, %eax
	jnz Lbb14
	movl $2, %eax
	jmp Lbb15
Lbb14:
	movl $1, %eax
Lbb15:
	ret
/* end function zero */

.text
.balign 16
.globl _con
_con:
	endbr64
	movl %esi, %eax
	subl %edx, %eax
	movl %eax, (%rdi)
	movl %ecx, %eax
	shrl $3, %eax
	jnz Lbb18
	movl $2, %eax
	jmp Lbb19
Lbb18:
	movl $1, %eax
Lbb19:
	ret
/* end function con */

