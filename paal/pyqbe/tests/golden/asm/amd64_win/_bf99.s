.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $4096, %rsp
	pushq %rsi
	pushq %rdi
	subq $32, %rsp
	movl $4096, %r8d
	movl $0, %edx
	leaq -4096(%rbp), %rcx
	callq memset
	subq $-32, %rsp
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
Lbb2:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb4
	movq -8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb2
Lbb4:
	xchgq %rax, %rcx
	addq $7, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb6:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb8
	movq -8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb6
Lbb8:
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
Lbb10:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb12
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb10
Lbb12:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $14, %rdx
	movq %rdx, 8(%rcx)
Lbb14:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb16
	movq -8(%rax), %rdx
	addq $7, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb14
Lbb16:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb18:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb20
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb18
Lbb20:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb22:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb24
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb22
Lbb24:
	addq $2, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb26:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb28
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb26
Lbb28:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb30:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb32
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb30
Lbb32:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb34:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb36
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb34
Lbb36:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb38:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb40
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb38
Lbb40:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb42:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb44
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb42
Lbb44:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb46:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb48
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb46
Lbb48:
	addq $2, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb50:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb52
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb50
Lbb52:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb54:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb56
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb54
Lbb56:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $14, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb58:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb60
	movq -8(%rax), %rdx
	addq $7, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb58
Lbb60:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb62:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb64
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb62
Lbb64:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb66:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb68
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb66
Lbb68:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb70:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb72
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb70
Lbb72:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb74:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb76
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb74
Lbb76:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb78:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb80
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb78
Lbb80:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb82:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb84
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb82
Lbb84:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb86:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb88
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb86
Lbb88:
	addq $2, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb90:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb92
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb90
Lbb92:
	xchgq %rax, %rcx
	addq $4, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb94:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb96
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb94
Lbb96:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb98:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb100
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb98
Lbb100:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb102:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb104
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb102
Lbb104:
	addq $2, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb106:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb108
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb106
Lbb108:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb110:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb112
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb110
Lbb112:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb114:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb116
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb114
Lbb116:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb118:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb120
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb118
Lbb120:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb122:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb124
	movq -8(%rax), %rdx
	addq $2, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb122
Lbb124:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb126:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb128
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb126
Lbb128:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb130:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb132
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb130
Lbb132:
	xchgq %rax, %rcx
	addq $3, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
Lbb134:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb136
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb134
Lbb136:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb138:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb140
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb138
Lbb140:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb142:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb144
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb142
Lbb144:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb146:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb148
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb146
Lbb148:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb150:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb152
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb150
Lbb152:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb154:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb156
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb154
Lbb156:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb158:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb160
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb158
Lbb160:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb162:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb164
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb162
Lbb164:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb166:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb168
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb166
Lbb168:
	addq $2, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb170:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb172
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb170
Lbb172:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb174:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb176
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb174
Lbb176:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb178:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb180
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb178
Lbb180:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb182:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb184
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb182
Lbb184:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb186:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb188
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb186
Lbb188:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb190:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb192
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb190
Lbb192:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb194:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb196
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb194
Lbb196:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb198:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb200
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb198
Lbb200:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb202:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb204
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb202
Lbb204:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb206:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb208
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb206
Lbb208:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb210:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb212
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb210
Lbb212:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb214:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb216
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb214
Lbb216:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb218:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb220
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb218
Lbb220:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb222:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb224
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb222
Lbb224:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb226:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb228
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb226
Lbb228:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb230:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb232
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb230
Lbb232:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb234:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb236
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb234
Lbb236:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb238:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb240
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb238
Lbb240:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb242:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb244
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb242
Lbb244:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb246:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb248
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb246
Lbb248:
	movq %rax, %rcx
	addq $8, %rcx
	movq 8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rax)
	movq %rcx, %rax
Lbb250:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb252
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb250
Lbb252:
	movq %rax, %rcx
	movq %rcx, %rax
	addq $8, %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
Lbb254:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb256
	movq -8(%rax), %rdx
	addq $2, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb254
Lbb256:
	addq $13, %rcx
	movq %rcx, (%rax)
Lbb257:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb259
	addq $-8, %rax
	jmp Lbb257
Lbb259:
	addq $32, %rax
Lbb260:
	movq (%rax), %rcx
	movq %rax, %rsi
	addq $-8, %rsi
	cmpl $0, %ecx
	jz Lbb293
Lbb261:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb281
Lbb262:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb264
	addq $8, %rsi
	jmp Lbb262
Lbb264:
	movq %rsi, %rdi
	addq $-16, %rsi
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb265:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb267
	addq $-8, %rsi
	jmp Lbb265
