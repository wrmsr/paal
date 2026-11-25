.text
.balign 16
.globl qbeprint0
qbeprint0:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $232, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	pushq %rbx
	movl $2122789, -216(%rbp)
	movl $2123557, -220(%rbp)
	movl $0, -212(%rbp)
	leaq 1(%rdi), %rbx
	movl $8, -208(%rbp)
	movl $48, -204(%rbp)
	leaq 16(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
.p2align 4
.Lbb1:
	movsbl (%rbx), %eax
	testl %eax, %eax
	jz .Lbb11
	addq $3, %rbx
	cmpl $103, %eax
	jz .Lbb7
	movslq -208(%rbp), %rcx
	cmpl $48, %ecx
	jb .Lbb5
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb6
.Lbb5:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $8, %ecx
	movl %ecx, -208(%rbp)
.Lbb6:
	movl (%rax), %esi
	leaq -216(%rbp), %rdi
	xorl %eax, %eax
	callq printf
	jmp .Lbb1
.Lbb7:
	movslq -204(%rbp), %rcx
	cmpl $176, %ecx
	jb .Lbb9
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb10
.Lbb9:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $16, %ecx
	movl %ecx, -204(%rbp)
.Lbb10:
	movsd (%rax), %xmm0
	leaq -220(%rbp), %rdi
	movl $1, %eax
	callq printf
	jmp .Lbb1
.Lbb11:
	leaq -212(%rbp), %rdi
	callq puts
	popq %rbx
	leave
	ret
.type qbeprint0, @function
.size qbeprint0, .-qbeprint0
/* end function qbeprint0 */

.text
.balign 16
.globl qbecall0
qbecall0:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $208, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	movl $8, -208(%rbp)
	movl $48, -204(%rbp)
	leaq 16(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
	leaq -208(%rbp), %rsi
	callq print
	leave
	ret
.type qbecall0, @function
.size qbecall0, .-qbecall0
/* end function qbecall0 */

.text
.balign 16
.globl qbeprint1
qbeprint1:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $232, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	pushq %rbx
	movl $2122789, -216(%rbp)
	movl $2123557, -220(%rbp)
	movl $0, -212(%rbp)
	leaq 1(%rsi), %rbx
	movl $16, -208(%rbp)
	movl $48, -204(%rbp)
	leaq 16(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
.p2align 4
.Lbb14:
	movsbl (%rbx), %eax
	testl %eax, %eax
	jz .Lbb24
	addq $3, %rbx
	cmpl $103, %eax
	jz .Lbb20
	movslq -208(%rbp), %rcx
	cmpl $48, %ecx
	jb .Lbb18
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb19
.Lbb18:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $8, %ecx
	movl %ecx, -208(%rbp)
.Lbb19:
	movl (%rax), %esi
	leaq -216(%rbp), %rdi
	xorl %eax, %eax
	callq printf
	jmp .Lbb14
.Lbb20:
	movslq -204(%rbp), %rcx
	cmpl $176, %ecx
	jb .Lbb22
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb23
.Lbb22:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $16, %ecx
	movl %ecx, -204(%rbp)
.Lbb23:
	movsd (%rax), %xmm0
	leaq -220(%rbp), %rdi
	movl $1, %eax
	callq printf
	jmp .Lbb14
.Lbb24:
	leaq -212(%rbp), %rdi
	callq puts
	popq %rbx
	leave
	ret
.type qbeprint1, @function
.size qbeprint1, .-qbeprint1
/* end function qbeprint1 */

.text
.balign 16
.globl qbecall1
qbecall1:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $208, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	movq %rsi, %rdi
	movl $16, -208(%rbp)
	movl $48, -204(%rbp)
	leaq 16(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
	leaq -208(%rbp), %rsi
	callq print
	leave
	ret
.type qbecall1, @function
.size qbecall1, .-qbecall1
/* end function qbecall1 */

.text
.balign 16
.globl qbeprint2
qbeprint2:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $232, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	pushq %rbx
	movl $2122789, -216(%rbp)
	movl $2123557, -220(%rbp)
	movl $0, -212(%rbp)
	leaq 1(%rdi), %rbx
	movl $8, -208(%rbp)
	movl $64, -204(%rbp)
	leaq 16(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
.p2align 4
.Lbb27:
	movsbl (%rbx), %eax
	testl %eax, %eax
	jz .Lbb37
	addq $3, %rbx
	cmpl $103, %eax
	jz .Lbb33
	movslq -208(%rbp), %rcx
	cmpl $48, %ecx
	jb .Lbb31
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb32
.Lbb31:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $8, %ecx
	movl %ecx, -208(%rbp)
.Lbb32:
	movl (%rax), %esi
	leaq -216(%rbp), %rdi
	xorl %eax, %eax
	callq printf
	jmp .Lbb27
.Lbb33:
	movslq -204(%rbp), %rcx
	cmpl $176, %ecx
	jb .Lbb35
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb36
.Lbb35:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $16, %ecx
	movl %ecx, -204(%rbp)
.Lbb36:
	movsd (%rax), %xmm0
	leaq -220(%rbp), %rdi
	movl $1, %eax
	callq printf
	jmp .Lbb27
.Lbb37:
	leaq -212(%rbp), %rdi
	callq puts
	popq %rbx
	leave
	ret
.type qbeprint2, @function
.size qbeprint2, .-qbeprint2
/* end function qbeprint2 */

.text
.balign 16
.globl qbecall2
qbecall2:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $208, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	movl $8, -208(%rbp)
	movl $64, -204(%rbp)
	leaq 16(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
	leaq -208(%rbp), %rsi
	callq print
	leave
	ret
.type qbecall2, @function
.size qbecall2, .-qbecall2
/* end function qbecall2 */

.text
.balign 16
.globl qbeprint3
qbeprint3:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $232, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	pushq %rbx
	movl $2122789, -216(%rbp)
	movl $2123557, -220(%rbp)
	movl $0, -212(%rbp)
	leaq 1(%r8), %rbx
	movl $40, -208(%rbp)
	movl $48, -204(%rbp)
	leaq 16(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
.p2align 4
.Lbb40:
	movsbl (%rbx), %eax
	testl %eax, %eax
	jz .Lbb50
	addq $3, %rbx
	cmpl $103, %eax
	jz .Lbb46
	movslq -208(%rbp), %rcx
	cmpl $48, %ecx
	jb .Lbb44
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb45
.Lbb44:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $8, %ecx
	movl %ecx, -208(%rbp)
.Lbb45:
	movl (%rax), %esi
	leaq -216(%rbp), %rdi
	xorl %eax, %eax
	callq printf
	jmp .Lbb40
.Lbb46:
	movslq -204(%rbp), %rcx
	cmpl $176, %ecx
	jb .Lbb48
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb49
.Lbb48:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $16, %ecx
	movl %ecx, -204(%rbp)
.Lbb49:
	movsd (%rax), %xmm0
	leaq -220(%rbp), %rdi
	movl $1, %eax
	callq printf
	jmp .Lbb40
.Lbb50:
	leaq -212(%rbp), %rdi
	callq puts
	popq %rbx
	leave
	ret
.type qbeprint3, @function
.size qbeprint3, .-qbeprint3
/* end function qbeprint3 */

.text
.balign 16
.globl qbecall3
qbecall3:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $208, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	movq %r8, %rdi
	movl $40, -208(%rbp)
	movl $48, -204(%rbp)
	leaq 16(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
	leaq -208(%rbp), %rsi
	callq print
	leave
	ret
.type qbecall3, @function
.size qbecall3, .-qbecall3
/* end function qbecall3 */

.text
.balign 16
.globl qbeprint4
qbeprint4:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $232, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	pushq %rbx
	movl $2122789, -216(%rbp)
	movl $2123557, -220(%rbp)
	movl $0, -212(%rbp)
	leaq 1(%rdi), %rbx
	movl $8, -208(%rbp)
	movl $144, -204(%rbp)
	leaq 16(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
.p2align 4
.Lbb53:
	movsbl (%rbx), %eax
	testl %eax, %eax
	jz .Lbb63
	addq $3, %rbx
	cmpl $103, %eax
	jz .Lbb59
	movslq -208(%rbp), %rcx
	cmpl $48, %ecx
	jb .Lbb57
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb58
.Lbb57:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $8, %ecx
	movl %ecx, -208(%rbp)
.Lbb58:
	movl (%rax), %esi
	leaq -216(%rbp), %rdi
	xorl %eax, %eax
	callq printf
	jmp .Lbb53
.Lbb59:
	movslq -204(%rbp), %rcx
	cmpl $176, %ecx
	jb .Lbb61
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb62
.Lbb61:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $16, %ecx
	movl %ecx, -204(%rbp)
.Lbb62:
	movsd (%rax), %xmm0
	leaq -220(%rbp), %rdi
	movl $1, %eax
	callq printf
	jmp .Lbb53
.Lbb63:
	leaq -212(%rbp), %rdi
	callq puts
	popq %rbx
	leave
	ret
.type qbeprint4, @function
.size qbeprint4, .-qbeprint4
/* end function qbeprint4 */

.text
.balign 16
.globl qbecall4
qbecall4:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $208, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	movl $8, -208(%rbp)
	movl $144, -204(%rbp)
	leaq 16(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
	leaq -208(%rbp), %rsi
	callq print
	leave
	ret
.type qbecall4, @function
.size qbecall4, .-qbecall4
/* end function qbecall4 */

.text
.balign 16
.globl qbeprint5
qbeprint5:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $232, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	pushq %rbx
	movl $2122789, -216(%rbp)
	movl $2123557, -220(%rbp)
	movl $0, -212(%rbp)
	leaq 1(%r9), %rbx
	movl $48, -208(%rbp)
	movl $160, -204(%rbp)
	leaq 16(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
.p2align 4
.Lbb66:
	movsbl (%rbx), %eax
	testl %eax, %eax
	jz .Lbb76
	addq $3, %rbx
	cmpl $103, %eax
	jz .Lbb72
	movslq -208(%rbp), %rcx
	cmpl $48, %ecx
	jb .Lbb70
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb71
.Lbb70:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $8, %ecx
	movl %ecx, -208(%rbp)
.Lbb71:
	movl (%rax), %esi
	leaq -216(%rbp), %rdi
	xorl %eax, %eax
	callq printf
	jmp .Lbb66
.Lbb72:
	movslq -204(%rbp), %rcx
	cmpl $176, %ecx
	jb .Lbb74
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb75
.Lbb74:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $16, %ecx
	movl %ecx, -204(%rbp)
.Lbb75:
	movsd (%rax), %xmm0
	leaq -220(%rbp), %rdi
	movl $1, %eax
	callq printf
	jmp .Lbb66
.Lbb76:
	leaq -212(%rbp), %rdi
	callq puts
	popq %rbx
	leave
	ret
.type qbeprint5, @function
.size qbeprint5, .-qbeprint5
/* end function qbeprint5 */

.text
.balign 16
.globl qbecall5
qbecall5:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $208, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	movq %r9, %rdi
	movl $48, -208(%rbp)
	movl $160, -204(%rbp)
	leaq 16(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
	leaq -208(%rbp), %rsi
	callq print
	leave
	ret
.type qbecall5, @function
.size qbecall5, .-qbecall5
/* end function qbecall5 */

.text
.balign 16
.globl qbeprint6
qbeprint6:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $232, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	pushq %rbx
	movq 64(%rbp), %rbx
	movl $2122789, -216(%rbp)
	movl $2123557, -220(%rbp)
	movl $0, -212(%rbp)
	addq $1, %rbx
	movl $48, -208(%rbp)
	movl $176, -204(%rbp)
	leaq 72(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
.p2align 4
.Lbb79:
	movsbl (%rbx), %eax
	testl %eax, %eax
	jz .Lbb89
	addq $3, %rbx
	cmpl $103, %eax
	jz .Lbb85
	movslq -208(%rbp), %rcx
	cmpl $48, %ecx
	jb .Lbb83
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb84
.Lbb83:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $8, %ecx
	movl %ecx, -208(%rbp)
.Lbb84:
	movl (%rax), %esi
	leaq -216(%rbp), %rdi
	xorl %eax, %eax
	callq printf
	jmp .Lbb79
.Lbb85:
	movslq -204(%rbp), %rcx
	cmpl $176, %ecx
	jb .Lbb87
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb88
.Lbb87:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $16, %ecx
	movl %ecx, -204(%rbp)
.Lbb88:
	movsd (%rax), %xmm0
	leaq -220(%rbp), %rdi
	movl $1, %eax
	callq printf
	jmp .Lbb79
.Lbb89:
	leaq -212(%rbp), %rdi
	callq puts
	popq %rbx
	leave
	ret
.type qbeprint6, @function
.size qbeprint6, .-qbeprint6
/* end function qbeprint6 */

.text
.balign 16
.globl qbecall6
qbecall6:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $208, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	movq 64(%rbp), %rax
	movl $48, -208(%rbp)
	movl $176, -204(%rbp)
	leaq 72(%rbp), %rcx
	movq %rcx, -200(%rbp)
	leaq -176(%rbp), %rcx
	movq %rcx, -192(%rbp)
	leaq -208(%rbp), %rsi
	movq %rax, %rdi
	callq print
	leave
	ret
.type qbecall6, @function
.size qbecall6, .-qbecall6
/* end function qbecall6 */

.text
.balign 16
.globl qbeprint7
qbeprint7:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $232, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	pushq %rbx
	movq 40(%rbp), %rbx
	movl $2122789, -216(%rbp)
	movl $2123557, -220(%rbp)
	movl $0, -212(%rbp)
	addq $1, %rbx
	movl $48, -208(%rbp)
	movl $48, -204(%rbp)
	leaq 48(%rbp), %rax
	movq %rax, -200(%rbp)
	leaq -176(%rbp), %rax
	movq %rax, -192(%rbp)
.p2align 4
.Lbb92:
	movsbl (%rbx), %eax
	testl %eax, %eax
	jz .Lbb102
	addq $3, %rbx
	cmpl $103, %eax
	jz .Lbb98
	movslq -208(%rbp), %rcx
	cmpl $48, %ecx
	jb .Lbb96
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb97
.Lbb96:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $8, %ecx
	movl %ecx, -208(%rbp)
.Lbb97:
	movl (%rax), %esi
	leaq -216(%rbp), %rdi
	xorl %eax, %eax
	callq printf
	jmp .Lbb92
.Lbb98:
	movslq -204(%rbp), %rcx
	cmpl $176, %ecx
	jb .Lbb100
	movq -200(%rbp), %rax
	leaq 8(%rax), %rcx
	movq %rcx, -200(%rbp)
	jmp .Lbb101
.Lbb100:
	movq -192(%rbp), %rax
	addq %rcx, %rax
	addl $16, %ecx
	movl %ecx, -204(%rbp)
.Lbb101:
	movsd (%rax), %xmm0
	leaq -220(%rbp), %rdi
	movl $1, %eax
	callq printf
	jmp .Lbb92
.Lbb102:
	leaq -212(%rbp), %rdi
	callq puts
	popq %rbx
	leave
	ret
.type qbeprint7, @function
.size qbeprint7, .-qbeprint7
/* end function qbeprint7 */

.text
.balign 16
.globl qbecall7
qbecall7:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $208, %rsp
	movq %rdi, -176(%rbp)
	movq %rsi, -168(%rbp)
	movq %rdx, -160(%rbp)
	movq %rcx, -152(%rbp)
	movq %r8, -144(%rbp)
	movq %r9, -136(%rbp)
	movaps %xmm0, -128(%rbp)
	movaps %xmm1, -112(%rbp)
	movaps %xmm2, -96(%rbp)
	movaps %xmm3, -80(%rbp)
	movaps %xmm4, -64(%rbp)
	movaps %xmm5, -48(%rbp)
	movaps %xmm6, -32(%rbp)
	movaps %xmm7, -16(%rbp)
	movq 40(%rbp), %rax
	movl $48, -208(%rbp)
	movl $48, -204(%rbp)
	leaq 48(%rbp), %rcx
	movq %rcx, -200(%rbp)
	leaq -176(%rbp), %rcx
	movq %rcx, -192(%rbp)
	leaq -208(%rbp), %rsi
	movq %rax, %rdi
	callq print
	leave
	ret
.type qbecall7, @function
.size qbecall7, .-qbecall7
/* end function qbecall7 */

.section .note.GNU-stack,"",@progbits
