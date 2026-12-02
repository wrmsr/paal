.text
.balign 16
.globl chk
chk:
	endbr64
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	movslq %edi, %rdx
	movslq %esi, %r8
	xorl %ecx, %ecx
	xorl %eax, %eax
.p2align 4
.Lbb1:
	movl glo1(%rip), %ebx
	cmpl %ebx, %ecx
	jge .Lbb11
	movq glo3(%rip), %r9
	movq (%r9, %rdx, 8), %r11
	movslq %ecx, %r10
	addl (%r11, %r10, 4), %eax
	movq (%r9, %r10, 8), %r10
	addl (%r10, %r8, 4), %eax
	leal (%rdi, %rcx, 1), %r11d
	cmpl %ebx, %r11d
	setl %r12b
	movzbl %r12b, %r12d
	leal (%rsi, %rcx, 1), %r10d
	cmpl %ebx, %r10d
	setl %r13b
	movzbl %r13b, %r13d
	movslq %r11d, %r11
	movslq %r10d, %r14
	testl %r12d, %r13d
	jz .Lbb4
	movq (%r9, %r11, 8), %r10
	addl (%r10, %r14, 4), %eax
.Lbb4:
	movl %esi, %r10d
	subl %ecx, %r10d
	testl %r10d, %r10d
	setge %bl
	movzbl %bl, %ebx
	movslq %r10d, %r10
	testl %r12d, %ebx
	jz .Lbb6
	movq (%r9, %r11, 8), %r11
	addl (%r11, %r10, 4), %eax
.Lbb6:
	movl %edi, %r11d
	subl %ecx, %r11d
	testl %r11d, %r11d
	setge %r12b
	movzbl %r12b, %r12d
	movslq %r11d, %r11
	testl %r13d, %r12d
	jz .Lbb8
	movq (%r9, %r11, 8), %r13
	addl (%r13, %r14, 4), %eax
.Lbb8:
	testl %ebx, %r12d
	jz .Lbb10
	movq (%r9, %r11, 8), %r9
	addl (%r9, %r10, 4), %eax
.Lbb10:
	addl $1, %ecx
	jmp .Lbb1
.Lbb11:
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	ret
.type chk, @function
.size chk, .-chk
/* end function chk */

.text
.balign 16
.globl go
go:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $8, %rsp
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	pushq %r15
	movl %edi, %ebx
	movl glo1(%rip), %eax
	cmpl %eax, %ebx
	jz .Lbb19
	movslq %ebx, %r12
	leal 1(%rbx), %r14d
	xorl %r13d, %r13d
.p2align 4
.Lbb14:
	movl glo1(%rip), %eax
	cmpl %eax, %r13d
	jge .Lbb18
	movl %ebx, %esi
	movl %r13d, %edi
	callq chk
	testl %eax, %eax
	jnz .Lbb17
	movq glo3(%rip), %rax
	movslq %r13d, %r15
	movq (%rax, %r15, 8), %rcx
	movl (%rcx, %r12, 4), %eax
	addl $1, %eax
	movl %eax, (%rcx, %r12, 4)
	movl %r14d, %edi
	callq go
	movq glo3(%rip), %rax
	movq (%rax, %r15, 8), %rcx
	movl (%rcx, %r12, 4), %eax
	subl $1, %eax
	movl %eax, (%rcx, %r12, 4)
.Lbb17:
	addl $1, %r13d
	jmp .Lbb14
.Lbb18:
	xorl %eax, %eax
	jmp .Lbb20
.Lbb19:
	movl glo2(%rip), %eax
	addl $1, %eax
	movl %eax, glo2(%rip)
	xorl %eax, %eax
.Lbb20:
	popq %r15
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	leave
	ret
.type go, @function
.size go, .-go
/* end function go */

.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $8, %rsp
	pushq %rbx
	movl $8, glo1(%rip)
	movl $8, %esi
	movl $8, %edi
	callq calloc
	movq %rax, glo3(%rip)
	xorl %ebx, %ebx
.p2align 4
.Lbb22:
	movl glo1(%rip), %edi
	cmpl %edi, %ebx
	jge .Lbb24
	movl $4, %esi
	callq calloc
	movq glo3(%rip), %rcx
	movslq %ebx, %rdx
	movq %rax, (%rcx, %rdx, 8)
	addl $1, %ebx
	jmp .Lbb22
.Lbb24:
	xorl %edi, %edi
	callq go
	movl glo2(%rip), %eax
	cmpl $92, %eax
	setnz %al
	movzbl %al, %eax
	popq %rbx
	leave
	ret
.type main, @function
.size main, .-main
/* end function main */

.data
.balign 8
glo1:
	.int 0
/* end data */

.data
.balign 8
glo2:
	.int 0
/* end data */

.data
.balign 8
glo3:
	.quad 0
/* end data */

.section .note.GNU-stack,"",@progbits
