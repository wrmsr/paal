.text
.balign 16
.globl qbeprint0
qbeprint0:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $56, %rsp
	pushq %rsi
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	movq %rcx, %rsi
	addq $1, %rsi
	movq %rbp, %rax
	addq $24, %rax
	movq %rax, -32(%rbp)
Lbb1:
	movsbl (%rsi), %eax
	cmpl $0, %eax
	jz Lbb5
	cmpl $103, %eax
	setz %al
	movzbl %al, %eax
	addq $3, %rsi
	cmpl $0, %eax
	jnz Lbb4
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb1
Lbb4:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb1
Lbb5:
	subq $32, %rsp
	leaq -36(%rbp), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qbeprint0 */

.text
.balign 16
.globl qbecall0
qbecall0:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movq %rbp, %rax
	addq $24, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	callq print
	subq $-32, %rsp
	leave
	ret
/* end function qbecall0 */

.text
.balign 16
.globl qbeprint1
qbeprint1:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $56, %rsp
	pushq %rsi
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	movq %rdx, %rsi
	addq $1, %rsi
	movq %rbp, %rax
	addq $32, %rax
	movq %rax, -32(%rbp)
Lbb10:
	movsbl (%rsi), %eax
	cmpl $0, %eax
	jz Lbb14
	cmpl $103, %eax
	setz %al
	movzbl %al, %eax
	addq $3, %rsi
	cmpl $0, %eax
	jnz Lbb13
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb10
Lbb13:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb10
Lbb14:
	subq $32, %rsp
	leaq -36(%rbp), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qbeprint1 */

.text
.balign 16
.globl qbecall1
qbecall1:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movq %rdx, %rcx
	movq %rbp, %rax
	addq $32, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	callq print
	subq $-32, %rsp
	leave
	ret
/* end function qbecall1 */

.text
.balign 16
.globl qbeprint2
qbeprint2:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $56, %rsp
	pushq %rsi
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	movq %rdx, %rsi
	addq $1, %rsi
	movq %rbp, %rax
	addq $32, %rax
	movq %rax, -32(%rbp)
Lbb19:
	movsbl (%rsi), %eax
	cmpl $0, %eax
	jz Lbb23
	cmpl $103, %eax
	setz %al
	movzbl %al, %eax
	addq $3, %rsi
	cmpl $0, %eax
	jnz Lbb22
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb19
Lbb22:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb19
Lbb23:
	subq $32, %rsp
	leaq -36(%rbp), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qbeprint2 */

.text
.balign 16
.globl qbecall2
qbecall2:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movq %rdx, %rcx
	movq %rbp, %rax
	addq $32, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	callq print
	subq $-32, %rsp
	leave
	ret
/* end function qbecall2 */

.text
.balign 16
.globl qbeprint3
qbeprint3:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $56, %rsp
	pushq %rsi
	movq 48(%rbp), %rax
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	movq %rax, %rsi
	addq $1, %rsi
	movq %rbp, %rax
	addq $56, %rax
	movq %rax, -32(%rbp)
Lbb28:
	movsbl (%rsi), %eax
	cmpl $0, %eax
	jz Lbb32
	cmpl $103, %eax
	setz %al
	movzbl %al, %eax
	addq $3, %rsi
	cmpl $0, %eax
	jnz Lbb31
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb28
Lbb31:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb28
Lbb32:
	subq $32, %rsp
	leaq -36(%rbp), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qbeprint3 */

.text
.balign 16
.globl qbecall3
qbecall3:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movq 48(%rbp), %rax
	movq %rax, %rcx
	movq %rbp, %rax
	addq $56, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	callq print
	subq $-32, %rsp
	leave
	ret
/* end function qbecall3 */

.text
.balign 16
.globl qbeprint4
qbeprint4:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $56, %rsp
	pushq %rsi
	movq 64(%rbp), %rax
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	movq %rax, %rsi
	addq $1, %rsi
	movq %rbp, %rax
	addq $72, %rax
	movq %rax, -32(%rbp)
