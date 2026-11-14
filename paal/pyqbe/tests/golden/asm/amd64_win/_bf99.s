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
	addq $16, %rax
	movq -4080(%rbp), %rcx
	addq $10, %rcx
	movq %rcx, -4080(%rbp)
Lbb1:
	movq (%rax), %rcx
	cmpl $0, %ecx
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
Lbb5:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb7
	movq -8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb5
Lbb7:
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
Lbb9:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb11
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb9
Lbb11:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $14, %rdx
	movq %rdx, 8(%rcx)
Lbb13:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb15
	movq -8(%rax), %rdx
	addq $7, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb13
Lbb15:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb17:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb19
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb17
Lbb19:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb21:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb23
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb21
Lbb23:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb25:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb27
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb25
Lbb27:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb29:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb31
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb29
Lbb31:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb33:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb35
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb33
Lbb35:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb37:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb39
	movq -8(%rax), %rdx
	addq $6, %rdx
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
Lbb41:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb43
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb41
Lbb43:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb45:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb47
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb45
Lbb47:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb49:
	movq (%rax), %rcx
	cmpl $0, %ecx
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
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb53:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb55
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb53
Lbb55:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $14, %rdx
	movq %rdx, 8(%rcx)
Lbb57:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb59
	movq -8(%rax), %rdx
	addq $7, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb57
Lbb59:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb61:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb63
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb61
Lbb63:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb65:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb67
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb65
Lbb67:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb69:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb71
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb69
Lbb71:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb73:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb75
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb73
Lbb75:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb77:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb79
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb77
Lbb79:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb81:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb83
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb81
Lbb83:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb85:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb87
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb85
Lbb87:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb89:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb91
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb89
Lbb91:
	xchgq %rax, %rcx
	addq $4, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb93:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb95
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb93
Lbb95:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb97:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb99
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb97
Lbb99:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb101:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb103
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb101
Lbb103:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
Lbb105:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb107
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb105
Lbb107:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb109:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb111
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb109
Lbb111:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb113:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb115
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb113
Lbb115:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb117:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb119
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb117
Lbb119:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
Lbb121:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb123
	movq -8(%rax), %rdx
	addq $2, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb121
Lbb123:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb125:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb127
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb125
Lbb127:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb129:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb131
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb129
Lbb131:
	xchgq %rax, %rcx
	addq $3, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
Lbb133:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb135
	movq -8(%rax), %rdx
	addq $8, %rdx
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
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb137:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb139
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb137
Lbb139:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb141:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb143
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb141
Lbb143:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb145:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb147
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb145
Lbb147:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb149:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb151
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb149
Lbb151:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb153:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb155
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb153
Lbb155:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb157:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb159
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb157
Lbb159:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb161:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb163
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb161
Lbb163:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb165:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb167
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb165
Lbb167:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
Lbb169:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb171
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb169
Lbb171:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb173:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb175
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb173
Lbb175:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb177:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb179
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb177
Lbb179:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb181:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb183
	movq -8(%rax), %rdx
	addq $8, %rdx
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
Lbb185:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb187
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb185
Lbb187:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb189:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb191
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb189
Lbb191:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb193:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb195
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb193
Lbb195:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb197:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb199
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb197
Lbb199:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb201:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb203
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb201
Lbb203:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb205:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb207
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb205
Lbb207:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb209:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb211
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb209
Lbb211:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb213:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb215
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb213
Lbb215:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
Lbb217:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb219
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb217
Lbb219:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb221:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb223
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb221
Lbb223:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
Lbb225:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb227
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb225
Lbb227:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
Lbb229:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb231
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb229
Lbb231:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
Lbb233:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb235
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb233
Lbb235:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb237:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb239
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb237
Lbb239:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
Lbb241:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb243
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb241
Lbb243:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
Lbb245:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb247
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb245
Lbb247:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
Lbb249:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb251
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb249
Lbb251:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
Lbb253:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb255
	movq -8(%rax), %rdx
	addq $2, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp Lbb253
Lbb255:
	addq $13, %rcx
	movq %rcx, (%rax)
Lbb256:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb258
	addq $-8, %rax
	jmp Lbb256
Lbb258:
	addq $32, %rax
Lbb259:
	movq (%rax), %rcx
	leaq -8(%rax), %rsi
	cmpl $0, %ecx
	jz Lbb291
Lbb260:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb280
Lbb261:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb263
	addq $8, %rsi
	jmp Lbb261
Lbb263:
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
Lbb264:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb266
	addq $-8, %rsi
	jmp Lbb264
Lbb266:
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
Lbb268:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb270
	addq $-8, %rsi
	jmp Lbb268
Lbb270:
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
Lbb272:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb274
	addq $-8, %rsi
	jmp Lbb272
Lbb274:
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
Lbb276:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb278
	addq $-8, %rsi
	jmp Lbb276
Lbb278:
	movq %rsi, %rdi
	leaq 24(%rdi), %rsi
	movq 24(%rdi), %rax
	addq $-1, %rax
	movq %rax, 24(%rdi)
	jmp Lbb260
Lbb280:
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
Lbb281:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz Lbb283
	addq $8, %rax
	jmp Lbb281
Lbb283:
	leaq -8(%rax), %rsi
	movq -8(%rax), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb284:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb286
	addq $-8, %rsi
	jmp Lbb284
Lbb286:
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
Lbb288:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb290
	addq $-8, %rsi
	jmp Lbb288
Lbb290:
	leaq 32(%rsi), %rax
	movq 32(%rsi), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rsi)
	jmp Lbb259
Lbb291:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-2, %rcx
	movq %rcx, -8(%rax)
Lbb292:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb312
Lbb293:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb295
	addq $8, %rsi
	jmp Lbb293
Lbb295:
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
Lbb296:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb298
	addq $-8, %rsi
	jmp Lbb296
Lbb298:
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
Lbb300:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb302
	addq $-8, %rsi
	jmp Lbb300
Lbb302:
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
Lbb304:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb306
	addq $-8, %rsi
	jmp Lbb304
Lbb306:
	movq %rsi, %rdi
	movq 16(%rdi), %rax
	leaq -1(%rax), %rcx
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
Lbb308:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb310
	addq $-8, %rsi
	jmp Lbb308
Lbb310:
	movq %rsi, %rdi
	leaq 24(%rdi), %rsi
	movq 24(%rdi), %rax
	addq $-1, %rax
	movq %rax, 24(%rdi)
	jmp Lbb292
Lbb312:
	addq $1, %rax
	movq %rax, (%rsi)
Lbb313:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb315
	addq $8, %rsi
	jmp Lbb313
Lbb315:
	movq %rsi, %rdi
	leaq -8(%rdi), %rsi
	movq -8(%rdi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb317:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb319
	addq $-8, %rsi
	jmp Lbb317
Lbb319:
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
Lbb321:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb323
	addq $8, %rsi
	jmp Lbb321
Lbb323:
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
Lbb325:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb327
	addq $-8, %rsi
	jmp Lbb325
Lbb327:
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
Lbb329:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb331
	addq $-8, %rsi
	jmp Lbb329
Lbb331:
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
Lbb333:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb335
	addq $8, %rsi
	jmp Lbb333
Lbb335:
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
Lbb336:
	movq (%rsi), %rax
	cmpl $0, %eax
	jz Lbb338
	addq $-8, %rsi
	jmp Lbb336
Lbb338:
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

