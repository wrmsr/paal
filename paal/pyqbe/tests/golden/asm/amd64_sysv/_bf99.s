.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $4096, %rsp
	pushq %rbx
	pushq %r12
	movl $4096, %edx
	xorl %esi, %esi
	leaq -4096(%rbp), %rdi
	callq memset
	movq -4088(%rbp), %rax
	addq $7, %rax
	movq %rax, -4088(%rbp)
	leaq -4096(%rbp), %rax
	addq $16, %rax
	movq -4080(%rbp), %rcx
	addq $10, %rcx
	movq %rcx, -4080(%rbp)
.p2align 4
.Lbb1:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb3
	movq -8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb1
.Lbb3:
	xchgq %rax, %rcx
	addq $7, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb4:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb6
	movq -8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb4
.Lbb6:
	xchgq %rax, %rcx
	addq $10, %rax
	movq %rax, (%rcx)
	movq 8(%rcx), %rax
	addq $9, %rax
	movq %rax, 8(%rcx)
	leaq 24(%rcx), %rax
	movq 24(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 24(%rcx)
.p2align 4
.Lbb7:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb9
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb7
.Lbb9:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $14, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb10:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb12
	movq -8(%rax), %rdx
	addq $7, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb10
.Lbb12:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb13:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb15
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb13
.Lbb15:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb16:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb18
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb16
.Lbb18:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb19:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb21
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb19
.Lbb21:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb22:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb24
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb22
.Lbb24:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb25:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb27
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb25
.Lbb27:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb28:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb30
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb28
.Lbb30:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb31:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb33
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb31
.Lbb33:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb34:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb36
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb34
.Lbb36:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb37:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb39
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb37
.Lbb39:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb40:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb42
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb40
.Lbb42:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $14, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb43:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb45
	movq -8(%rax), %rdx
	addq $7, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb43
.Lbb45:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb46:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb48
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb46
.Lbb48:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb49:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb51
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb49
.Lbb51:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb52:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb54
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb52
.Lbb54:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb55:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb57
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb55
.Lbb57:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb58:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb60
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb58
.Lbb60:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb61:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb63
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb61
.Lbb63:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb64:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb66
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb64
.Lbb66:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb67:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb69
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb67
.Lbb69:
	xchgq %rax, %rcx
	addq $4, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb70:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb72
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb70
.Lbb72:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb73:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb75
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb73
.Lbb75:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb76:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb78
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb76
.Lbb78:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb79:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb81
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb79
.Lbb81:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb82:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb84
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb82
.Lbb84:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb85:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb87
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb85
.Lbb87:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb88:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb90
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb88
.Lbb90:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb91:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb93
	movq -8(%rax), %rdx
	addq $2, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb91
.Lbb93:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb94:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb96
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb94
.Lbb96:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb97:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb99
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb97
.Lbb99:
	xchgq %rax, %rcx
	addq $3, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb100:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb102
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb100
.Lbb102:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb103:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb105
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb103
.Lbb105:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb106:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb108
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb106
.Lbb108:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb109:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb111
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb109
.Lbb111:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb112:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb114
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb112
.Lbb114:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb115:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb117
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb115
.Lbb117:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb118:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb120
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb118
.Lbb120:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb121:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb123
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb121
.Lbb123:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb124:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb126
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb124
.Lbb126:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb127:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb129
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb127
.Lbb129:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb130:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb132
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb130
.Lbb132:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb133:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb135
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb133
.Lbb135:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb136:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb138
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb136
.Lbb138:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb139:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb141
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb139
.Lbb141:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb142:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb144
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb142
.Lbb144:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb145:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb147
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb145
.Lbb147:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb148:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb150
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb148
.Lbb150:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb151:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb153
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb151
.Lbb153:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb154:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb156
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb154
.Lbb156:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb157:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb159
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb157
.Lbb159:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb160:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb162
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb160
.Lbb162:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb163:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb165
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb163
.Lbb165:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb166:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb168
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb166
.Lbb168:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb169:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb171
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb169
.Lbb171:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb172:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb174
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb172
.Lbb174:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb175:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb177
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb175
.Lbb177:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb178:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb180
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb178
.Lbb180:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb181:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb183
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb181
.Lbb183:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb184:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb186
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb184
.Lbb186:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb187:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb189
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb187
.Lbb189:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb190:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb192
	movq -8(%rax), %rdx
	addq $2, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb190
.Lbb192:
	addq $13, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb193:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb195
	addq $-8, %rax
	jmp .Lbb193
.Lbb195:
	addq $32, %rax
.p2align 4
.Lbb196:
	movq (%rax), %rcx
	leaq -8(%rax), %rbx
	testl %ecx, %ecx
	jz .Lbb223
.p2align 4
.Lbb197:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb213
.p2align 4
.Lbb198:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb200
	addq $8, %rbx
	jmp .Lbb198
.Lbb200:
	movq %rbx, %r12
	addq $-16, %rbx
	movq -16(%r12), %rdi
	callq putchar
	movq -16(%r12), %rdi
	callq putchar
.p2align 4
.Lbb201:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb203
	addq $-8, %rbx
	jmp .Lbb201
.Lbb203:
	movq %rbx, %r12
	movq 8(%r12), %rdi
	callq putchar
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	movq 256(%r12), %rdi
	callq putchar
	leaq 264(%r12), %rbx
	movq 264(%r12), %rdi
	callq putchar
.p2align 4
.Lbb204:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb206
	addq $-8, %rbx
	jmp .Lbb204
.Lbb206:
	movq %rbx, %r12
	movq 8(%r12), %rdi
	callq putchar
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 264(%r12), %rdi
	callq putchar
	movq 272(%r12), %rdi
	callq putchar
	movq 280(%r12), %rdi
	callq putchar
	movq 288(%r12), %rdi
	callq putchar
	movq 296(%r12), %rdi
	callq putchar
	movq 304(%r12), %rdi
	callq putchar
	movq 312(%r12), %rdi
	callq putchar
	movq 320(%r12), %rdi
	callq putchar
	movq 328(%r12), %rdi
	callq putchar
	movq 336(%r12), %rdi
	callq putchar
	movq 344(%r12), %rdi
	callq putchar
	movq 352(%r12), %rdi
	callq putchar
	movq 360(%r12), %rdi
	callq putchar
	movq 368(%r12), %rdi
	callq putchar
	movq 376(%r12), %rdi
	callq putchar
	movq 384(%r12), %rdi
	callq putchar
	movq 392(%r12), %rdi
	callq putchar
	movq 400(%r12), %rdi
	callq putchar
	movq 408(%r12), %rdi
	callq putchar
	movq 416(%r12), %rdi
	callq putchar
	movq 424(%r12), %rdi
	callq putchar
	movq 432(%r12), %rdi
	callq putchar
	movq 440(%r12), %rdi
	callq putchar
	movq 448(%r12), %rdi
	callq putchar
	movq 456(%r12), %rdi
	callq putchar
	movq 464(%r12), %rdi
	callq putchar
	movq 472(%r12), %rdi
	callq putchar
	movq 480(%r12), %rdi
	callq putchar
	movq 488(%r12), %rdi
	callq putchar
	movq 496(%r12), %rdi
	callq putchar
	movq 504(%r12), %rdi
	callq putchar
	movq 512(%r12), %rdi
	callq putchar
	movq 520(%r12), %rdi
	callq putchar
	leaq 528(%r12), %rbx
	movq 528(%r12), %rdi
	callq putchar
.p2align 4
.Lbb207:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb209
	addq $-8, %rbx
	jmp .Lbb207
.Lbb209:
	movq %rbx, %r12
	movq 16(%r12), %rax
	addq $-1, %rax
	movq %rax, 16(%r12)
	movq 8(%r12), %rdi
	callq putchar
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	leaq 256(%r12), %rbx
	movq 256(%r12), %rdi
	callq putchar
.p2align 4
.Lbb210:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb212
	addq $-8, %rbx
	jmp .Lbb210
.Lbb212:
	movq %rbx, %r12
	leaq 24(%r12), %rbx
	movq 24(%r12), %rax
	addq $-1, %rax
	movq %rax, 24(%r12)
	jmp .Lbb197
.Lbb213:
	addq $10, %rax
	movq %rax, (%rbx)
	movq -8(%rbx), %rax
	addq $10, %rax
	movq %rax, -8(%rbx)
	leaq -16(%rbx), %rax
	movq (%rax), %rcx
	addq $-1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb214:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb216
	addq $8, %rax
	jmp .Lbb214
.Lbb216:
	leaq -8(%rax), %rbx
	movq -8(%rax), %rdi
	callq putchar
.p2align 4
.Lbb217:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb219
	addq $-8, %rbx
	jmp .Lbb217
.Lbb219:
	movq %rbx, %r12
	movq 8(%r12), %rdi
	callq putchar
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	leaq 256(%r12), %rbx
	movq 256(%r12), %rdi
	callq putchar
.p2align 4
.Lbb220:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb222
	addq $-8, %rbx
	jmp .Lbb220
.Lbb222:
	leaq 32(%rbx), %rax
	movq 32(%rbx), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rbx)
	jmp .Lbb196