Lbb37:
	movsbl (%rsi), %eax
	cmpl $0, %eax
	jz Lbb41
	cmpl $103, %eax
	setz %al
	movzbl %al, %eax
	addq $3, %rsi
	cmpl $0, %eax
	jnz Lbb40
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb37
Lbb40:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb37
Lbb41:
	subq $32, %rsp
	leaq -36(%rbp), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qbeprint4 */

.text
.balign 16
.globl qbecall4
qbecall4:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movq 64(%rbp), %rcx
	movq %rbp, %rax
	addq $72, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	callq print
	subq $-32, %rsp
	leave
	ret
/* end function qbecall4 */

.text
.balign 16
.globl qbeprint5
qbeprint5:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $56, %rsp
	pushq %rsi
	movq 112(%rbp), %rax
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	movq %rax, %rsi
	addq $1, %rsi
	movq %rbp, %rax
	addq $120, %rax
	movq %rax, -32(%rbp)
Lbb46:
	movsbl (%rsi), %eax
	cmpl $0, %eax
	jz Lbb50
	cmpl $103, %eax
	setz %al
	movzbl %al, %eax
	addq $3, %rsi
	cmpl $0, %eax
	jnz Lbb49
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb46
Lbb49:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb46
Lbb50:
	subq $32, %rsp
	leaq -36(%rbp), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qbeprint5 */

.text
.balign 16
.globl qbecall5
qbecall5:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movq 112(%rbp), %rax
	movq %rax, %rcx
	movq %rbp, %rax
	addq $120, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	callq print
	subq $-32, %rsp
	leave
	ret
/* end function qbecall5 */

.text
.balign 16
.globl qbeprint6
qbeprint6:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $56, %rsp
	pushq %rsi
	movq 176(%rbp), %rax
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	movq %rax, %rsi
	addq $1, %rsi
	movq %rbp, %rax
	addq $184, %rax
	movq %rax, -32(%rbp)
Lbb55:
	movsbl (%rsi), %eax
	cmpl $0, %eax
	jz Lbb59
	cmpl $103, %eax
	setz %al
	movzbl %al, %eax
	addq $3, %rsi
	cmpl $0, %eax
	jnz Lbb58
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb55
Lbb58:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb55
Lbb59:
	subq $32, %rsp
	leaq -36(%rbp), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qbeprint6 */

.text
.balign 16
.globl qbecall6
qbecall6:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movq 176(%rbp), %rax
	movq %rax, %rcx
	movq %rbp, %rax
	addq $184, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	callq print
	subq $-32, %rsp
	leave
	ret
/* end function qbecall6 */

.text
.balign 16
.globl qbeprint7
qbeprint7:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $56, %rsp
	pushq %rsi
	movq 88(%rbp), %rax
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	movq %rax, %rsi
	addq $1, %rsi
	movq %rbp, %rax
	addq $96, %rax
	movq %rax, -32(%rbp)
Lbb64:
	movsbl (%rsi), %eax
	cmpl $0, %eax
	jz Lbb68
	cmpl $103, %eax
	setz %al
	movzbl %al, %eax
	addq $3, %rsi
	cmpl $0, %eax
	jnz Lbb67
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb64
Lbb67:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb64
Lbb68:
	subq $32, %rsp
	leaq -36(%rbp), %rcx
	callq puts
	subq $-32, %rsp
	popq %rsi
	leave
	ret
/* end function qbeprint7 */

.text
.balign 16
.globl qbecall7
qbecall7:
	endbr64
	movq %rcx, 0x8(%rsp)
	movq %rdx, 0x10(%rsp)
	movq %r8, 0x18(%rsp)
	movq %r9, 0x20(%rsp)
	pushq %rbp
	movq %rsp, %rbp
	subq $32, %rsp
	movq 88(%rbp), %rax
	movq %rax, %rcx
	movq %rbp, %rax
	addq $96, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	callq print
	subq $-32, %rsp
	leave
	ret
/* end function qbecall7 */

