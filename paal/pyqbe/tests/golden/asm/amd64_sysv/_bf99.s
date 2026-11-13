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
	movl $0, %esi
	leaq -4096(%rbp), %rdi
	callq memset
	movq -4088(%rbp), %rax
	addq $7, %rax
	movq %rax, -4088(%rbp)
	leaq -4096(%rbp), %rax
	movq %rax, %rcx
	addq $16, %rcx
	movq -4080(%rbp), %rax
	addq $10, %rax
	movq %rax, -4080(%rbp)
	movq %rcx, %rax
.p2align 4
.Lbb2:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb4
	movq -8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb2
.Lbb4:
	xchgq %rax, %rcx
	addq $7, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb6:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb8
	movq -8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb6
.Lbb8:
	addq $10, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $9, %rcx
	movq %rcx, 8(%rax)
	movq %rax, %rcx
	addq $24, %rcx
	movq 24(%rax), %rdx
	addq $8, %rdx
	movq %rdx, 24(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb10:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb12
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb10
.Lbb12:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $14, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb14:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb16
	movq -8(%rax), %rdx
	addq $7, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb14
.Lbb16:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb18:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb20
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb18
.Lbb20:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb22:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb24
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb22
.Lbb24:
	addq $2, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb26:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb28
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb26
.Lbb28:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb30:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb32
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb30
.Lbb32:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb34:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb36
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb34
.Lbb36:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb38:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb40
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb38
.Lbb40:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb42:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb44
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb42
.Lbb44:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb46:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb48
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb46
.Lbb48:
	addq $2, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb50:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb52
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb50
.Lbb52:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb54:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb56
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb54
.Lbb56:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $14, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb58:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb60
	movq -8(%rax), %rdx
	addq $7, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb58
.Lbb60:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb62:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb64
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb62
.Lbb64:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb66:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb68
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb66
.Lbb68:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb70:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb72
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb70
.Lbb72:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb74:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb76
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb74
.Lbb76:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb78:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb80
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb78
.Lbb80:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb82:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb84
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb82
.Lbb84:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb86:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb88
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb86
.Lbb88:
	addq $2, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb90:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb92
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb90
.Lbb92:
	xchgq %rax, %rcx
	addq $4, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb94:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb96
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb94
.Lbb96:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb98:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb100
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb98
.Lbb100:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb102:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb104
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb102
.Lbb104:
	addq $2, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb106:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb108
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb106
.Lbb108:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb110:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb112
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb110
.Lbb112:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb114:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb116
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb114
.Lbb116:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb118:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb120
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb118
.Lbb120:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb122:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb124
	movq -8(%rax), %rdx
	addq $2, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb122
.Lbb124:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb126:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb128
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb126
.Lbb128:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb130:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb132
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb130
.Lbb132:
	xchgq %rax, %rcx
	addq $3, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb134:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb136
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb134
.Lbb136:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb138:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb140
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb138
.Lbb140:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb142:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb144
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb142
.Lbb144:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb146:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb148
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb146
.Lbb148:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb150:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb152
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb150
.Lbb152:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb154:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb156
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb154
.Lbb156:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb158:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb160
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb158
.Lbb160:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb162:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb164
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb162
.Lbb164:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb166:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb168
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb166
.Lbb168:
	addq $2, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb170:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb172
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb170
.Lbb172:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb174:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb176
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb174
.Lbb176:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb178:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb180
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb178
.Lbb180:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb182:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb184
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb182
.Lbb184:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb186:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb188
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb186
.Lbb188:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb190:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb192
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb190
.Lbb192:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb194:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb196
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb194
.Lbb196:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb198:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb200
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb198
.Lbb200:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb202:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb204
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb202
.Lbb204:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb206:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb208
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb206
.Lbb208:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb210:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb212
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb210
.Lbb212:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb214:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb216
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb214
.Lbb216:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb218:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb220
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb218
.Lbb220:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb222:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb224
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb222
.Lbb224:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb226:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb228
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb226
.Lbb228:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb230:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb232
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb230
.Lbb232:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb234:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb236
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb234
.Lbb236:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb238:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb240
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb238
.Lbb240:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb242:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb244
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb242
.Lbb244:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb246:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb248
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb246
.Lbb248:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
.p2align 4
.Lbb250:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb252
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb250
.Lbb252:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb254:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb256
	movq -8(%rax), %rdx
	addq $2, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb254
.Lbb256:
	addq $13, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb257:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb259
	addq $-8, %rax
	jmp .Lbb257
.Lbb259:
	addq $32, %rax
.p2align 4
.Lbb260:
	movq (%rax), %rcx
	movq %rax, %rbx
	addq $-8, %rbx
	cmpl $0, %ecx
	jz .Lbb293
.p2align 4
.Lbb261:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb281
.p2align 4
.Lbb262:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb264
	addq $8, %rbx
	jmp .Lbb262
.Lbb264:
	movq %rbx, %r12
	addq $-16, %rbx
	movq -16(%r12), %rdi
	callq putchar
	movq -16(%r12), %rdi
	callq putchar
.p2align 4
.Lbb265:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb267
	addq $-8, %rbx
	jmp .Lbb265
.Lbb267:
	movq 8(%rbx), %rdi
	callq putchar
	movq 16(%rbx), %rdi
	callq putchar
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
	movq %rbx, %r12
	addq $264, %r12
	movq 264(%rbx), %rdi
	callq putchar
	movq %r12, %rbx
.p2align 4
.Lbb269:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb271
	addq $-8, %rbx
	jmp .Lbb269
.Lbb271:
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
	movq %r12, %rbx
	addq $528, %rbx
	movq 528(%r12), %rdi
	callq putchar
.p2align 4
.Lbb273:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb275
	addq $-8, %rbx
	jmp .Lbb273
.Lbb275:
	movq 16(%rbx), %rax
	addq $-1, %rax
	movq %rax, 16(%rbx)
	movq 8(%rbx), %rdi
	callq putchar
	movq 16(%rbx), %rdi
	callq putchar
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
	movq %rbx, %r12
	addq $256, %r12
	movq 256(%rbx), %rdi
	callq putchar
	movq %r12, %rbx
.p2align 4
.Lbb277:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb279
	addq $-8, %rbx
	jmp .Lbb277
.Lbb279:
	movq %rbx, %r12
	movq %r12, %rbx
	addq $24, %rbx
	movq 24(%r12), %rax
	addq $-1, %rax
	movq %rax, 24(%r12)
	jmp .Lbb261
.Lbb281:
	addq $10, %rax
	movq %rax, (%rbx)
	movq -8(%rbx), %rax
	addq $10, %rax
	movq %rax, -8(%rbx)
	movq %rbx, %rax
	subq $16, %rax
	movq (%rax), %rcx
	addq $-1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb282:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb284
	addq $8, %rax
	jmp .Lbb282
.Lbb284:
	movq %rax, %r12
	addq $-8, %r12
	movq -8(%rax), %rdi
	callq putchar
	movq %r12, %rbx
.p2align 4
.Lbb286:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb288
	addq $-8, %rbx
	jmp .Lbb286
.Lbb288:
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
	movq %r12, %rbx
	addq $256, %rbx
	movq 256(%r12), %rdi
	callq putchar
.p2align 4
.Lbb290:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb292
	addq $-8, %rbx
	jmp .Lbb290
.Lbb292:
	movq %rbx, %rax
	addq $32, %rax
	movq 32(%rbx), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rbx)
	jmp .Lbb260