.Lbb223:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-2, %rcx
	movq %rcx, -8(%rax)
.p2align 4
.Lbb224:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb240
.p2align 4
.Lbb225:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb227
	addq $8, %rbx
	jmp .Lbb225
.Lbb227:
	movq %rbx, %r12
	addq $-16, %rbx
	movq -16(%r12), %rdi
	callq putchar
	movq -16(%r12), %rdi
	callq putchar
.p2align 4
.Lbb228:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb230
	addq $-8, %rbx
	jmp .Lbb228
.Lbb230:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	movq 256(%r12), %rdi
	callq putchar
	leaq 264(%r12), %rbx
	movq 264(%r12), %rdi
	callq putchar
.p2align 4
.Lbb231:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb233
	addq $-8, %rbx
	jmp .Lbb231
.Lbb233:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 264(%r12), %rdi
	callq putchar
	movq 272(%r12), %rdi
	callq putchar
	movq 280(%r12), %rdi
	callq putchar
	movq 288(%r12), %rdi
	callq putchar
	movq 296(%r12), %rdi
	callq putchar
	movq 304(%r12), %rdi
	callq putchar
	movq 312(%r12), %rdi
	callq putchar
	movq 320(%r12), %rdi
	callq putchar
	movq 328(%r12), %rdi
	callq putchar
	movq 336(%r12), %rdi
	callq putchar
	movq 344(%r12), %rdi
	callq putchar
	movq 352(%r12), %rdi
	callq putchar
	movq 360(%r12), %rdi
	callq putchar
	movq 368(%r12), %rdi
	callq putchar
	movq 376(%r12), %rdi
	callq putchar
	movq 384(%r12), %rdi
	callq putchar
	movq 392(%r12), %rdi
	callq putchar
	movq 400(%r12), %rdi
	callq putchar
	movq 408(%r12), %rdi
	callq putchar
	movq 416(%r12), %rdi
	callq putchar
	movq 424(%r12), %rdi
	callq putchar
	movq 432(%r12), %rdi
	callq putchar
	movq 440(%r12), %rdi
	callq putchar
	movq 448(%r12), %rdi
	callq putchar
	movq 456(%r12), %rdi
	callq putchar
	movq 464(%r12), %rdi
	callq putchar
	movq 472(%r12), %rdi
	callq putchar
	movq 480(%r12), %rdi
	callq putchar
	movq 488(%r12), %rdi
	callq putchar
	movq 496(%r12), %rdi
	callq putchar
	movq 504(%r12), %rdi
	callq putchar
	movq 512(%r12), %rdi
	callq putchar
	movq 520(%r12), %rdi
	callq putchar
	leaq 528(%r12), %rbx
	movq 528(%r12), %rdi
	callq putchar