Lbb267:
	movq 8(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 16(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 256(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rsi, %rdi
	addq $264, %rdi
	movq 264(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rdi, %rsi
Lbb269:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb271
	addq $-8, %rsi
	jmp Lbb269
Lbb271:
	movq %rsi, %rdi
	movq 8(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 264(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 272(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 280(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 288(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 296(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 304(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 312(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 320(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 328(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 336(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 344(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 352(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 360(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 368(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 376(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 384(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 392(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 400(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 408(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 416(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 424(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 432(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 440(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 448(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 456(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 464(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 472(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 480(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 488(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 496(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 504(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 512(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 520(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rdi, %rsi
	addq $528, %rsi
	movq 528(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb273:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb275
	addq $-8, %rsi
	jmp Lbb273
Lbb275:
	movq 16(%rsi), %rax
	addq $-1, %rax
	movq %rax, 16(%rsi)
	movq 8(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 16(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rsi, %rdi
	addq $256, %rdi
	movq 256(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rdi, %rsi
Lbb277:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb279
	addq $-8, %rsi
	jmp Lbb277
Lbb279:
	movq %rsi, %rdi
	movq %rdi, %rsi
	addq $24, %rsi
	movq 24(%rdi), %rax
	addq $-1, %rax
	movq %rax, 24(%rdi)
	jmp Lbb261
Lbb281:
	addq $10, %rax
	movq %rax, (%rsi)
	movq -8(%rsi), %rax
	addq $10, %rax
	movq %rax, -8(%rsi)
	movq %rsi, %rax
	subq $16, %rax
	movq (%rax), %rcx
	addq $-1, %rcx
	movq %rcx, (%rax)
Lbb282:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb284
	addq $8, %rax
	jmp Lbb282
Lbb284:
	movq %rax, %rdi
	addq $-8, %rdi
	movq -8(%rax), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rdi, %rsi
Lbb286:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb288
	addq $-8, %rsi
	jmp Lbb286
Lbb288:
	movq %rsi, %rdi
	movq 8(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rdi, %rsi
	addq $256, %rsi
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb290:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb292
	addq $-8, %rsi
	jmp Lbb290
Lbb292:
	movq %rsi, %rax
	addq $32, %rax
	movq 32(%rsi), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rsi)
	jmp Lbb260
Lbb293:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-2, %rcx
	movq %rcx, -8(%rax)
Lbb294:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb314
Lbb295:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb297
	addq $8, %rsi
	jmp Lbb295
Lbb297:
	movq %rsi, %rdi
	addq $-16, %rsi
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb298:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb300
	addq $-8, %rsi
	jmp Lbb298
Lbb300:
	movq 16(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 256(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rsi, %rdi
	addq $264, %rdi
	movq 264(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rdi, %rsi
Lbb302:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb304
	addq $-8, %rsi
	jmp Lbb302
Lbb304:
	movq %rsi, %rdi
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 264(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 272(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 280(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 288(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 296(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 304(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 312(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 320(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 328(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 336(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 344(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 352(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 360(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 368(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 376(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 384(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 392(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 400(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 408(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 416(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 424(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 432(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 440(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 448(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 456(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 464(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 472(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 480(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 488(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 496(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 504(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 512(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 520(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rdi, %rsi
	addq $528, %rsi
	movq 528(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb306:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb308
	addq $-8, %rsi
	jmp Lbb306
Lbb308:
	movq 16(%rsi), %rax
	movq %rax, %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rsi)
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rsi, %rdi
	addq $256, %rdi
	movq 256(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rdi, %rsi
Lbb310:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb312
	addq $-8, %rsi
	jmp Lbb310
Lbb312:
	movq %rsi, %rdi
	movq %rdi, %rsi
	addq $24, %rsi
	movq 24(%rdi), %rax
	addq $-1, %rax
	movq %rax, 24(%rdi)
	jmp Lbb294
Lbb314:
	addq $1, %rax
	movq %rax, (%rsi)
Lbb315:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb317
	addq $8, %rsi
	jmp Lbb315
Lbb317:
	movq %rsi, %rdi
	movq %rdi, %rsi
	addq $-8, %rsi
	movq -8(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb319:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb321
	addq $-8, %rsi
	jmp Lbb319
Lbb321:
	movq 16(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rsi, %rdi
	addq $224, %rdi
	movq 224(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 256(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rdi, %rsi
Lbb323:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb325
	addq $8, %rsi
	jmp Lbb323
Lbb325:
	movq %rsi, %rdi
	movq %rdi, %rsi
	addq $-16, %rsi
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb327:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb329
	addq $-8, %rsi
	jmp Lbb327
Lbb329:
	movq 16(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 256(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rsi, %rdi
	addq $264, %rdi
	movq 264(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rdi, %rsi
Lbb331:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb333
	addq $-8, %rsi
	jmp Lbb331
Lbb333:
	movq %rsi, %rdi
	movq 16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 40(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 264(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 272(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 280(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 288(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 296(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 304(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 312(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 320(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 328(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 336(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 344(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 352(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 360(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 368(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 376(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 384(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 392(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 400(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 408(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 416(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 424(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 432(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 440(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 448(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 456(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 464(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 472(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 480(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 488(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 496(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 504(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 512(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 520(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rdi, %rsi
	addq $528, %rsi
	movq 528(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb335:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb337
	addq $8, %rsi
	jmp Lbb335
Lbb337:
	movq %rsi, %rax
	subq $32, %rax
	movq (%rax), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq %rsi, %rax
	subq $48, %rax
	movq (%rax), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	subq $72, %rsi
	movq (%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb338:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb340
	addq $-8, %rsi
	jmp Lbb338
Lbb340:
	movq 40(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 48(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 56(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 64(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 72(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 80(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 88(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 96(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 104(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 112(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 120(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 128(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 136(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 144(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 152(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 160(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 168(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 176(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 184(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 192(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 200(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 208(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 216(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 232(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 240(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 248(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 256(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 264(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movl $0, %eax
	popq %rdi
	popq %rsi
	leave
	ret
/* end function main */

