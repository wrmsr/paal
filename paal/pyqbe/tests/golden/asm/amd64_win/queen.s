.text
.balign 16
.globl chk
chk:
	endbr64
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	pushq %rsi
	pushq %rdi
	movslq %ecx, %rdi
	imulq $8, %rdi, %rdi
	movslq %edx, %r8
	imulq $4, %r8, %r8
	xorl %esi, %esi
	xorl %eax, %eax
Lbb1:
	movl glo1(%rip), %ebx
	cmpl %ebx, %esi
	jge Lbb11
	movq glo3(%rip), %r10
	movq (%r10, %rdi, 1), %r11
	movslq %esi, %r9
	movl (%r11, %r9, 4), %r11d
	addl %r11d, %eax
	movq (%r10, %r9, 8), %r9
	movl (%r9, %r8, 1), %r9d
	addl %r9d, %eax
	leal (%rcx, %rsi, 1), %r11d
	cmpl %ebx, %r11d
	setl %r12b
	movzbl %r12b, %r12d
	leal (%rdx, %rsi, 1), %r9d
	cmpl %ebx, %r9d
	setl %r14b
	movzbl %r14b, %r14d
	movslq %r11d, %r11
	imulq $8, %r11, %r11
	movslq %r9d, %r13
	imulq $4, %r13, %r13
	testl %r12d, %r14d
	jz Lbb4
	movq (%r10, %r11, 1), %r9
	movl (%r9, %r13, 1), %r9d
	addl %r9d, %eax
Lbb4:
	movl %edx, %r9d
	subl %esi, %r9d
	testl %r9d, %r9d
	setge %bl
	movzbl %bl, %ebx
	movslq %r9d, %r9
	imulq $4, %r9, %r9
	testl %r12d, %ebx
	jz Lbb6
	movq (%r10, %r11, 1), %r11
	movl (%r11, %r9, 1), %r11d
	addl %r11d, %eax
Lbb6:
	movl %ecx, %r11d
	subl %esi, %r11d
	testl %r11d, %r11d
	setge %r12b
	movzbl %r12b, %r12d
	movslq %r11d, %r11
	imulq $8, %r11, %r11
	testl %r14d, %r12d
	jz Lbb8
	movq (%r10, %r11, 1), %r14
	movl (%r13, %r14, 1), %r13d
	addl %r13d, %eax
Lbb8:
	testl %ebx, %r12d
	jz Lbb10
	movq (%r10, %r11, 1), %r10
	movl (%r9, %r10, 1), %r9d
	addl %r9d, %eax
Lbb10:
	addl $1, %esi
	jmp Lbb1
Lbb11:
	popq %rdi
	popq %rsi
	popq %r14
	popq %r13
	popq %r12
	popq %rbx
	ret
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
	pushq %rsi
	pushq %rdi
	movl %ecx, %esi
	movl glo1(%rip), %eax
	cmpl %eax, %esi
	jz Lbb19
	movslq %esi, %rdi
	imulq $4, %rdi, %rdi
	leal 1(%rsi), %r12d
	xorl %ebx, %ebx
Lbb14:
	movl glo1(%rip), %eax
	cmpl %eax, %ebx
	jge Lbb18
	subq $32, %rsp
	movl %esi, %edx
	movl %ebx, %ecx
	callq chk
	subq $-32, %rsp
	testl %eax, %eax
	jnz Lbb17
	movq glo3(%rip), %rax
	movslq %ebx, %r13
	movq (%rax, %r13, 8), %rcx
	movl (%rcx, %rdi, 1), %eax
	addl $1, %eax
	movl %eax, (%rcx, %rdi, 1)
	subq $32, %rsp
	movl %r12d, %ecx
	callq go
	subq $-32, %rsp
	movq glo3(%rip), %rax
	movq (%rax, %r13, 8), %rcx
	movl (%rdi, %rcx, 1), %eax
	subl $1, %eax
	movl %eax, (%rdi, %rcx, 1)
Lbb17:
	addl $1, %ebx
	jmp Lbb14
Lbb18:
	xorl %eax, %eax
	jmp Lbb20
Lbb19:
	movl glo2(%rip), %eax
	addl $1, %eax
	movl %eax, glo2(%rip)
	xorl %eax, %eax
Lbb20:
	popq %rdi
	popq %rsi
	popq %r13
	popq %r12
	popq %rbx
	leave
	ret
/* end function go */

.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $8, %rsp
	pushq %rsi
	movl $8, glo1(%rip)
	subq $32, %rsp
	movl $8, %edx
	movl $8, %ecx
	callq calloc
	subq $-32, %rsp
	movq %rax, glo3(%rip)
	xorl %esi, %esi
Lbb22:
	movl glo1(%rip), %ecx
	cmpl %ecx, %esi
	jge Lbb24
	subq $32, %rsp
	movl $4, %edx
	callq calloc
	subq $-32, %rsp
	movq glo3(%rip), %rcx
	movslq %esi, %rdx
	movq %rax, (%rcx, %rdx, 8)
	addl $1, %esi
	jmp Lbb22
Lbb24:
	subq $32, %rsp
	xorl %ecx, %ecx
	callq go
	subq $-32, %rsp
	movl glo2(%rip), %eax
	cmpl $92, %eax
	setnz %al
	movzbl %al, %eax
	popq %rsi
	leave
	ret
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

