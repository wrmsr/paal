.text
.balign 16
.globl chk
chk:
	endbr64
	pushq %rbx
	pushq %r12
	pushq %r13
	pushq %r14
	movslq %edi, %rax
	imulq $8, %rax, %rdx
	movslq %esi, %rax
	imulq $4, %rax, %r8
	movl $0, %ecx
	movl $0, %eax
.p2align 4
.Lbb2:
	movl glo1(%rip), %r9d
	cmpl %r9d, %ecx
	jge .Lbb12
	movq glo3(%rip), %r10
	movq (%r10, %rdx, 1), %rbx
	movslq %ecx, %r11
	movl (%rbx, %r11, 4), %ebx
	addl %ebx, %eax
	movq (%r10, %r11, 8), %r11
	movl (%r11, %r8, 1), %r11d
	addl %r11d, %eax
	leal (%rdi, %rcx, 1), %r11d
	cmpl %r9d, %r11d
	setl %r12b
	movzbl %r12b, %r12d
	leal (%rsi, %rcx, 1), %ebx
	cmpl %r9d, %ebx
	setl %r14b
	movzbl %r14b, %r14d
	movl %r12d, %r9d
	andl %r14d, %r9d
	movslq %r11d, %r11
	imulq $8, %r11, %r11
	movslq %ebx, %rbx
	imulq $4, %rbx, %r13
	cmpl $0, %r9d
	jz .Lbb5
	movq (%r10, %r11, 1), %r9
	movl (%r9, %r13, 1), %r9d
	addl %r9d, %eax
.Lbb5:
	movl %esi, %r9d
	subl %ecx, %r9d
	cmpl $0, %r9d
	setge %bl
	movzbl %bl, %ebx
	andl %ebx, %r12d
	movslq %r9d, %r9
	imulq $4, %r9, %r9
	cmpl $0, %r12d
	jz .Lbb7
	movq (%r10, %r11, 1), %r11
	movl (%r11, %r9, 1), %r11d
	addl %r11d, %eax
.Lbb7:
	movl %edi, %r11d
	subl %ecx, %r11d
	cmpl $0, %r11d
	setge %r12b
	movzbl %r12b, %r12d
	andl %r12d, %r14d
	movslq %r11d, %r11
	imulq $8, %r11, %r11
	cmpl $0, %r14d
	jz .Lbb9
	movq (%r10, %r11, 1), %r14
	movl (%r13, %r14, 1), %r13d
	addl %r13d, %eax
.Lbb9:
	testl %ebx, %r12d
	jz .Lbb11
	movq (%r10, %r11, 1), %r10
	movl (%r9, %r10, 1), %r9d
	addl %r9d, %eax
.Lbb11:
	addl $1, %ecx
	jmp .Lbb2
.Lbb12:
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
	jz .Lbb21
	movslq %ebx, %rax
	imulq $4, %rax, %r12
	leal 1(%rbx), %r14d
	movl $0, %r13d
.p2align 4
.Lbb16:
	movl glo1(%rip), %eax
	cmpl %eax, %r13d
	jge .Lbb20
	movl %ebx, %esi
	movl %r13d, %edi
	callq chk
	cmpl $0, %eax
	jnz .Lbb19
	movq glo3(%rip), %rax
	movslq %r13d, %r15
	movq (%rax, %r15, 8), %rcx
	movl (%rcx, %r12, 1), %eax
	addl $1, %eax
	movl %eax, (%rcx, %r12, 1)
	movl %r14d, %edi
	callq go
	movq glo3(%rip), %rax
	movq (%rax, %r15, 8), %rcx
	movl (%r12, %rcx, 1), %eax
	subl $1, %eax
	movl %eax, (%r12, %rcx, 1)
.Lbb19:
	addl $1, %r13d
	jmp .Lbb16
.Lbb20:
	movl $0, %eax
	jmp .Lbb22
.Lbb21:
	movl glo2(%rip), %eax
	addl $1, %eax
	movl %eax, glo2(%rip)
	movl $0, %eax
.Lbb22:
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
	movl $0, %ebx
.p2align 4
.Lbb25:
	movl glo1(%rip), %edi
	cmpl %edi, %ebx
	jge .Lbb27
	movl $4, %esi
	callq calloc
	movq glo3(%rip), %rcx
	movslq %ebx, %rdx
	movq %rax, (%rcx, %rdx, 8)
	addl $1, %ebx
	jmp .Lbb25
.Lbb27:
	movl $0, %edi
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
