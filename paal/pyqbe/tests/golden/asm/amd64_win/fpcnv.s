.text
.balign 16
.globl fneg
fneg:
	endbr64
	movq %xmm0, %rax
	xorl $2147483648, %eax
	movq %rax, %xmm0
	ret
/* end function fneg */

.text
.balign 16
.globl ftrunc
ftrunc:
	endbr64
	cvttsd2sil %xmm0, %eax
	cvtsi2sd %eax, %xmm0
	ret
/* end function ftrunc */

.text
.balign 16
.globl wtos
wtos:
	endbr64
	movl %ecx, %eax
	cvtsi2ss %rax, %xmm0
	ret
/* end function wtos */

.text
.balign 16
.globl wtod
wtod:
	endbr64
	movl %ecx, %eax
	cvtsi2sd %rax, %xmm0
	ret
/* end function wtod */

.text
.balign 16
.globl ltos
ltos:
	endbr64
	pushq %rsi
	movq %rcx, %rsi
	movq %rsi, %rax
	andq $1, %rax
	movq %rsi, %rdx
	shrq $63, %rdx
	movl %edx, %ecx
	shrq %cl, %rsi
	orq %rsi, %rax
	cvtsi2ss %rax, %xmm0
	movq %xmm0, %rax
	movl %edx, %ecx
	shll $23, %ecx
	addl %ecx, %eax
	movq %rax, %xmm0
	popq %rsi
	ret
/* end function ltos */

.text
.balign 16
.globl ltod
ltod:
	endbr64
	pushq %rsi
	movq %rcx, %rsi
	movq %rsi, %rax
	andq $1, %rax
	movq %rsi, %rdx
	shrq $63, %rdx
	movl %edx, %ecx
	shrq %cl, %rsi
	orq %rsi, %rax
	cvtsi2sd %rax, %xmm0
	movq %xmm0, %rax
	movq %rdx, %rcx
	shlq $52, %rcx
	addq %rcx, %rax
	movq %rax, %xmm0
	popq %rsi
	ret
/* end function ltod */

.text
.balign 16
.globl stow
stow:
	endbr64
	cvttss2siq %xmm0, %rax
	ret
/* end function stow */

.text
.balign 16
.globl dtow
dtow:
	endbr64
	cvttsd2siq %xmm0, %rax
	ret
/* end function dtow */

.text
.balign 16
.globl stol
stol:
	endbr64
	cvttss2siq %xmm0, %rax
	movq %rax, %rdx
	sarq $63, %rdx
	addss "Lfp0"(%rip), %xmm0
	cvttss2siq %xmm0, %rcx
	andq %rdx, %rcx
	orq %rcx, %rax
	ret
/* end function stol */

.text
.balign 16
.globl dtol
dtol:
	endbr64
	cvttsd2siq %xmm0, %rax
	movq %rax, %rdx
	sarq $63, %rdx
	addsd "Lfp1"(%rip), %xmm0
	cvttsd2siq %xmm0, %rcx
	andq %rdx, %rcx
	orq %rcx, %rax
	ret
/* end function dtol */

/* floating point constants */
.section .rodata
.p2align 3
Lfp1:
	.quad -4332462841530417152 /* -9223372036854775808.000000 */

.section .rodata
.p2align 2
Lfp0:
	.int -553648128 /* -9223372036854775808.000000 */