.Lbb293:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-2, %rcx
	movq %rcx, -8(%rax)
.p2align 4
.Lbb294:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb314
.p2align 4
.Lbb295:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb297
	addq $8, %rbx
	jmp .Lbb295
.Lbb297:
	movq %rbx, %r12
	addq $-16, %rbx
	movq -16(%r12), %rdi
	callq putchar
	movq -16(%r12), %rdi
	callq putchar
.p2align 4
.Lbb298:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb300
	addq $-8, %rbx
	jmp .Lbb298
.Lbb300:
	movq 16(%rbx), %rdi
	callq putchar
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
	movq %rbx, %r12
	addq $264, %r12
	movq 264(%rbx), %rdi
	callq putchar
	movq %r12, %rbx
.p2align 4
.Lbb302:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb304
	addq $-8, %rbx
	jmp .Lbb302
.Lbb304:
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
	movq %r12, %rbx
	addq $528, %rbx
	movq 528(%r12), %rdi
	callq putchar
.p2align 4
.Lbb306:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb308
	addq $-8, %rbx
	jmp .Lbb306
.Lbb308:
	movq 16(%rbx), %rax
	movq %rax, %rdi
	addq $-1, %rdi
	movq %rdi, 16(%rbx)
	callq putchar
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
	movq %rbx, %r12
	addq $256, %r12
	movq 256(%rbx), %rdi
	callq putchar
	movq %r12, %rbx
.p2align 4
.Lbb310:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb312
	addq $-8, %rbx
	jmp .Lbb310
.Lbb312:
	movq %rbx, %r12
	movq %r12, %rbx
	addq $24, %rbx
	movq 24(%r12), %rax
	addq $-1, %rax
	movq %rax, 24(%r12)
	jmp .Lbb294
.Lbb314:
	addq $1, %rax
	movq %rax, (%rbx)
.p2align 4
.Lbb315:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb317
	addq $8, %rbx
	jmp .Lbb315
.Lbb317:
	movq %rbx, %r12
	movq %r12, %rbx
	addq $-8, %rbx
	movq -8(%r12), %rdi
	callq putchar
.p2align 4
.Lbb319:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb321
	addq $-8, %rbx
	jmp .Lbb319
.Lbb321:
	movq 16(%rbx), %rdi
	callq putchar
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
	movq %rbx, %r12
	addq $224, %r12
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
	movq 224(%rbx), %rdi
	callq putchar
	movq %r12, %rbx
.p2align 4
.Lbb323:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb325
	addq $8, %rbx
	jmp .Lbb323
.Lbb325:
	movq %rbx, %r12
	movq %r12, %rbx
	addq $-16, %rbx
	movq -16(%r12), %rdi
	callq putchar
	movq -16(%r12), %rdi
	callq putchar
.p2align 4
.Lbb327:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb329
	addq $-8, %rbx
	jmp .Lbb327
.Lbb329:
	movq 16(%rbx), %rdi
	callq putchar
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
	movq %rbx, %r12
	addq $264, %r12
	movq 264(%rbx), %rdi
	callq putchar
	movq %r12, %rbx
.p2align 4
.Lbb331:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb333
	addq $-8, %rbx
	jmp .Lbb331
.Lbb333:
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
	movq %r12, %rbx
	addq $528, %rbx
	movq 528(%r12), %rdi
	callq putchar
.p2align 4
.Lbb335:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb337
	addq $8, %rbx
	jmp .Lbb335
.Lbb337:
	movq %rbx, %rax
	subq $32, %rax
	movq (%rax), %rdi
	callq putchar
	movq %rbx, %rax
	subq $48, %rax
	movq (%rax), %rdi
	callq putchar
	subq $72, %rbx
	movq (%rbx), %rdi
	callq putchar
.p2align 4
.Lbb338:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb340
	addq $-8, %rbx
	jmp .Lbb338
.Lbb340:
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
	movl $0, %eax
	popq %r12
	popq %rbx
	leave
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
