.data
.balign 8
fmt1:
	.ascii "t1: %s\n"
	.byte 0
/* end data */

.data
.balign 8
fmt2:
	.ascii "t2: %d\n"
	.byte 0
/* end data */

.data
.balign 8
fmt3:
	.ascii "t3: %f %d\n"
	.byte 0
/* end data */

.data
.balign 8
fmt4:
	.ascii "t4: %d %f\n"
	.byte 0
/* end data */

.data
.balign 8
fmt5:
	.ascii "t5: %f %lld\n"
	.byte 0
/* end data */

.data
.balign 8
fmt6:
	.ascii "t6: %s\n"
	.byte 0
/* end data */

.data
.balign 8
fmt7:
	.ascii "t7: %f %f\n"
	.byte 0
/* end data */

.data
.balign 8
fmt8:
	.ascii "t8: %d %d %d %d\n"
	.byte 0
/* end data */

.data
.balign 8
fmt9:
	.ascii "t9: %d %f\n"
	.byte 0
/* end data */

.data
.balign 8
fmta:
	.ascii "ta: %d %f\n"
	.byte 0
/* end data */

.data
.balign 8
fmtb:
	.ascii "tb: %d %d %f\n"
	.byte 0
/* end data */

.text
.balign 16
.globl test
test:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $144, %rsp
	subq $32, %rsp
	leaq -24(%rbp), %rcx
	callq t1
	movq %rax, %rdx
	subq $-32, %rsp
	subq $32, %rsp
	leaq fmt1(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	callq t2
	movq %rax, -32(%rbp)
	subq $-32, %rsp
	movl -32(%rbp), %edx
	subq $32, %rsp
	leaq fmt2(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	callq t3
	movq %rax, -40(%rbp)
	subq $-32, %rsp
	movss -40(%rbp), %xmm0
	movl -36(%rbp), %r8d
	cvtss2sd %xmm0, %xmm1
	subq $32, %rsp
	leaq fmt3(%rip), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	leaq -56(%rbp), %rcx
	callq t4
	subq $-32, %rsp
	movl (%rax), %edx
	movsd 8(%rax), %xmm2
	subq $32, %rsp
	leaq fmt4(%rip), %rcx
	movq %xmm2, %r8
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	leaq -72(%rbp), %rcx
	callq t5
	subq $-32, %rsp
	movss (%rax), %xmm0
	cvtss2sd %xmm0, %xmm1
	movq 8(%rax), %r8
	subq $32, %rsp
	leaq fmt5(%rip), %rcx
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	leaq -88(%rbp), %rcx
	callq t6
	movq %rax, %rdx
	subq $-32, %rsp
	subq $32, %rsp
	leaq fmt6(%rip), %rcx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	leaq -104(%rbp), %rcx
	callq t7
	subq $-32, %rsp
	movss (%rax), %xmm0
	cvtss2sd %xmm0, %xmm1
	movsd 8(%rax), %xmm2
	subq $32, %rsp
	leaq fmt7(%rip), %rcx
	movq %xmm2, %r8
	movq %xmm1, %rdx
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	leaq -120(%rbp), %rcx
	callq t8
	subq $-32, %rsp
	movl (%rax), %edx
	movl 4(%rax), %r8d
	movl 8(%rax), %r9d
	movl 12(%rax), %eax
	subq $48, %rsp
	movq %rsp, %rcx
	movq %rax, 32(%rcx)
	leaq fmt8(%rip), %rcx
	callq printf
	subq $-48, %rsp
	subq $32, %rsp
	callq t9
	movq %rax, -128(%rbp)
	subq $-32, %rsp
	movl -128(%rbp), %edx
	movss -124(%rbp), %xmm0
	cvtss2sd %xmm0, %xmm2
	subq $32, %rsp
	leaq fmt9(%rip), %rcx
	movq %xmm2, %r8
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	callq ta
	movq %rax, -136(%rbp)
	subq $-32, %rsp
	movsbl -136(%rbp), %edx
	movss -132(%rbp), %xmm0
	cvtss2sd %xmm0, %xmm2
	subq $32, %rsp
	leaq fmta(%rip), %rcx
	movq %xmm2, %r8
	callq printf
	subq $-32, %rsp
	subq $32, %rsp
	callq tb
	movq %rax, -144(%rbp)
	subq $-32, %rsp
	movsbl -144(%rbp), %edx
	movsbl -143(%rbp), %r8d
	movss -140(%rbp), %xmm0
	cvtss2sd %xmm0, %xmm3
	subq $32, %rsp
	leaq fmtb(%rip), %rcx
	movq %xmm3, %r9
	callq printf
	subq $-32, %rsp
	leave
	ret
/* end function test */

