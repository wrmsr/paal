# a hostile but ABI-conforming safepoint(): counts the call, then
# destroys every caller-saved register, vector registers included
.data
.globl breaker
breaker: .long 1
.globl polls
polls: .quad 0
.text
.globl safepoint
safepoint:
	incq polls(%rip)
	movq $-1, %rax
	movq %rax, %rcx
	movq %rax, %rdx
	movq %rax, %rsi
	movq %rax, %rdi
	movq %rax, %r8
	movq %rax, %r9
	movq %rax, %r10
	movq %rax, %r11
	pcmpeqd %xmm0, %xmm0
	movaps %xmm0, %xmm1
	movaps %xmm0, %xmm2
	movaps %xmm0, %xmm3
	movaps %xmm0, %xmm4
	movaps %xmm0, %xmm5
	movaps %xmm0, %xmm6
	movaps %xmm0, %xmm7
	movaps %xmm0, %xmm8
	movaps %xmm0, %xmm9
	movaps %xmm0, %xmm10
	movaps %xmm0, %xmm11
	movaps %xmm0, %xmm12
	movaps %xmm0, %xmm13
	movaps %xmm0, %xmm14
	movaps %xmm0, %xmm15
	ret
.section .note.GNU-stack,"",@progbits
