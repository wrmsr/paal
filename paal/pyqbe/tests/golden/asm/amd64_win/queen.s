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
	movslq %ecx, %rax
	imulq $8, %rax, %rdi
	movslq %edx, %rax
	imulq $4, %rax, %r8
	movl $0, %esi
	movl $0, %eax
Lbb2:
	movl glo1(%rip), %r9d
	cmpl %r9d, %esi
	jge Lbb12
	movq glo3(%rip), %r10
	movq (%r10, %rdi, 1), %rbx
	movslq %esi, %r11
	movl (%rbx, %r11, 4), %ebx
	addl %ebx, %eax
	movq (%r10, %r11, 8), %r11
	movl (%r11, %r8, 1), %r11d
	addl %r11d, %eax
	movl %ecx, %r11d
	addl %esi, %r11d
	cmpl %r9d, %r11d
	setl %r12b
	movzbl %r12b, %r12d
	movl %edx, %ebx
	addl %esi, %ebx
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
	jz Lbb5
	movq (%r10, %r11, 1), %r9
	movl (%r9, %r13, 1), %r9d
	addl %r9d, %eax
Lbb5:
	movl %edx, %r9d
	subl %esi, %r9d
	cmpl $0, %r9d
	setge %bl
	movzbl %bl, %ebx
	andl %ebx, %r12d
	movslq %r9d, %r9
	imulq $4, %r9, %r9
	cmpl $0, %r12d
	jz Lbb7
	movq (%r10, %r11, 1), %r11
	movl (%r11, %r9, 1), %r11d
	addl %r11d, %eax
Lbb7:
	movl %ecx, %r11d
	subl %esi, %r11d
	cmpl $0, %r11d
	setge %r12b
	movzbl %r12b, %r12d
	andl %r12d, %r14d
	movslq %r11d, %r11
	imulq $8, %r11, %r11
	cmpl $0, %r14d
	jz Lbb9
	movq (%r10, %r11, 1), %r14
	movl (%r13, %r14, 1), %r13d
	addl %r13d, %eax
Lbb9:
	testl %ebx, %r12d
	jz Lbb11
	movq (%r10, %r11, 1), %r10
	movl (%r9, %r10, 1), %r9d
	addl %r9d, %eax
Lbb11:
	addl $1, %esi
	jmp Lbb2
Lbb12:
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
	movl glo1(%rip), %eax
	cmpl %eax, %ecx
	jz Lbb21
	movslq %ecx, %rax
	imulq $4, %rax, %rsi
	movl %ecx, %ebx
	addl $1, %ebx
	movl $0, %edi
Lbb16:
	movl glo1(%rip), %eax
	cmpl %eax, %edi
	jge Lbb20
	subq $32, %rsp
	movl %ecx, %edx
	movl %ecx, %r12d
	movl %edi, %ecx
	callq chk
	movl %r12d, %ecx
	subq $-32, %rsp
	cmpl $0, %eax
	jnz Lbb19
	movq glo3(%rip), %rax
	movslq %edi, %r12
	movq (%rax, %r12, 8), %rdx
	movl (%rdx, %rsi, 1), %eax
	addl $1, %eax
	movl %eax, (%rdx, %rsi, 1)
	subq $32, %rsp
	movl %ecx, %r13d
	movl %ebx, %ecx
	callq go
	movl %r13d, %ecx
	subq $-32, %rsp
	movq glo3(%rip), %rax
	movq (%rax, %r12, 8), %rdx
	movl (%rsi, %rdx, 1), %eax
	subl $1, %eax
	movl %eax, (%rsi, %rdx, 1)
Lbb19:
	addl $1, %edi
	jmp Lbb16
Lbb20:
	movl $0, %eax
	jmp Lbb22
Lbb21:
	movl glo2(%rip), %eax
	addl $1, %eax
	movl %eax, glo2(%rip)
	movl $0, %eax
Lbb22:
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
	movl $0, %esi
Lbb25:
	movl glo1(%rip), %ecx
	cmpl %ecx, %esi
	jge Lbb27
	subq $32, %rsp
	movl $4, %edx
	callq calloc
	subq $-32, %rsp
	movq glo3(%rip), %rcx
	movslq %esi, %rdx
	movq %rax, (%rcx, %rdx, 8)
	addl $1, %esi
	jmp Lbb25
Lbb27:
	subq $32, %rsp
	movl $0, %ecx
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

