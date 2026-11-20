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
	xorl %edx, %edx
	leaq -4096(%rbp), %rcx
	callq memset
	subq $-32, %rsp
	movq -4088(%rbp), %rax
	addq $7, %rax
	movq %rax, -4088(%rbp)
	leaq -4096(%rbp), %rax
	addq $16, %rax
	movq -4080(%rbp), %rcx
	addq $10, %rcx
	movq %rcx, -4080(%rbp)
Lbb1:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb3
	movq -8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb1
Lbb3:
	xchgq %rax, %rcx
	addq $7, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb4:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb6
	movq -8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb4
Lbb6:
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
Lbb7:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb9
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb7
Lbb9:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $14, %rdx
	movq %rdx, 8(%rcx)
Lbb10:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb12
	movq -8(%rax), %rdx
	addq $7, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb10
Lbb12:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb13:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb15
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb13
Lbb15:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb16:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb18
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb16
Lbb18:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb19:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb21
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb19
Lbb21:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb22:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb24
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb22
Lbb24:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb25:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb27
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb25
Lbb27:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb28:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb30
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb28
Lbb30:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb31:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb33
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb31
Lbb33:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb34:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb36
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb34
Lbb36:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb37:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb39
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb37
Lbb39:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb40:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb42
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb40
Lbb42:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $14, %rdx
	movq %rdx, 8(%rcx)
Lbb43:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb45
	movq -8(%rax), %rdx
	addq $7, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb43
Lbb45:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb46:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb48
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb46
Lbb48:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb49:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb51
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb49
Lbb51:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb52:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb54
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb52
Lbb54:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb55:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb57
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb55
Lbb57:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb58:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb60
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb58
Lbb60:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb61:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb63
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb61
Lbb63:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb64:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb66
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb64
Lbb66:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb67:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb69
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb67
Lbb69:
	xchgq %rax, %rcx
	addq $4, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb70:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb72
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb70
Lbb72:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb73:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb75
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb73
Lbb75:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb76:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb78
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb76
Lbb78:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
Lbb79:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb81
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb79
Lbb81:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb82:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb84
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb82
Lbb84:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb85:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb87
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb85
Lbb87:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb88:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb90
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb88
Lbb90:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
Lbb91:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb93
	movq -8(%rax), %rdx
	addq $2, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb91
Lbb93:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb94:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb96
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb94
Lbb96:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb97:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb99
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb97
Lbb99:
	xchgq %rax, %rcx
	addq $3, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
Lbb100:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb102
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb100
Lbb102:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb103:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb105
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb103
Lbb105:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb106:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb108
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb106
Lbb108:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb109:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb111
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb109
Lbb111:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb112:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb114
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb112
Lbb114:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb115:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb117
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb115
Lbb117:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb118:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb120
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb118
Lbb120:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb121:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb123
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb121
Lbb123:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb124:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb126
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb124
Lbb126:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
Lbb127:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb129
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb127
Lbb129:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb130:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb132
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb130
Lbb132:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb133:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb135
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb133
Lbb135:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb136:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb138
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb136
Lbb138:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb139:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb141
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb139
Lbb141:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb142:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb144
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb142
Lbb144:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb145:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb147
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb145
Lbb147:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb148:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb150
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb148
Lbb150:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb151:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb153
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb151
Lbb153:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb154:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb156
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb154
Lbb156:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb157:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb159
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb157
Lbb159:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb160:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb162
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb160
Lbb162:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
Lbb163:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb165
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb163
Lbb165:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb166:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb168
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb166
Lbb168:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb169:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb171
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb169
Lbb171:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb172:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb174
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb172
Lbb174:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb175:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb177
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb175
Lbb177:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb178:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb180
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb178
Lbb180:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
Lbb181:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb183
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb181
Lbb183:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb184:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb186
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb184
Lbb186:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb187:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb189
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb187
Lbb189:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
Lbb190:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb192
	movq -8(%rax), %rdx
	addq $2, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb190
Lbb192:
	addq $13, %rcx
	movq %rcx, (%rax)
Lbb193:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb195
	addq $-8, %rax
	jmp Lbb193
Lbb195:
	addq $32, %rax
Lbb196:
	movq (%rax), %rcx
	leaq -8(%rax), %rsi
	testl %ecx, %ecx
	jz Lbb223