.p2align 4
.Lbb234:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb236
	addq $-8, %rbx
	jmp .Lbb234
.Lbb236:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	addq $-1, %rdi
	movq %rdi, 16(%r12)
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	leaq 256(%r12), %rbx
	movq 256(%r12), %rdi
	callq putchar
.p2align 4
.Lbb237:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb239
	addq $-8, %rbx
	jmp .Lbb237
.Lbb239:
	movq %rbx, %r12
	leaq 24(%r12), %rbx
	movq 24(%r12), %rax
	addq $-1, %rax
	movq %rax, 24(%r12)
	jmp .Lbb224
.Lbb240:
	addq $1, %rax
	movq %rax, (%rbx)
.p2align 4
.Lbb241:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb243
	addq $8, %rbx
	jmp .Lbb241
.Lbb243:
	movq %rbx, %r12
	leaq -8(%r12), %rbx
	movq -8(%r12), %rdi
	callq putchar
.p2align 4
.Lbb244:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb246
	addq $-8, %rbx
	jmp .Lbb244
.Lbb246:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	leaq 224(%r12), %rbx
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	movq 256(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
.p2align 4
.Lbb247:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb249
	addq $8, %rbx
	jmp .Lbb247
.Lbb249:
	movq %rbx, %r12
	leaq -16(%r12), %rbx
	movq -16(%r12), %rdi
	callq putchar
	movq -16(%r12), %rdi
	callq putchar
.p2align 4
.Lbb250:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb252
	addq $-8, %rbx
	jmp .Lbb250
.Lbb252:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	movq 256(%r12), %rdi
	callq putchar
	leaq 264(%r12), %rbx
	movq 264(%r12), %rdi
	callq putchar
.p2align 4
.Lbb253:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb255
	addq $-8, %rbx
	jmp .Lbb253
.Lbb255:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 264(%r12), %rdi
	callq putchar
	movq 272(%r12), %rdi
	callq putchar
	movq 280(%r12), %rdi
	callq putchar
	movq 288(%r12), %rdi
	callq putchar
	movq 296(%r12), %rdi
	callq putchar
	movq 304(%r12), %rdi
	callq putchar
	movq 312(%r12), %rdi
	callq putchar
	movq 320(%r12), %rdi
	callq putchar
	movq 328(%r12), %rdi
	callq putchar
	movq 336(%r12), %rdi
	callq putchar
	movq 344(%r12), %rdi
	callq putchar
	movq 352(%r12), %rdi
	callq putchar
	movq 360(%r12), %rdi
	callq putchar
	movq 368(%r12), %rdi
	callq putchar
	movq 376(%r12), %rdi
	callq putchar
	movq 384(%r12), %rdi
	callq putchar
	movq 392(%r12), %rdi
	callq putchar
	movq 400(%r12), %rdi
	callq putchar
	movq 408(%r12), %rdi
	callq putchar
	movq 416(%r12), %rdi
	callq putchar
	movq 424(%r12), %rdi
	callq putchar
	movq 432(%r12), %rdi
	callq putchar
	movq 440(%r12), %rdi
	callq putchar
	movq 448(%r12), %rdi
	callq putchar
	movq 456(%r12), %rdi
	callq putchar
	movq 464(%r12), %rdi
	callq putchar
	movq 472(%r12), %rdi
	callq putchar
	movq 480(%r12), %rdi
	callq putchar
	movq 488(%r12), %rdi
	callq putchar
	movq 496(%r12), %rdi
	callq putchar
	movq 504(%r12), %rdi
	callq putchar
	movq 512(%r12), %rdi
	callq putchar
	movq 520(%r12), %rdi
	callq putchar
	leaq 528(%r12), %rbx
	movq 528(%r12), %rdi
	callq putchar
.p2align 4
.Lbb256:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb258
	addq $8, %rbx
	jmp .Lbb256
.Lbb258:
	leaq -32(%rbx), %rax
	movq (%rax), %rdi
	callq putchar
	leaq -48(%rbx), %rax
	movq (%rax), %rdi
	callq putchar
	subq $72, %rbx
	movq (%rbx), %rdi
	callq putchar
.p2align 4
.Lbb259:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb261
	addq $-8, %rbx
	jmp .Lbb259
.Lbb261:
	movq 40(%rbx), %rdi
	callq putchar
	movq 48(%rbx), %rdi
	callq putchar
	movq 56(%rbx), %rdi
	callq putchar
	movq 64(%rbx), %rdi
	callq putchar
	movq 72(%rbx), %rdi
	callq putchar
	movq 80(%rbx), %rdi
	callq putchar
	movq 88(%rbx), %rdi
	callq putchar
	movq 96(%rbx), %rdi
	callq putchar
	movq 104(%rbx), %rdi
	callq putchar
	movq 112(%rbx), %rdi
	callq putchar
	movq 120(%rbx), %rdi
	callq putchar
	movq 128(%rbx), %rdi
	callq putchar
	movq 136(%rbx), %rdi
	callq putchar
	movq 144(%rbx), %rdi
	callq putchar
	movq 152(%rbx), %rdi
	callq putchar
	movq 160(%rbx), %rdi
	callq putchar
	movq 168(%rbx), %rdi
	callq putchar
	movq 176(%rbx), %rdi
	callq putchar
	movq 184(%rbx), %rdi
	callq putchar
	movq 192(%rbx), %rdi
	callq putchar
	movq 200(%rbx), %rdi
	callq putchar
	movq 208(%rbx), %rdi
	callq putchar
	movq 216(%rbx), %rdi
	callq putchar
	movq 224(%rbx), %rdi
	callq putchar
	movq 232(%rbx), %rdi
	callq putchar
	movq 240(%rbx), %rdi
	callq putchar
	movq 248(%rbx), %rdi
	callq putchar
	movq 256(%rbx), %rdi
	callq putchar
	movq 264(%rbx), %rdi
	callq putchar
	xorl %eax, %eax
	popq %r12
	popq %rbx
	leave
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
