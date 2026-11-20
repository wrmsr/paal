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
	leaq 1(%rcx), %rsi
	leaq 24(%rbp), %rax
	movq %rax, -32(%rbp)
Lbb1:
	movsbl (%rsi), %eax
	testl %eax, %eax
	jz Lbb5
	addq $3, %rsi
	cmpl $103, %eax
	jz Lbb4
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
	leaq 24(%rbp), %rax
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
	leaq 1(%rdx), %rsi
	leaq 32(%rbp), %rax
	movq %rax, -32(%rbp)
Lbb8:
	movsbl (%rsi), %eax
	testl %eax, %eax
	jz Lbb12
	addq $3, %rsi
	cmpl $103, %eax
	jz Lbb11
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb8
Lbb11:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb8
Lbb12:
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
	leaq 32(%rbp), %rax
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
	leaq 1(%rdx), %rsi
	leaq 32(%rbp), %rax
	movq %rax, -32(%rbp)
Lbb15:
	movsbl (%rsi), %eax
	testl %eax, %eax
	jz Lbb19
	addq $3, %rsi
	cmpl $103, %eax
	jz Lbb18
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb15
Lbb18:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb15
Lbb19:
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
	leaq 32(%rbp), %rax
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
	movq 48(%rbp), %rsi
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	addq $1, %rsi
	leaq 56(%rbp), %rax
	movq %rax, -32(%rbp)
Lbb22:
	movsbl (%rsi), %eax
	testl %eax, %eax
	jz Lbb26
	addq $3, %rsi
	cmpl $103, %eax
	jz Lbb25
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb22
Lbb25:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb22
Lbb26:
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
	leaq 56(%rbp), %rcx
	movq %rcx, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	movq %rax, %rcx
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
	movq 64(%rbp), %rsi
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	addq $1, %rsi
	leaq 72(%rbp), %rax
	movq %rax, -32(%rbp)
Lbb29:
	movsbl (%rsi), %eax
	testl %eax, %eax
	jz Lbb33
	addq $3, %rsi
	cmpl $103, %eax
	jz Lbb32
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb29
Lbb32:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb29
Lbb33:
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
	leaq 72(%rbp), %rax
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
	movq 112(%rbp), %rsi
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	addq $1, %rsi
	leaq 120(%rbp), %rax
	movq %rax, -32(%rbp)
Lbb36:
	movsbl (%rsi), %eax
	testl %eax, %eax
	jz Lbb40
	addq $3, %rsi
	cmpl $103, %eax
	jz Lbb39
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb36
Lbb39:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb36
Lbb40:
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
	leaq 120(%rbp), %rcx
	movq %rcx, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	movq %rax, %rcx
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
	movq 176(%rbp), %rsi
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	addq $1, %rsi
	leaq 184(%rbp), %rax
	movq %rax, -32(%rbp)
Lbb43:
	movsbl (%rsi), %eax
	testl %eax, %eax
	jz Lbb47
	addq $3, %rsi
	cmpl $103, %eax
	jz Lbb46
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb43
Lbb46:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb43
Lbb47:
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
	leaq 184(%rbp), %rcx
	movq %rcx, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	movq %rax, %rcx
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
	movq 88(%rbp), %rsi
	movl $2122789, -40(%rbp)
	movl $2123557, -44(%rbp)
	movl $0, -36(%rbp)
	addq $1, %rsi
	leaq 96(%rbp), %rax
	movq %rax, -32(%rbp)
Lbb50:
	movsbl (%rsi), %eax
	testl %eax, %eax
	jz Lbb54
	addq $3, %rsi
	cmpl $103, %eax
	jz Lbb53
	movq -32(%rbp), %rax
	movl (%rax), %edx
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -40(%rbp), %rcx
	callq printf
	subq $-32, %rsp
	jmp Lbb50
Lbb53:
	movq -32(%rbp), %rax
	movsd (%rax), %xmm1
	addq $8, %rax
	movq %rax, -32(%rbp)
	subq $32, %rsp
	leaq -44(%rbp), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	jmp Lbb50
Lbb54:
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
	leaq 96(%rbp), %rcx
	movq %rcx, -32(%rbp)
	subq $32, %rsp
	leaq -32(%rbp), %rdx
	movq %rax, %rcx
	callq print
	subq $-32, %rsp
	leave
	ret
/* end function qbecall7 */