Lbb197:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb213
Lbb198:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb200
	addq $8, %rsi
	jmp Lbb198
Lbb200:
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
Lbb201:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb203
	addq $-8, %rsi
	jmp Lbb201
Lbb203:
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
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 264(%rdi), %rsi
	movq 264(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb204:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb206
	addq $-8, %rsi
	jmp Lbb204
Lbb206:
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
	leaq 528(%rdi), %rsi
	movq 528(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb207:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb209
	addq $-8, %rsi
	jmp Lbb207
Lbb209:
	movq %rsi, %rdi
	movq 16(%rdi), %rax
	addq $-1, %rax
	movq %rax, 16(%rdi)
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
	leaq 256(%rdi), %rsi
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb210:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb212
	addq $-8, %rsi
	jmp Lbb210
Lbb212:
	movq %rsi, %rdi
	leaq 24(%rdi), %rsi
	movq 24(%rdi), %rax
	addq $-1, %rax
	movq %rax, 24(%rdi)
	jmp Lbb197
Lbb213:
	addq $10, %rax
	movq %rax, (%rsi)
	movq -8(%rsi), %rax
	addq $10, %rax
	movq %rax, -8(%rsi)
	leaq -16(%rsi), %rax
	movq (%rax), %rcx
	addq $-1, %rcx
	movq %rcx, (%rax)
Lbb214:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb216
	addq $8, %rax
	jmp Lbb214
Lbb216:
	leaq -8(%rax), %rsi
	movq -8(%rax), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb217:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb219
	addq $-8, %rsi
	jmp Lbb217
Lbb219:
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
	leaq 256(%rdi), %rsi
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb220:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb222
	addq $-8, %rsi
	jmp Lbb220
Lbb222:
	leaq 32(%rsi), %rax
	movq 32(%rsi), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rsi)
	jmp Lbb196
Lbb223:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-2, %rcx
	movq %rcx, -8(%rax)
Lbb224:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb240
Lbb225:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb227
	addq $8, %rsi
	jmp Lbb225
Lbb227:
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
Lbb228:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb230
	addq $-8, %rsi
	jmp Lbb228
Lbb230:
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
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 264(%rdi), %rsi
	movq 264(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb231:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb233
	addq $-8, %rsi
	jmp Lbb231
Lbb233:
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
	leaq 528(%rdi), %rsi
	movq 528(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb234:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb236
	addq $-8, %rsi
	jmp Lbb234
Lbb236:
	movq %rsi, %rdi
	movq 16(%rdi), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rdi)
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
	leaq 256(%rdi), %rsi
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb237:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb239
	addq $-8, %rsi
	jmp Lbb237
Lbb239:
	movq %rsi, %rdi
	leaq 24(%rdi), %rsi
	movq 24(%rdi), %rax
	addq $-1, %rax
	movq %rax, 24(%rdi)
	jmp Lbb224
Lbb240:
	addq $1, %rax
	movq %rax, (%rsi)
Lbb241:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb243
	addq $8, %rsi
	jmp Lbb241
Lbb243:
	movq %rsi, %rdi
	leaq -8(%rdi), %rsi
	movq -8(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb244:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb246
	addq $-8, %rsi
	jmp Lbb244
Lbb246:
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
	leaq 224(%rdi), %rsi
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
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq 224(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb247:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb249
	addq $8, %rsi
	jmp Lbb247
Lbb249:
	movq %rsi, %rdi
	leaq -16(%rdi), %rsi
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	movq -16(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb250:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb252
	addq $-8, %rsi
	jmp Lbb250
Lbb252:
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
	movq 256(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq 264(%rdi), %rsi
	movq 264(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb253:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb255
	addq $-8, %rsi
	jmp Lbb253
Lbb255:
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
	leaq 528(%rdi), %rsi
	movq 528(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb256:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb258
	addq $8, %rsi
	jmp Lbb256
Lbb258:
	leaq -32(%rsi), %rax
	movq (%rax), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	leaq -48(%rsi), %rax
	movq (%rax), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	subq $72, %rsi
	movq (%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb259:
	movq (%rsi), %rax
	testl %eax, %eax
	jz Lbb261
	addq $-8, %rsi
	jmp Lbb259
Lbb261:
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
	xorl %eax, %eax
	popq %rdi
	popq %rsi
	leave
	ret
/* end function main */

